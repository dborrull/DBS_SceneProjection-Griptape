# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS Track Scale: how many track units one MoGe unit is, measured on the plate itself.

SIFT matches between the plate frame and a few other frames of its sequence, each lifted to
3D with MoGe's point at that pixel and reprojected through the tracked camera at the other
frame: the scale with the smallest median reprojection error wins (from DBS_SceneProjection's
SolveTrackScale). Writes <prefix>.json for DBS Nuke Export.
"""

import asyncio
import json
import logging
import os
import sys
from typing import Any

import numpy as np
from griptape_nodes.common.project_templates.situation import BuiltInSituation
from griptape_nodes.exe_types.core_types import Parameter, ParameterMode
from griptape_nodes.exe_types.node_types import SuccessFailureNode
from griptape_nodes.exe_types.param_components.log_parameter import LogParameter
from griptape_nodes.files.project_file import ProjectFileDestination
from griptape_nodes.traits.slider import Slider

_CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geoproj_core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

import plate_io  # noqa: E402  (geoproj_core)

logger = logging.getLogger("dbs_nodes_library")

SPREAD_WARN = 0.25   # reliable frames' scales further apart than this (relative): the track or MoGe is off
SHARP = 1.3          # a frame whose error grows less than this when the scale is 1.5x off says little


class DbsTrackScale(SuccessFailureNode):
    """Solve the scale between MoGe's geometry and a tracked camera from the plate sequence."""

    def __init__(self, name: str, metadata: dict[Any, Any] | None = None) -> None:
        super().__init__(name, metadata)

        self.add_parameter(Parameter(
            name="geo_npz", input_types=["str"], type="str", default_value="",
            tooltip="geo.npz from DBS MoGe Geometry (run with the shot camera's fov_x)."))
        self.add_parameter(Parameter(
            name="camera_file", input_types=["str"], type="str", default_value="",
            tooltip="The tracked camera: DBS Shot Camera's camera_path.",
            traits={plate_io.camera_picker()}))
        self.add_parameter(Parameter(
            name="plate", input_types=["ImageArtifact", "ImageUrlArtifact", "str"], type="ImageArtifact",
            tooltip="The plate frame MoGe ran on; the other frames are read from its sequence on disk."))
        self.add_parameter(Parameter(
            name="num_frames", input_types=["int"], type="int", default_value=8,
            tooltip="Other frames to match against (24, 12, 6 and 48 frames away, before and after).",
            traits={Slider(min_val=1, max_val=8)}))
        self.add_parameter(Parameter(
            name="file_prefix", input_types=["str"], type="str", default_value="",
            tooltip=plate_io.PREFIX_TIP))

        for name_, type_, tip in (
            ("scale_json", "str", "Scale result for DBS Nuke Export."),
            ("scale", "float", "Track units per MoGe unit."),
            ("median_px", "float", "Median reprojection error at that scale (px): below ~2 is a good solve."),
            ("matches", "int", "Matched points used."),
        ):
            self.add_parameter(Parameter(name=name_, output_type=type_, tooltip=tip,
                                         allowed_modes={ParameterMode.OUTPUT}))

        self.log_params = LogParameter(self)
        self.log_params.add_output_parameters()
        self._create_status_parameters(
            result_details_tooltip="Details about the scale",
            result_details_placeholder="Scale results will appear here.")

    def validate_before_node_run(self) -> list[Exception] | None:
        errors = []
        v = self.get_parameter_value("geo_npz")
        if not v or not os.path.isfile(v):
            errors.append(ValueError("'geo_npz' is not a file: connect DBS MoGe Geometry's geo_npz."))
        cam = self.get_parameter_value("camera_file")
        if not cam:
            errors.append(plate_io.missing("The tracked camera", "connect DBS Shot Camera's camera_path to "
                                           "'camera_file' or pick the file"))
        elif not os.path.isfile(cam):
            errors.append(ValueError("The tracked camera file does not exist: %s" % cam))
        if not self.get_parameter_value("plate"):
            errors.append(plate_io.missing("The plate", "connect the plate image (or its file path) to 'plate'"))
        return errors or None

    async def aprocess(self) -> None:
        self._clear_execution_status()
        try:
            res = await asyncio.to_thread(self._solve)
            for k, v in res.items():
                self.set_parameter_value(k, v)
                self.parameter_output_values[k] = v
            self._set_status_results(was_successful=True, result_details=(
                "SUCCESS: scale %.4f, median %.2f px, %d matches\n%s"
                % (res["scale"], res["median_px"], res["matches"], res["scale_json"])))
        except Exception as e:
            logger.error("DBS Track Scale failed", exc_info=True)
            self.log_params.append_to_logs("Error: %s\n" % e)
            self._set_status_results(was_successful=False, result_details="FAILURE: %s: %s" % (type(e).__name__, e))
            self._handle_failure_exception(e)

    def _solve(self) -> dict:
        import nuke_scene
        import plate_io
        import shot_camera

        log = lambda s: self.log_params.append_to_logs(s + "\n")
        npz = self.get_parameter_value("geo_npz")
        cam_path = self.get_parameter_value("camera_file").replace("\\", "/")
        plate = plate_io.plate_file(self.get_parameter_value("plate"))
        n = int(self.get_parameter_value("num_frames") or 4)
        prefix = plate_io.file_prefix(self.get_parameter_value("file_prefix"), plate, "dbs")

        camera = shot_camera.load_camera(cam_path)
        seq, first, last, ref = nuke_scene.plate_sequence(plate)
        if ref not in camera["frames"]:
            raise ValueError("The camera has no frame %d, the plate's." % ref)
        if first == last:
            raise ValueError("The plate is a single image: the scale needs other frames of its sequence on disk "
                             "(name.1001.png, name.1002.png...).")
        picked = shot_camera.pick_frames(camera, ref, range(first, last + 1), n)
        if not picked:
            raise ValueError("No other frame both in the plate (%d-%d) and the camera, %s frames away."
                             % (first, last, "/".join(str(abs(o)) for o in shot_camera.FRAME_OFFSETS[:4])))
        ref_rgb = plate_io.load_rgb(plate)
        others = []
        for f in picked:
            img = plate_io.load_rgb(plate_io.frame_path(seq, f))
            if img.shape != ref_rgb.shape:
                raise ValueError("Frame %d is %dx%d, the plate frame %dx%d."
                                 % (f, img.shape[1], img.shape[0], ref_rgb.shape[1], ref_rgb.shape[0]))
            others.append((f, img))
        points = np.load(npz)["points"]
        log("Reference frame %d, matching against %s" % (ref, ", ".join(str(f) for f in picked)))

        res = shot_camera.solve_scale(points, ref_rgb, others, camera, ref, log=log)
        if res["scale"] is None:
            raise ValueError("Too few matches between the frames (%d): the plate may be too blurry or uniform."
                             % res["matches"])
        log("Scale %.4f, median reprojection %.2f px, %d matches, %d triangulated points"
            % (res["scale"], res["median_px"], res["matches"], len(res["points"])))
        per = [v["scale"] for v in res["per_frame"].values() if v["sharpness"] >= SHARP]
        for f, v in sorted(res["per_frame"].items()):
            log("  frame %s: scale %.4f, %.2f px, %s" % (f, v["scale"], v["median_px"],
                "reliable" if v["sharpness"] >= SHARP else "flat (little parallax), barely counts"))
        if not per:
            log("WARNING: no frame has enough parallax for a reliable scale (the camera mostly turns or "
                "moves along its view): try more frames or another plate frame.")
        elif len(per) > 1 and (max(per) - min(per)) / res["scale"] > SPREAD_WARN:
            log("WARNING: the reliable frames disagree by more than %d%%: check the track and that MoGe ran "
                "with the shot's lens (DBS Shot Camera's fov_x)." % round(100 * SPREAD_WARN))
        if res["median_px"] > 3:
            log("WARNING: median error above 3 px: the scale is unreliable.")

        res.update({"camera_file": cam_path, "geo_npz": npz, "plate": plate})
        out = self._dest(prefix + "_track_scale.json").write_text(json.dumps(res, indent=1, default=float)).resolve()
        return {"scale_json": out.replace("\\", "/"), "scale": round(res["scale"], 6),
                "median_px": round(res["median_px"], 3), "matches": res["matches"]}

    def _dest(self, filename: str) -> ProjectFileDestination:
        return ProjectFileDestination.from_situation_in_workflow(
            self.workflow, filename, BuiltInSituation.SAVE_NODE_OUTPUT, node_name=self.name)
