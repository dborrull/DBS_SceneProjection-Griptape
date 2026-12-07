# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS MoGe Geometry: one plate frame -> metric point map, depth, normals and camera (MoGe-2).

Writes the same geo.npz / geo.json / geo.exr that DBS_SceneProjection's ComfyUI node writes,
so the rest of SceneProjection (fit, track snap, Nuke setup) reads them unchanged.

Conventions (MoGe / OpenCV camera space): X right, Y down, Z forward, units = MoGe metric
(roughly metres, scale not guaranteed). Invalid pixels (sky, masked) are 0 with mask = 0.
"""

import asyncio
import io
import os
import json
import logging
import math
import struct
import sys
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
from griptape_nodes.traits.slider import Slider
from huggingface_hub import try_to_load_from_cache
from PIL import Image

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
import plate_io  # noqa: E402  (geoproj_core)

logger = logging.getLogger("dbs_nodes_library")

CHECKPOINT_FILENAME = "model.pt"
# vitl is what DBS_SceneProjection uses; the smaller ones fit cards with less VRAM.
REPO_IDS = ["Ruicheng/moge-2-vitl-normal", "Ruicheng/moge-2-vitb-normal", "Ruicheng/moge-2-vits-normal"]


class DbsMoGeGeometry(SuccessFailureNode):
    """Monocular geometry of one plate frame with MoGe-2, saved for DBS_SceneProjection."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self._model_repo_parameter = HuggingFaceRepoParameter(self, repo_ids=REPO_IDS, parameter_name="model")
        self._model_repo_parameter.add_input_parameters()

        self.add_parameter(Parameter(
            name="input_image", input_types=["ImageArtifact", "ImageUrlArtifact", "str"], type="ImageArtifact",
            tooltip="The plate frame (sRGB / display-referred, as MoGe was trained on)."))
        self.add_parameter(Parameter(
            name="fov_x", input_types=["float"], type="float", default_value=0.0,
            tooltip="Known horizontal field of view in degrees. 0 = let MoGe estimate it."))
        self.add_parameter(Parameter(
            name="resolution_level", input_types=["int"], type="int", default_value=9,
            tooltip="0-9: detail of the inference (9 = most detail, slowest).",
            traits={Slider(min_val=0, max_val=9)}))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="",
            tooltip=plate_io.PREFIX_TIP))

        for name_, type_, tip in (
            ("depth_preview", "ImageUrlArtifact", "Inverse depth, near = bright (preview only)."),
            ("normal_preview", "ImageUrlArtifact", "Camera-space normals as RGB (preview only)."),
            ("geo_npz", "str", "points / depth / mask / normal arrays (float32)."),
            ("geo_json", "str", "Image size, depth range and camera intrinsics."),
            ("geo_exr", "str", "Z, mask, P and N channels as float EXR, for Nuke."),
            ("fov_x_deg", "float", "Horizontal field of view MoGe used."),
            ("focal_mm_36", "float", "Focal length in mm for a 36 mm horizontal aperture."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the geometry estimation",
            result_details_placeholder="Geometry results will appear here.")
        self._model = None

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = list(self._model_repo_parameter.validate_before_node_run() or [])
        if not self.get_parameter_value("input_image"):
            errors.append(plate_io.missing("The plate", "connect a plate image (or its file path) to 'input_image'"))
        return errors or None

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            image = _artifact_to_pil(self.get_parameter_value("input_image"))
            fov_x = float(self.get_parameter_value("fov_x") or 0.0)
            level = int(self.get_parameter_value("resolution_level"))
            prefix = plate_io.file_prefix(self.get_parameter_value("file_prefix"),
                                          self.get_parameter_value("input_image"), "moge")
            self.log_params.append_to_logs("Image %dx%d, resolution level %d, fov_x %s\n"
                                           % (image.width, image.height, level, fov_x or "estimated"))

            await asyncio.to_thread(self._load_model)
            self.log_params.append_to_logs("Running MoGe-2...\n")
            out = await asyncio.to_thread(self._infer, image, fov_x, level)

            self.log_params.append_to_logs("Writing geometry...\n")
            res = await asyncio.to_thread(self._write, out, prefix)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v

            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: fov_x %.2f deg, focal %.1f mm (36 mm back), valid %.1f%%, depth median %.2f\n%s"
                % (res["fov_x_deg"], res["focal_mm_36"], 100 * out["valid_ratio"], out["depth_median"],
                   res["geo_json"])))
        except Exception as e:
            logger.error("DBS MoGe Geometry failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)
        finally:
            # 8 GB cards: give the VRAM back so SAM3 and the rest can run after this node.
            self._model = None
            try:
                import gc
                gc.collect()
                if self.execution_device == "cuda":
                    import torch
                    torch.cuda.empty_cache()
            except Exception:
                pass

    def _load_model(self) -> None:
        from moge.model.v2 import MoGeModel  # execution dependency: absent on the orchestrator

        repo_id, revision = self._model_repo_parameter.get_repo_revision()
        ckpt = try_to_load_from_cache(repo_id, CHECKPOINT_FILENAME, revision=revision)
        if not isinstance(ckpt, str):
            raise FileNotFoundError("'%s' of %s is not in the Hugging Face cache: download the model first."
                                    % (CHECKPOINT_FILENAME, repo_id))
        self.log_params.append_to_logs("Loading %s on %s...\n" % (repo_id, self.execution_device))
        self._model = MoGeModel.from_pretrained(ckpt).to(self.execution_device).eval()

    def _infer(self, image: Image.Image, fov_x: float, level: int) -> dict:
        import torch

        rgb = torch.from_numpy(np.asarray(image, dtype=np.float32) / 255.0).permute(2, 0, 1)
        with torch.no_grad():
            o = self._model.infer(rgb.to(self.execution_device), resolution_level=level,
                                  fov_x=fov_x if fov_x > 0 else None,
                                  use_fp16=self.execution_device == "cuda")
        get = lambda k: o[k].float().cpu().numpy() if k in o else None  # noqa: E731
        points, depth, mask, normal, K = (get(k) for k in ("points", "depth", "mask", "normal", "intrinsics"))
        valid = np.isfinite(points).all(-1)
        if mask is not None:
            valid &= mask.astype(bool)
        z = depth if depth is not None else points[..., 2]
        zv = z[valid]
        return {"points": points, "depth": z, "normal": normal, "K": K, "valid": valid,
                "valid_ratio": float(valid.mean()),
                "depth_min": float(zv.min()) if zv.size else 0.0,
                "depth_median": float(np.median(zv)) if zv.size else 0.0,
                "depth_max": float(zv.max()) if zv.size else 0.0}

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)

    def _write(self, o: dict, prefix: str) -> dict:
        valid = o["valid"]
        H, W = valid.shape

        def clean(a):
            m = valid[..., None] if a.ndim == 3 else valid
            return np.where(m, np.nan_to_num(a, posinf=0, neginf=0), 0).astype(np.float32)

        points, z = clean(o["points"]), clean(o["depth"])
        normal = clean(o["normal"]) if o["normal"] is not None else None

        channels = {"Z": z, "mask": valid.astype(np.float32),
                    "P.x": points[..., 0], "P.y": points[..., 1], "P.z": points[..., 2]}
        arrays = {"points": points, "depth": z, "mask": valid}
        if normal is not None:
            channels.update({"N.x": normal[..., 0], "N.y": normal[..., 1], "N.z": normal[..., 2]})
            arrays["normal"] = normal
        exr = self._dest(prefix + "_geo.exr").write_bytes(exr_bytes(channels)).resolve()
        buf = io.BytesIO()
        np.savez_compressed(buf, **arrays)
        npz = self._dest(prefix + "_geo.npz").write_bytes(buf.getvalue()).resolve()

        info = {"width": W, "height": H, "convention": "opencv (x right, y down, z forward)",
                "valid_ratio": o["valid_ratio"], "depth_min": o["depth_min"],
                "depth_median": o["depth_median"], "depth_max": o["depth_max"],
                "model": self._model_repo_parameter.get_repo_revision()[0],
                "npz": npz.replace("\\", "/"), "exr": exr.replace("\\", "/")}
        fov_x_deg = focal_36 = 0.0
        if o["K"] is not None:
            k = o["K"]  # MoGe intrinsics are normalized: fx by width, fy by height.
            fx, fy, cx, cy = float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2])
            fov_x_deg = math.degrees(2 * math.atan(0.5 / fx))
            focal_36 = fx * 36.0
            info.update({"intrinsics_normalized": {"fx": fx, "fy": fy, "cx": cx, "cy": cy},
                         "focal_pixels": fx * W, "fov_x_deg": fov_x_deg,
                         "fov_y_deg": math.degrees(2 * math.atan(0.5 / fy)),
                         "focal_mm_for_haperture_36": focal_36})
        geo_json = self._dest(prefix + "_geo.json").write_text(json.dumps(info, indent=2)).resolve()

        return {"geo_npz": npz, "geo_exr": exr, "geo_json": geo_json,
                "fov_x_deg": round(fov_x_deg, 3), "focal_mm_36": round(focal_36, 2),
                "depth_preview": self._png(prefix + "_depth.png", _depth_preview(z, valid)),
                "normal_preview": self._png(prefix + "_normal.png", _normal_preview(normal, valid))}

    def _png(self, filename: str, rgb: np.ndarray) -> ImageUrlArtifact:
        buf = io.BytesIO()
        Image.fromarray(rgb).save(buf, format="PNG")
        return ImageUrlArtifact(value=self._dest(filename).write_bytes(buf.getvalue()).location)


