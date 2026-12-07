# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Nuke Export: a DBS Fit Scene result -> USD scene + Nuke projection script.

Writes <prefix>_scene.usd (the fitted geometry in Nuke's axes, Y up, metres, grouped under
/structure, /objects and /backdrop, plus the camera at /cameras/plate_cam) and <prefix>.nk:
the plate as a Read (the whole sequence when the image is one frame of it), and a Group with
the projection camera at that frame, Project3DShader, GeoImport of the USD, GeoBindMaterial,
GeoTransform (live 'scene scale'), GeoScene and ScanlineRender2 (Nuke's USD 3D system, 15+).
"""

import asyncio
import logging
import os
import sys
import tempfile
from typing import Any

from griptape.artifacts import ImageArtifact, ImageUrlArtifact
from griptape_nodes.common.project_templates.situation import BuiltInSituation
from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter
from griptape_nodes.files.file import File
from griptape_nodes.files.project_file import ProjectFileDestination

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

logger = logging.getLogger("dbs_nodes_library")


class DbsNukeExport(SuccessFailureNode):
    """Turn a DBS Fit Scene result into a USD scene and a ready-to-open Nuke projection script."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self.add_parameter(Parameter(
            name="fit_json", input_types=["str"], type="str", default_value="",
            tooltip="fit.json from DBS Fit Scene."))
        self.add_parameter(Parameter(
            name="plate", input_types=["ImageArtifact", "ImageUrlArtifact"], type="ImageArtifact",
            tooltip="The plate frame the geometry was fitted on (the same image as DBS MoGe Geometry). "
                    "When it is one frame of a numbered sequence, Nuke reads the whole sequence."))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="nuke",
            tooltip="Name prefix of the files written to the project's outputs."))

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
            errors.append(ValueError("Connect the plate image to 'plate'."))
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

        fit_path = self.get_parameter_value("fit_json")
        prefix = (self.get_parameter_value("file_prefix") or "nuke").strip()
        plate = _plate_path(self.get_parameter_value("plate"))
        fit = nuke_scene.load_fit(fit_path)
        if not fit.get("meshes"):
            self.log_params.append_to_logs(
                "This fit.json has no meshes file (made before DBS Nuke Export existed): round shapes "
                "and cutout cards are written as boxes and plain cards. Run DBS Fit Scene again for them.\n")

        # pxr writes to a path: build the USD in a temp folder, then store it in the project.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_usd = os.path.join(tmp, "scene.usd")
            prims = nuke_scene.write_usd(tmp_usd, fit)
            with open(tmp_usd, "rb") as f:
                usd_bytes = f.read()
        usd_path = self._dest(prefix + "_scene.usd").write_bytes(usd_bytes).resolve().replace("\\", "/")
        self.log_params.append_to_logs("USD: %d meshes -> %s\n" % (len(prims), usd_path))

        v = fit.get("verification", {})
        info = "%d meshes, lens %.1f mm, camera %.2f m above the floor, fit error %.1f%%" % (
            len(prims), fit["camera"]["lens_mm"], fit.get("camera_height", 0.0),
            100 * (v.get("abs_rel_median") or 0.0))
        nk = nuke_scene.nk_script(usd_path, fit, plate, prims, info=info)
        nk_path = self._dest(prefix + ".nk").write_text(nk).resolve().replace("\\", "/")
        seq, first, last, ref = nuke_scene.plate_sequence(plate)
        self.log_params.append_to_logs("Nuke script: %s\nPlate %s (frames %d-%d), projected at frame %d\n"
                                       % (nk_path, seq, first, last, ref))
        return {"nk_file": nk_path, "usd_file": usd_path, "num_meshes": len(prims)}

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)


def _plate_path(artifact: Any) -> str:
    """Absolute path of the plate on disk: Nuke's Read needs the file itself, not its pixels."""
    if isinstance(artifact, dict):
        value = artifact.get("value")
    elif isinstance(artifact, ImageUrlArtifact):
        value = artifact.value
    elif isinstance(artifact, ImageArtifact):
        raise ValueError("The plate arrived as pixels without a file: load it with Load Image from a file.")
    else:
        value = str(artifact)
    if not value or not isinstance(value, str):
        raise ValueError("The plate has no file path.")
    path = value if os.path.isfile(value) else File(value).resolve()
    if not os.path.isfile(path):
        raise ValueError("The plate file was not found: %s" % path)
    return path.replace("\\", "/")
