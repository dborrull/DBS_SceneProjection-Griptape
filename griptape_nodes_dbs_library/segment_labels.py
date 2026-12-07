# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Segment Labels: SAM3 text grounding for a whole label preset on one plate frame.

The model loads once and the image is encoded once; each label only runs SAM3's text and
grounding heads (one SAM3 node per label would reload the model each time). Writes the seg.npz
DBS Fit Scene reads: labels (L,), masks (N, H, W) bool, mask_label (N,) into labels, scores (N,),
plus labels.json ({label: role or role:shape}).
"""

import asyncio
import io
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
from griptape.artifacts import ImageArtifact, ImageUrlArtifact
from griptape_nodes.common.project_templates.situation import BuiltInSituation
from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.huggingface.huggingface_repo_parameter import HuggingFaceRepoParameter
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter
from griptape_nodes.files.file import File
from griptape_nodes.files.project_file import ProjectFileDestination
from griptape_nodes.traits.options import Options
from griptape_nodes.traits.slider import Slider
from huggingface_hub import try_to_load_from_cache
from PIL import Image, ImageDraw

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
import labels as label_lib  # noqa: E402  (geoproj_core: presets and the text:role syntax)
import plate_io  # noqa: E402

logger = logging.getLogger("dbs_nodes_library")

CHECKPOINT_FILENAME = "sam3.pt"
# Overlay colour per role: floor green, wall pink, ceiling cyan, object warm, backdrop blue.
ROLE_COLORS = {"floor": (60, 200, 90), "wall": (230, 80, 170), "ceiling": (60, 200, 220),
               "backdrop": (70, 110, 230), "ignore": (120, 120, 120)}
OBJECT_COLORS = [(255, 170, 0), (255, 80, 40), (250, 230, 40), (200, 120, 255), (255, 130, 130), (0, 220, 180)]


class DbsSegmentLabels(SuccessFailureNode):
    """Masks for every label of a preset (floor, walls, objects...) in one SAM3 pass."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self._model_repo_parameter = HuggingFaceRepoParameter(self, repo_ids=["facebook/sam3"], parameter_name="model")
        self._model_repo_parameter.add_input_parameters()

        presets = sorted(label_lib.list_presets())
        self.add_parameter(Parameter(
            name="input_image", input_types=["ImageArtifact", "ImageUrlArtifact", "str"], type="ImageArtifact",
            tooltip="The plate frame (the same one DBS MoGe Geometry reads)."))
        self.add_parameter(Parameter(
            name="preset", input_types=["str"], type="str", default_value="urban",
            tooltip="Label preset: what to look for and the role of each (floor, wall, object...).",
            traits={Options(choices=presets)}))
        self.add_parameter(Parameter(
            name="extra_labels", input_types=["str"], type="str", default_value="",
            tooltip="More labels on top of the preset, one 'text:role' per line or comma-separated "
                    "(e.g. 'motorcycle:object, tree:object:cylinder'). 'text:ignore' drops a preset label.",
            ui_options={"multiline": True}))
        self.add_parameter(Parameter(
            name="confidence_threshold", input_types=["float"], type="float", default_value=0.35,
            tooltip="Minimum SAM3 score for a mask.", traits={Slider(min_val=0.05, max_val=0.95)}))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="",
            tooltip=plate_io.PREFIX_TIP))

        for name_, type_, tip in (
            ("seg_preview", "ImageUrlArtifact", "Masks over the plate, coloured by role, with their labels."),
            ("seg_npz", "str", "labels / masks / mask_label / scores, for DBS Fit Scene."),
            ("roles_json", "str", "{label: role} that goes with seg_npz."),
            ("num_masks", "int", "Masks found over all labels."),
            ("labels_found", "str", "label: count, for the labels that matched something."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the segmentation",
            result_details_placeholder="Segmentation results will appear here.")

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = list(self._model_repo_parameter.validate_before_node_run() or [])
        if not self.get_parameter_value("input_image"):
            errors.append(plate_io.missing("The plate", "connect a plate image (or its file path) to 'input_image'"))
        try:
            if not self._labels():
                errors.append(ValueError("No labels: pick a preset or write extra labels."))
        except Exception as e:  # LabelError: unknown role or shape
            errors.append(e)
        return errors or None

    def _labels(self) -> dict:
        return dict(label_lib.effective_labels(self.get_parameter_value("preset") or "",
                                               self.get_parameter_value("extra_labels") or ""))

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            res = await asyncio.to_thread(self._run)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v
            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: %d masks\n%s\n%s" % (res["num_masks"], res["labels_found"], res["seg_npz"])))
        except Exception as e:
            logger.error("DBS Segment Labels failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)
        finally:
            try:
                import gc
                gc.collect()
                if self.execution_device == "cuda":
                    import torch
                    torch.cuda.empty_cache()
            except Exception:
                pass

    def _run(self) -> dict:
        import torch

        roles = self._labels()
        names = list(roles)
        img = _artifact_to_pil(self.get_parameter_value("input_image"))
        W, H = img.size
        thr = float(self.get_parameter_value("confidence_threshold"))
        prefix = plate_io.file_prefix(self.get_parameter_value("file_prefix"),
                                      self.get_parameter_value("input_image"), "seg")
        self.log_params.append_to_logs("%d labels on %dx%d (preset '%s')\n"
                                       % (len(names), W, H, self.get_parameter_value("preset")))

        processor = self._load_processor(thr)
        masks, mask_label, scores = [], [], []
        dev = self.execution_device
        autocast = torch.autocast(device_type=dev, dtype=torch.bfloat16) if dev == "cuda" else torch.no_grad()
        try:
            with torch.inference_mode(), autocast:
                state = processor.set_image(img)
                for li, name in enumerate(names):
                    processor.reset_all_prompts(state)
                    processor.set_confidence_threshold(thr, state)
                    state = processor.set_text_prompt(prompt=name, state=state)
                    m = state.get("masks")
                    if m is None or m.numel() == 0:
                        continue
                    m = (m.squeeze(1) if m.ndim == 4 else m).bool().cpu().numpy()
                    sc = state.get("scores")
                    sc = sc.float().cpu().numpy().reshape(-1) if sc is not None else np.ones(len(m))
                    for k in range(len(m)):
                        if m[k].any():
                            masks.append(m[k])
                            mask_label.append(li)
                            scores.append(float(sc[k]) if k < len(sc) else 1.0)
            del state
        finally:
            processor.model.to("cpu")
            del processor

        counts = {}
        for li in mask_label:
            counts[names[li]] = counts.get(names[li], 0) + 1
        found = ", ".join("%s: %d" % (n, c) for n, c in counts.items()) or "nothing found"
        self.log_params.append_to_logs("Found %s\n" % found)

        buf = io.BytesIO()
        np.savez_compressed(buf, labels=np.array(names), masks=np.array(masks, bool).reshape(-1, H, W),
                            mask_label=np.array(mask_label, np.int32), scores=np.array(scores, np.float32))
        seg = self._dest(prefix + "_seg.npz").write_bytes(buf.getvalue()).resolve()
        roles_path = self._dest(prefix + "_labels.json").write_text(json.dumps(roles, indent=2)).resolve()
        return {"seg_npz": seg, "roles_json": roles_path, "num_masks": len(masks), "labels_found": found,
                "seg_preview": self._preview(img, masks, mask_label, names, roles, prefix)}

    def _load_processor(self, thr: float):
        _configure_triton_cc()
        from sam3 import build_sam3_image_model  # execution dependency
        from sam3.model.sam3_image_processor import Sam3Processor

        repo_id, revision = self._model_repo_parameter.get_repo_revision()
        ckpt = try_to_load_from_cache(repo_id, CHECKPOINT_FILENAME, revision=revision)
        if not isinstance(ckpt, str):
            raise FileNotFoundError("'%s' of %s is not in the Hugging Face cache: download the model first."
                                    % (CHECKPOINT_FILENAME, repo_id))
        self.log_params.append_to_logs("Loading SAM3 on %s...\n" % self.execution_device)
        model = build_sam3_image_model(checkpoint_path=ckpt, load_from_HF=False, device=self.execution_device)
        return Sam3Processor(model, device=self.execution_device, confidence_threshold=thr)

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)

    def _preview(self, img, masks, mask_label, names, roles, prefix) -> ImageUrlArtifact:
        base = img.convert("RGBA")
        overlay = np.zeros((img.height, img.width, 4), np.uint8)
        tags = []
        obj_i = 0
        # Structure first, objects last, so objects stay visible on top of the floor and walls.
        order = sorted(range(len(masks)), key=lambda i: roles[names[mask_label[i]]].split(":")[0] == "object")
        for i in order:
            name = names[mask_label[i]]
            role = roles[name].split(":")[0]
            if role == "object":
                color = OBJECT_COLORS[obj_i % len(OBJECT_COLORS)]
                obj_i += 1
            else:
                color = ROLE_COLORS.get(role, (200, 200, 200))
            overlay[masks[i]] = color + (110,)
            ys, xs = np.nonzero(masks[i])
            tags.append((int(xs.mean()), int(ys.mean()), "%s (%s)" % (name, role), color))
        out = Image.alpha_composite(base, Image.fromarray(overlay, "RGBA")).convert("RGB")
        draw = ImageDraw.Draw(out)
        for x, y, text, color in tags:
            l, t, r, b = draw.textbbox((x, y), text)
            draw.rectangle((l - 3, t - 2, r + 3, b + 2), fill=(0, 0, 0))
            draw.text((x, y), text, fill=color)
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        return ImageUrlArtifact(value=self._dest(prefix + "_preview.png").write_bytes(buf.getvalue()).location)


def _configure_triton_cc() -> None:
    """Windows: point triton at the tcc bundled in its own wheel (as the official SAM3 library does)."""
    if sys.platform != "win32" or "CC" in os.environ:
        return
    try:
        import triton
    except ImportError:
        return
    tcc = Path(triton.__file__).parent / "runtime" / "tcc" / "tcc.exe"
    if tcc.exists():
        os.environ["CC"] = str(tcc)


def _artifact_to_pil(artifact: Any) -> Image.Image:
    if isinstance(artifact, str) and artifact.strip():
        # A file path (e.g. from a Start Flow text parameter or a Nuke gizmo knob).
        path = artifact.strip().strip('"')
        path = path if os.path.isfile(path) else File(path).resolve()
        return Image.open(path).convert("RGB")
    if isinstance(artifact, dict) and isinstance(artifact.get("value"), str):
        return Image.open(io.BytesIO(File(artifact["value"]).read_bytes())).convert("RGB")
    if isinstance(artifact, ImageUrlArtifact):
        return Image.open(io.BytesIO(File(artifact.value).read_bytes())).convert("RGB")
    if isinstance(artifact, ImageArtifact):
        data = artifact.value if isinstance(artifact.value, bytes) else artifact.to_bytes()
        return Image.open(io.BytesIO(data)).convert("RGB")
    raise ValueError("Unsupported image input: %s" % type(artifact).__name__)
