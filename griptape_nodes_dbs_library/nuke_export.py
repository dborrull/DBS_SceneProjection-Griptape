# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Nuke Export: a DBS Fit Scene result -> USD scene + Nuke projection script.

Writes <prefix>_scene.usd (the fitted geometry in Nuke's axes, Y up, metres, grouped under
/structure, /objects and /backdrop, plus the camera at /cameras/plate_cam) and <prefix>.nk:
the plate as a Read (the whole sequence when the image is one frame of it), and a Group with
the projection camera at that frame, Project3DShader, GeoImport of the USD, GeoBindMaterial,
GeoTransform (live 'scene scale'), GeoScene and ScanlineRender2 (Nuke's USD 3D system, 15+).

With a tracked camera (DBS Shot Camera's camera_path) and DBS Track Scale's scale_json, the
geometry is placed in the track's world, the projection camera is the shot camera at the
plate's frame and the render goes through the animated shot camera.
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
from typing import Any

from griptape_nodes.common.project_templates.situation import BuiltInSituation
from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter
from griptape_nodes.files.project_file import ProjectFileDestination

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

import plate_io  # noqa: E402  (geoproj_core)

logger = logging.getLogger("dbs_nodes_library")


class DbsNukeExport(SuccessFailureNode):
    """Turn a DBS Fit Scene result into a USD scene and a ready-to-open Nuke projection script."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self.add_parameter(Parameter(
            name="fit_json", input_types=["str"], type="str", default_value="",
            tooltip="fit.json from DBS Fit Scene."))
        self.add_parameter(Parameter(
            name="plate", input_types=["ImageArtifact", "ImageUrlArtifact", "str"], type="ImageArtifact",
            tooltip="The plate frame the geometry was fitted on (the same image as DBS MoGe Geometry). "
                    "When it is one frame of a numbered sequence, Nuke reads the whole sequence."))
        self.add_parameter(Parameter(
            name="camera_file", input_types=["str"], type="str", default_value="",
            tooltip="Optional: the tracked camera (DBS Shot Camera's camera_path). Needs scale_json.",
            traits={plate_io.camera_picker()}))
        self.add_parameter(Parameter(
            name="scale_json", input_types=["str"], type="str", default_value="",
            tooltip="Optional: DBS Track Scale's scale_json, with camera_file."))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="",
            tooltip=plate_io.PREFIX_TIP))

        for name_, type_, tip in (
            ("nk_file", "str", "Nuke script: File > Open it in Nuke 15+ (USD 3D system)."),
            ("usd_file", "str", "The scene as USD: geometry and projection camera, Y up, metres."),
            ("num_meshes", "int", "Meshes written to the USD."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the export",
            result_details_placeholder="Export results will appear here.")

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = []
        fit = self.get_parameter_value("fit_json")
        if not fit or not os.path.isfile(fit):
            errors.append(ValueError("'fit_json' is not a file: connect DBS Fit Scene's fit_json."))
        if not self.get_parameter_value("plate"):
            errors.append(plate_io.missing("The plate", "connect the plate image (or its file path) to 'plate'"))
        cam, sc = self.get_parameter_value("camera_file"), self.get_parameter_value("scale_json")
        if bool(cam) != bool(sc):
            errors.append(ValueError("camera_file and scale_json go together: connect both (tracked camera) "
                                     "or neither (still projection)."))
        for p, v in (("camera_file", cam), ("scale_json", sc)):
            if v and not os.path.isfile(v):
                errors.append(ValueError("'%s' is not a file: %s" % (p, v)))
        return errors or None

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            res = await asyncio.to_thread(self._export)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v
            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: %d meshes\nNuke script: %s\nUSD: %s" % (res["num_meshes"], res["nk_file"], res["usd_file"])))
        except Exception as e:
            logger.error("DBS Nuke Export failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)

    def _export(self) -> dict:
        import nuke_scene  # from geoproj_core
        import shot_camera

        log = self.log_params.append_to_logs
        fit_path = self.get_parameter_value("fit_json")
        plate = plate_io.plate_file(self.get_parameter_value("plate"))
        prefix = plate_io.file_prefix(self.get_parameter_value("file_prefix"), plate, "nuke")
        fit = nuke_scene.load_fit(fit_path)
        seq, first, last, ref = nuke_scene.plate_sequence(plate)

        shot = None
        cam_path = self.get_parameter_value("camera_file")
        if cam_path:
            with open(self.get_parameter_value("scale_json"), encoding="utf-8") as f:
                sj = json.load(f)
            if not sj.get("scale"):
                raise ValueError("scale_json has no scale: DBS Track Scale did not solve.")
            if sj.get("ref") not in (None, ref):
                raise ValueError("The scale was solved at frame %s, the plate here is frame %d." % (sj["ref"], ref))
            camera = shot_camera.load_camera(cam_path)
            shot = nuke_scene.shot_setup(fit, camera, ref, sj["scale"])
            lens_fit, lens_shot = fit["camera"]["lens_mm"], shot["frame"]["focal"] * 36.0 / shot["frame"]["haperture"]
            log("Tracked camera %s, frames %d-%d; scale %.4f track units per metre of the fit (%.2f px).\n"
                % (camera["name"], min(camera["frames"]), max(camera["frames"]), shot["scale"],
                   sj.get("median_px") or 0))
            if abs(lens_fit / lens_shot - 1) > 0.02:
                log("WARNING: the fit's lens (%.1f mm on a 36 mm back) is not the shot's (%.1f mm): run DBS "
                    "MoGe Geometry with DBS Shot Camera's fov_x, or the geometry will not line up.\n"
                    % (lens_fit, lens_shot))
        if not fit.get("meshes"):
            self.log_params.append_to_logs(
                "This fit.json has no meshes file (made before DBS Nuke Export existed): round shapes "
                "and cutout cards are written as boxes and plain cards. Run DBS Fit Scene again for them.\n")

        # pxr writes to a path: build the USD in a temp folder, then store it in the project.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_usd = os.path.join(tmp, "scene.usd")
            prims = nuke_scene.write_usd(tmp_usd, fit, shot=shot)
            with open(tmp_usd, "rb") as f:
                usd_bytes = f.read()
        usd_path = self._dest(prefix + "_scene.usd").write_bytes(usd_bytes).resolve().replace("\\", "/")
        self.log_params.append_to_logs("USD: %d meshes -> %s\n" % (len(prims), usd_path))

        v = fit.get("verification", {})
        info = "%d meshes, lens %.1f mm, camera %.2f m above the floor, fit error %.1f%%" % (
            len(prims), fit["camera"]["lens_mm"], fit.get("camera_height", 0.0),
            100 * (v.get("abs_rel_median") or 0.0))
        if shot:
            info += "; tracked camera, scale %.4f" % shot["scale"]
        nk = nuke_scene.nk_script(usd_path, fit, plate, prims, info=info, shot=shot)
        nk_path = self._dest(prefix + ".nk").write_text(nk).resolve().replace("\\", "/")
        self.log_params.append_to_logs("Nuke script: %s\nPlate %s (frames %d-%d), projected at frame %d\n"
                                       % (nk_path, seq, first, last, ref))
        return {"nk_file": nk_path, "usd_file": usd_path, "num_meshes": len(prims)}

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)

