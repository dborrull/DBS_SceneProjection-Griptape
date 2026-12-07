# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Shot Camera: a tracked camera (from Nuke or USD) at the plate's frame.

Reads <name>.dbs_camera.json (nuke/dbs_export_camera.py) or a USD file with an animated
camera, picks the frame of the plate image (its frame number) and gives the lens as a field
of view for DBS MoGe Geometry's fov_x: MoGe then measures the scene with the real lens.
"""

import asyncio
import logging
import os
import sys
from typing import Any

from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

import plate_io  # noqa: E402  (geoproj_core)

logger = logging.getLogger("dbs_nodes_library")


class DbsShotCamera(SuccessFailureNode):
    """Read a tracked camera and give its lens at the plate's frame."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self.add_parameter(Parameter(
            name="camera_file", input_types=["str"], type="str", default_value="",
            tooltip="The tracked camera: <name>.dbs_camera.json (run nuke/dbs_export_camera.py in Nuke "
                    "with the camera selected) or a .usd/.usda/.usdc with an animated camera.",
            traits={plate_io.camera_picker()}))
        self.add_parameter(Parameter(
            name="plate", input_types=["ImageArtifact", "ImageUrlArtifact", "str"], type="ImageArtifact",
            tooltip="The plate frame (one image of the numbered sequence): its frame number picks the "
                    "camera's frame."))

        for name_, type_, tip in (
            ("fov_x", "float", "Horizontal field of view in degrees: connect it to DBS MoGe Geometry's fov_x."),
            ("lens_mm", "float", "Focal length at the plate's frame."),
            ("ref_frame", "int", "The plate's frame number."),
            ("camera_path", "str", "The camera file, to pass on to DBS Track Scale and DBS Nuke Export."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the camera",
            result_details_placeholder="Camera details will appear here.")

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = []
        cam = self.get_parameter_value("camera_file")
        if not cam:
            errors.append(plate_io.missing("The tracked camera", "pick the .dbs_camera.json or USD in 'camera_file'"))
        elif not os.path.isfile(cam):
            errors.append(ValueError("The tracked camera file does not exist: %s" % cam))
        if not self.get_parameter_value("plate"):
            errors.append(plate_io.missing("The plate", "connect the plate image (or its file path) to 'plate'"))
        return errors or None

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            res = await asyncio.to_thread(self._read)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v
            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: frame %d, lens %.2f mm, fov_x %.3f deg" % (res["ref_frame"], res["lens_mm"], res["fov_x"])))
        except Exception as e:
            logger.error("DBS Shot Camera failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)

    def _read(self) -> dict:
        import nuke_scene
        import plate_io
        import shot_camera

        path = self.get_parameter_value("camera_file").replace("\\", "/")
        plate = plate_io.plate_file(self.get_parameter_value("plate"))
        camera = shot_camera.load_camera(path)
        _, first, last, ref = nuke_scene.plate_sequence(plate)
        frames = sorted(camera["frames"])
        self.log_params.append_to_logs("Camera %s (%s): frames %d-%d. Plate frames %d-%d, this one %d.\n"
                                       % (camera["name"], camera["source"], frames[0], frames[-1], first, last, ref))
        if ref not in camera["frames"]:
            raise ValueError("The camera has no frame %d (it has %d-%d): the plate's frame number must be "
                             "a frame of the track." % (ref, frames[0], frames[-1]))
        f = camera["frames"][ref]
        if any(abs(camera["frames"][k]["focal"] - f["focal"]) > 1e-3 for k in frames):
            self.log_params.append_to_logs("The focal length is animated (zoom): MoGe uses frame %d's.\n" % ref)
        if any(abs(x) > 1e-4 for x in f["win_translate"]):
            self.log_params.append_to_logs("The camera has a window translate (off-centre lens): MoGe assumes "
                                           "a centred one, so its geometry is slightly off.\n")
        return {"fov_x": round(shot_camera.fov_x_deg(f), 4), "lens_mm": round(f["focal"], 3),
                "ref_frame": ref, "camera_path": path}
