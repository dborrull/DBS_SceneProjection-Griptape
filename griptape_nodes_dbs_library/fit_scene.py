# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Fit Scene: MoGe geometry (+ optional labelled masks) -> projection camera and primitives.

Runs DBS_SceneProjection's geofit (numpy only, no Blender): floor, walls, boxes / shapes / cards /
relief meshes and the camera in a Z-up world. Writes fit.json (the same file SceneProjection's
Blender step writes, minus the Nuke camera, which the setup node adds) and fit_proxy_depth.npy.
"""

import asyncio
import io
import json
import logging
import os
import sys
from typing import Any

import numpy as np
from griptape.artifacts import ImageUrlArtifact
from griptape_nodes.common.project_templates.situation import BuiltInSituation
from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter
from griptape_nodes.files.project_file import ProjectFileDestination
from griptape_nodes.traits.options import Options
from griptape_nodes.traits.slider import Slider
from PIL import Image

# geofit and its helpers import each other by plain module name, as they do inside Blender.
_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

logger = logging.getLogger("dbs_nodes_library")

GEOMETRY_TYPES = ["shapes", "boxes", "cards", "relief"]


class DbsFitScene(SuccessFailureNode):
    """Fit a projection camera and simple geometry to one frame's MoGe geometry."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self.add_parameter(Parameter(
            name="geo_npz", input_types=["str"], type="str", default_value="",
            tooltip="geo.npz from DBS MoGe Geometry."))
        self.add_parameter(Parameter(
            name="geo_json", input_types=["str"], type="str", default_value="",
            tooltip="geo.json from DBS MoGe Geometry."))
        self.add_parameter(Parameter(
            name="seg_npz", input_types=["str"], type="str", default_value="",
            tooltip="Optional: seg.npz from DBS Segment Labels. Empty = geometry-only fit."))
        self.add_parameter(Parameter(
            name="roles_json", input_types=["str"], type="str", default_value="",
            tooltip="Optional: labels.json ({label: role}) that goes with seg_npz."))
        self.add_parameter(Parameter(
            name="geometry", input_types=["str"], type="str", default_value="shapes",
            tooltip="shapes: boxes, cylinders... | boxes | cards: flat cut-outs | relief: MoGe's own surface",
            traits={Options(choices=GEOMETRY_TYPES)}))
        self.add_parameter(Parameter(
            name="step", input_types=["int"], type="int", default_value=4,
            tooltip="Sample spacing in px (smaller = finer, slower).", traits={Slider(min_val=2, max_val=12)}))
        self.add_parameter(Parameter(
            name="camera_height", input_types=["float"], type="float", default_value=0.0,
            tooltip="Known camera height above the floor in metres, to set the scale. 0 = keep MoGe's."))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="",
            tooltip="Name prefix of the files written to the project's outputs. Empty: named after "
                    "MoGe's geo_npz (that is, after the plate)."))

        for name_, type_, tip in (
            ("fit_preview", "ImageUrlArtifact", "MoGe depth (left) and the fitted geometry's depth (right)."),
            ("fit_json", "str", "Camera, primitives and verification (DBS_SceneProjection fit.json)."),
            ("proxy_depth", "str", "Depth of the fitted geometry on the sample grid (.npy)."),
            ("num_primitives", "int", "Planes, boxes, shapes and meshes fitted."),
            ("lens_mm", "float", "Projection camera focal length (36 mm horizontal aperture)."),
            ("camera_height_m", "float", "Camera height above the fitted floor."),
            ("coverage", "float", "Share of valid pixels the geometry covers (0-1)."),
            ("abs_rel_median", "float", "Median |geometry depth - MoGe depth| / MoGe depth."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the fit",
            result_details_placeholder="Fit results will appear here.")

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = []
        for p in ("geo_npz", "geo_json"):
            v = self.get_parameter_value(p)
            if not v or not os.path.isfile(v):
                errors.append(ValueError("'%s' is not a file: connect DBS MoGe Geometry's %s." % (p, p)))
        seg, roles = self.get_parameter_value("seg_npz"), self.get_parameter_value("roles_json")
        if bool(seg) != bool(roles):
            errors.append(ValueError("seg_npz and roles_json go together: connect both or neither."))
        return errors or None

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            res = await asyncio.to_thread(self._fit)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v
            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: %d primitives, camera %.2f m high, %.2f mm, coverage %.1f%%, abs-rel %.2f%%\n%s"
                % (res["num_primitives"], res["camera_height_m"], res["lens_mm"], 100 * res["coverage"],
                   100 * res["abs_rel_median"], res["fit_json"])))
        except Exception as e:
            logger.error("DBS Fit Scene failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)

    def _fit(self) -> dict:
        import geofit  # from geoproj_core

        npz, js = self.get_parameter_value("geo_npz"), self.get_parameter_value("geo_json")
        seg = self.get_parameter_value("seg_npz") or None
        roles_path = self.get_parameter_value("roles_json") or None
        roles = json.load(open(roles_path, encoding="utf-8")) if roles_path else None
        geometry = self.get_parameter_value("geometry") or "shapes"
        step = int(self.get_parameter_value("step") or geofit.DEFAULT_STEP)
        height = float(self.get_parameter_value("camera_height") or 0.0) or None
        import plate_io

        prefix = plate_io.file_prefix(self.get_parameter_value("file_prefix"), npz, "fit")

        self.log_params.append_to_logs("Fitting %s, step %d px, %s...\n"
                                       % (geometry, step, "labelled" if seg else "geometry only"))
        result, proxy = geofit.fit(npz, js, height, step, seg_path=seg, roles=roles, geometry=geometry)
        for p in result["primitives"]:
            self.log_params.append_to_logs("  %s: %s%s\n" % (p["name"], p.get("shape", p.get("type")),
                                                             " (%s)" % p["label"] if p.get("label") else ""))

        buf = io.BytesIO()
        np.save(buf, proxy)
        proxy_path = self._dest(prefix + "_proxy_depth.npy").write_bytes(buf.getvalue()).resolve()
        result["proxy_depth"] = proxy_path.replace("\\", "/")
        # Round shapes, cutout cards and relief carry triangle meshes that fit.json leaves out:
        # they go to <prefix>_meshes.npz (<name>__v / <name>__f) for DBS Nuke Export.
        arrays = {}
        for p in result["primitives"]:
            if "vertices" in p:
                arrays[p["name"] + "__v"] = np.asarray(p["vertices"], np.float32)
                arrays[p["name"] + "__f"] = np.asarray(p["faces"], np.int32)
        if arrays:
            buf = io.BytesIO()
            np.savez_compressed(buf, **arrays)
            result["meshes"] = self._dest(prefix + "_meshes.npz").write_bytes(buf.getvalue()).resolve().replace("\\", "/")
        result["source"] = {"geo_npz": npz, "geo_json": js, "seg_npz": seg, "roles": roles}
        fit_json = self._dest(prefix + ".json").write_text(
            json.dumps(geofit.json_safe(result), indent=2, default=float)).resolve()

        v = result["verification"]
        return {"fit_json": fit_json, "proxy_depth": proxy_path,
                "num_primitives": len(result["primitives"]),
                "lens_mm": round(float(result["camera"]["lens_mm"]), 2),
                "camera_height_m": round(float(result["camera_height"]), 3),
                "coverage": round(float(v["coverage"]), 4),
                "abs_rel_median": round(float(v["abs_rel_median"] or 0.0), 4),
                "fit_preview": self._preview(npz, proxy, prefix)}

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)

    def _preview(self, npz: str, proxy: np.ndarray, prefix: str) -> ImageUrlArtifact:
        """MoGe depth (left) next to the fitted geometry's depth (right), same scale: where they
        differ, the fit misses something."""
        g = np.load(npz)
        z, valid = g["depth"], g["mask"].astype(bool)
        H, W = z.shape
        prox = np.asarray(Image.fromarray(proxy.astype(np.float32)).resize((W, H), Image.Resampling.NEAREST))
        inv_z = np.where(valid, 1.0 / np.maximum(z, 1e-6), 0)
        inv_p = np.where(prox > 0, 1.0 / np.maximum(prox, 1e-6), 0)
        lo, hi = np.percentile(inv_z[valid], [1, 99]) if valid.any() else (0.0, 1.0)

        def gray(inv):
            a = (np.clip((inv - lo) / max(hi - lo, 1e-9), 0, 1) * 255).astype(np.uint8)
            return np.stack([a, a, a], -1)

        side = np.concatenate([gray(inv_z), np.full((H, 8, 3), 255, np.uint8), gray(inv_p)], 1)
        img = Image.fromarray(side)
        img.thumbnail((2400, 2400))
        out = io.BytesIO()
        img.save(out, format="PNG")
        return ImageUrlArtifact(value=self._dest(prefix + "_preview.png").write_bytes(out.getvalue()).location)