def _depth_preview(z: np.ndarray, valid: np.ndarray) -> np.ndarray:
    inv = np.where(valid, 1.0 / np.maximum(z, 1e-6), 0.0)
    if valid.any():
        lo, hi = np.percentile(inv[valid], [1, 99])
        inv = np.clip((inv - lo) / max(hi - lo, 1e-9), 0, 1)
    g = (np.where(valid, inv, 0) * 255).astype(np.uint8)
    return np.stack([g, g, g], -1)


def _normal_preview(n: np.ndarray | None, valid: np.ndarray) -> np.ndarray:
    if n is None:
        return np.zeros(valid.shape + (3,), np.uint8)
    # OpenCV camera space -> the usual "normal map" look (x right, y up, z towards the viewer).
    rgb = np.stack([n[..., 0], -n[..., 1], -n[..., 2]], -1) * 0.5 + 0.5
    return (np.where(valid[..., None], np.clip(rgb, 0, 1), 0) * 255).astype(np.uint8)


def _exr_attr(name, type_name, payload):
    return name.encode() + b"\0" + type_name.encode() + b"\0" + struct.pack("<i", len(payload)) + payload


def exr_bytes(channels: dict) -> bytes:
    """{channel_name: HxW float array} -> bytes of an uncompressed float32 scanline EXR (numpy only).

    Same writer as DBS_SceneProjection's ComfyUI node. Kept in this file: Griptape loads each
    node module on its own, so a relative import of a sibling module fails.
    """
    names = sorted(channels)
    planes = [np.ascontiguousarray(channels[n], dtype="<f4") for n in names]
    h, w = planes[0].shape
    for n, p in zip(names, planes):
        if p.shape != (h, w):
            raise ValueError("channel %s has shape %s, expected %s" % (n, p.shape, (h, w)))
    chlist = b"".join(n.encode() + b"\0" + struct.pack("<iB3xii", 2, 0, 1, 1) for n in names) + b"\0"
    box = struct.pack("<iiii", 0, 0, w - 1, h - 1)
    header = (struct.pack("<ii", 20000630, 2)
              + _exr_attr("channels", "chlist", chlist)
              + _exr_attr("compression", "compression", b"\0")
              + _exr_attr("dataWindow", "box2i", box)
              + _exr_attr("displayWindow", "box2i", box)
              + _exr_attr("lineOrder", "lineOrder", b"\0")
              + _exr_attr("pixelAspectRatio", "float", struct.pack("<f", 1.0))
              + _exr_attr("screenWindowCenter", "v2f", struct.pack("<ff", 0.0, 0.0))
              + _exr_attr("screenWindowWidth", "float", struct.pack("<f", 1.0))
              + b"\0")
    # Each scanline: y, byte count, then every channel's row in channel-name order.
    line_bytes = 4 * w * len(names)
    offsets = np.arange(h, dtype="<u8") * (8 + line_bytes) + len(header) + 8 * h
    rows = np.stack(planes, axis=1)  # (h, nch, w)
    prefix = struct.pack("<i", line_bytes)
    return header + offsets.tobytes() + b"".join(struct.pack("<i", y) + prefix + rows[y].tobytes() for y in range(h))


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
