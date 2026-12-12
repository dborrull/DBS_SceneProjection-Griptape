# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS_SceneProjection for Griptape: run the DBS projection workflow from Nuke, on your Griptape Nodes engine.

DBS button of the Nodes toolbar > DBS_SceneProjection_Griptape, with the plate's Read and the tracked
camera selected (both come connected). Press Run: a new vNNN folder is made in 'output folder'
(empty: <script folder>/griptape_projection/<node>), the camera is exported there
(<camera>.dbs_camera.json), the plate frame is the Read's file at the reference frame (any other
node is rendered there), and the workflow template (tracked with a camera, still without) runs on the Griptape Nodes engine
already running on this machine (`gtn engine`), with its models and GPU. When it finishes, the
.nk and .usd paths appear on the node; 'Import setup' pastes the projection setup in the script.

Runs in a background thread: Nuke stays usable. Talks to the engine with `gtn request`.

Install: in ~/.nuke/menu.py
    nuke.pluginAddPath("<this repo>/nuke")
    import dbs_griptape
    dbs_griptape.install_menu()
"""

import json
import math
import re
import os
import subprocess
import tempfile
import threading
import time
import uuid

import nuke

import dbs_export_camera

NAME = "DBS_SceneProjection_Griptape"
HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS = os.path.join(os.path.dirname(HERE), "griptape_nodes_dbs_library", "workflows")
PIPE = r"\\.\pipe\griptape_nodes_%s"     # the engine's local_socket driver (Windows)
ENGINES_JSON = os.path.join(os.path.expanduser("~"), ".local", "share", "griptape_nodes", "engines.json")
POLL_S = 4
TIMEOUT_S = 3600

TEMPLATE = r"""set cut_paste_input [stack 0]
push $cut_paste_input
Group {
 inputs 2
 name %(name)s
 tile_color 0x3f7f6fff
 note_font "Verdana Bold"
 addUserKnob {20 dbs l "DBS Griptape"}
 addUserKnob {26 _help l "" +STARTLINE T "Input 'plate': the plate (a Read, or the undistorted plate). Input 'camera': the tracked camera (none: still projection).\nSet the reference frame and press Run. Needs the Griptape Nodes engine running (gtn engine)."}
 addUserKnob {22 test_connection l "Test connection" t "Is the Griptape Nodes engine running, and has it the DBS Library?" T "import dbs_griptape\ndbs_griptape.test_connection()" +STARTLINE}
 addUserKnob {26 div_plate l plate}
 addUserKnob {3 ref_frame l "reference frame" t "Frame of the plate that is analysed and projected (a FrameHold keeps it)."}
 ref_frame %(ref)d
 addUserKnob {22 set_ref l "set to current frame" -STARTLINE T "nuke.thisNode()\['ref_frame'\].setValue(int(nuke.frame()))"}
 addUserKnob {4 in_color l "input color" t "viewer transform: send what you see in the Viewer (MoGe expects a display image). sRGB: always plain sRGB. Only for a plate Nuke renders (an undistort...): a Read's own file is sent as it is." M {"viewer transform" sRGB}}
 addUserKnob {26 div_cam l camera}
 addUserKnob {26 cam_info l "" +STARTLINE T "<i>tracked camera to 'camera'. Without one, the lens and height below are used</i>"}
 addUserKnob {7 focal l "focal (mm, 0 = estimate)" t "Known focal length in mm (without a 'camera' input). 0 = let MoGe estimate it (expect ~10-20%% error)." R 0 200}
 addUserKnob {7 haperture l "film back width (mm)" t "Film back width in mm that goes with the focal." R 1 60}
 haperture 36
 addUserKnob {7 camera_height l "camera height (0 = auto)" t "Camera height above the floor in metres (e.g. 1.6), to set the scale (without a 'camera' input). 0 = MoGe's own scale." R 0 10}
 addUserKnob {26 div_seg l labels}
 addUserKnob {4 label_preset l "label preset" M {urban interior exterior all}}
 addUserKnob {22 show_labels l "show labels" t "Show the labels that will be sent (preset + extra)." -STARTLINE T "import dbs_griptape\ndbs_griptape.show_labels(nuke.thisNode())"}
 addUserKnob {52 labels_ui l "extra labels" +STARTLINE t "Your own labels on top of the preset, one per line (or comma-separated), text:role. Roles: floor, wall, ceiling, object, backdrop, ignore. A third field forces the shape: sofa:object:box, tree:object:cylinder. text:ignore drops a preset label." T "__import__('dbs_griptape').LabelsEditor()"}
 addUserKnob {1 extra_labels +INVISIBLE}
 addUserKnob {26 div_build l geometry}
 addUserKnob {4 geometry l geometry M {shapes boxes cards relief}}
 addUserKnob {1 file_prefix l "file prefix" t "Empty: named after the plate (shot.1500.png -> shot_1500)."}
 addUserKnob {26 div_out l output}
 addUserKnob {2 out_dir l "output folder" t "Where each run is written (vNNN subfolders): plate frames, camera, geometry, .nk and .usd. Empty = next to the script."}
 addUserKnob {26 div_run l ""}
 addUserKnob {22 run l "<b>  Run  </b>" T "import dbs_griptape\ndbs_griptape.run(nuke.thisNode())" +STARTLINE}
 addUserKnob {26 status l "" +STARTLINE T "Ready."}
 addUserKnob {26 _out l "<b>Result</b>"}
 addUserKnob {2 nk_file l ".nk"}
 addUserKnob {2 usd_file l ".usd"}
 addUserKnob {1 scale l "track scale" t "Track units per MoGe unit, and the median reprojection error (px)."}
 addUserKnob {22 import_setup l "Import setup" T "import dbs_griptape\ndbs_griptape.import_setup(nuke.thisNode())" +STARTLINE}
 addUserKnob {26 ver l "" +STARTLINE T "<small>DBS_SceneProjection for Griptape v%(ver)s  -  by David Borrull</small>"}
 addUserKnob {1 _workflow_id l "" +INVISIBLE}
}
 Input {
  inputs 0
  name camera
  number 1
 }
 Input {
  inputs 0
  name plate
 }
 Output {
  name Output1
 }
end_group
"""


# ---- the engine ------------------------------------------------------------------------------

class EngineError(Exception):
    pass


def _engine_id():
    try:
        with open(ENGINES_JSON, encoding="utf-8") as f:
            d = json.load(f)
        return d.get("default_engine_id") or d["engines"][0]["id"]
    except Exception:
        raise EngineError("No Griptape Nodes engine found on this machine (%s)." % ENGINES_JSON)


def _exchange(eid, line_out, rid):
    """Write the request on the engine's local pipe and read lines until its result."""
    topic = "engines/%s/response" % eid
    for i in range(50):         # "all pipe instances are busy" (another request): retry a moment
        try:
            f = open(PIPE % eid, "r+b", buffering=0)
            break
        except FileNotFoundError:
            raise EngineError("The Griptape Nodes engine is not running: start it with 'gtn engine'.")
        except OSError:
            if i == 49:
                raise
            time.sleep(0.2)
    with f:
        # Subscribed first, on the same connection: the engine sends a result only to the
        # connections subscribed to its topic.
        f.write((json.dumps({"type": "subscribe", "topic": topic, "payload": {}}) + "\n").encode())
        f.write(line_out)
        buf = b""
        while True:
            chunk = f.read(65536)
            if not chunk:
                raise EngineError("The Griptape Nodes engine closed the connection.")
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if line.strip():
                    r = json.loads(line.decode("utf-8", "replace"), strict=False)
                    if (r.get("type") in ("success_result", "failure_result")
                            and (r.get("payload") or {}).get("request_id") == rid):
                        return r


def request(payload, workflow_id=None, timeout=300):
    """Send one request to the running engine; the result dict, or EngineError.

    Straight on the engine's local pipe (what `gtn request` does inside): milliseconds, where
    starting the gtn command took ~20 s per request."""
    eid = _engine_id()
    body = dict(payload)
    rtype = body.pop("request_type")
    rid = uuid.uuid4().hex[:12]
    msg = {"type": "EventRequest", "topic": "engines/%s/request" % eid,
           "payload": {"event_type": "EventRequest", "request_type": rtype, "request_id": rid,
                       "response_topic": "engines/%s/response" % eid, "request": body}}
    if workflow_id:
        msg["payload"]["open_workflow_id"] = workflow_id
    done = {}

    def _talk():
        try:
            done["r"] = _exchange(eid, (json.dumps(msg) + "\n").encode(), rid)
        except Exception as e:
            done["e"] = e
    t = threading.Thread(target=_talk, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise EngineError("The Griptape Nodes engine did not answer %s in %d s." % (rtype, timeout))
    if "e" in done:
        e = done["e"]
        raise e if isinstance(e, EngineError) else EngineError(
            "Could not talk to the Griptape Nodes engine (is it running? 'gtn engine'): %s" % e)
    pl = done["r"].get("payload") or {}
    if pl.get("event_type") != "EventResultSuccess":
        res = pl.get("result") or {}
        msgs = [m.get("message") for m in (res.get("result_details") or {}).get("result_details", [])]
        raise EngineError("%s failed: %s" % (rtype, "; ".join(m for m in msgs if m) or str(pl)[-400:]))
    return pl.get("result") or {}


def _gpu():
    """'NVIDIA GeForce RTX ... / 24.0 GB', from nvidia-smi (the engine runs on this machine)."""
    try:
        p = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        name, mb = p.stdout.decode("utf-8", "replace").splitlines()[0].rsplit(",", 1)
        return "%s\nVRAM: %.1f GB" % (name.strip(), float(mb) / 1024.0)
    except Exception:
        return "GPU: unknown (nvidia-smi not found)"


def test_connection():
    """The node's Test connection button. Is the Griptape Nodes engine running, and has it the DBS Library?"""
    try:
        v = request({"request_type": "GetEngineVersionRequest"}, timeout=30)
        libs = request({"request_type": "ListRegisteredLibrariesRequest"}, timeout=30).get("libraries") or []
    except EngineError as e:
        nuke.message("Griptape Nodes: NOT connected.\n\n%s" % e)
        return
    dbs = "DBS Library: loaded" if "DBS Library" in libs else \
        "DBS Library: NOT loaded (add it in Griptape Nodes > Settings > Libraries)"
    nuke.message("Connected to Griptape Nodes %s.%s.%s\n%s\n%s\n\nLibraries: %s" % (
        v.get("major"), v.get("minor"), v.get("patch"), _gpu(), dbs, ", ".join(libs)))


def _get(node, param, wf):
    return request({"request_type": "GetParameterValueRequest", "node_name": node, "parameter_name": param},
                   wf).get("value")


# ---- the node --------------------------------------------------------------------------------

def _ui(node, **knobs):
    """Set knobs from any thread."""
    def apply():
        try:
            for k, v in knobs.items():
                node[k].setValue(v)
        except ValueError:          # the node was deleted
            pass
    nuke.executeInMainThread(apply)


def _script_folder_and_stem():
    script = nuke.root().name()
    if script and script != "Root":
        return os.path.dirname(script), os.path.splitext(os.path.basename(script))[0]
    return os.path.expanduser("~"), "untitled"


# DBS Track Scale matches the plate frame against these other frames (geoproj_core/shot_camera.py
# FRAME_OFFSETS): a plate rendered from Nuke writes them too, as DBS_SceneProjection does.
SCALE_OFFSETS = (-24, -12, 12, 24, -6, 6, -48, 48)


def _default_out_dir(node):
    """<script folder>/griptape_projection/<node name> (the temp folder for an unsaved script), as
    DBS_SceneProjection's geo_projection/<node name>."""
    script = nuke.root().name()
    base = os.path.dirname(script) if script and script != "Root" else tempfile.gettempdir()
    return os.path.join(base, "griptape_projection", node.name()).replace("\\", "/")


def _next_version_dir(base):
    """base/v001, v002...: the first free one."""
    n = 0
    if os.path.isdir(base):
        for d in os.listdir(base):
            m = re.match(r"^v(\d{3,})$", d)
            if m and os.path.isdir(os.path.join(base, d)):
                n = max(n, int(m.group(1)))
    return os.path.join(base, "v%03d" % (n + 1)).replace("\\", "/")


LIBRARY = os.path.join(os.path.dirname(HERE), "griptape_nodes_dbs_library")
IN_VIEWER = "viewer transform"
LUT = "__lut__"
CS_SRGB = ("sRGB - Texture", "srgb_tx", "sRGB Encoded Rec.709 (sRGB)", "Output - sRGB", "sRGB")


def _library_version():
    try:
        with open(os.path.join(LIBRARY, "griptape-nodes-library.json"), encoding="utf-8") as f:
            return json.load(f)["metadata"]["library_version"]
    except Exception:
        return "?"


def _labels_module():
    """geoproj_core/labels.py of the library (plain Python, no numpy): the same presets the
    engine's DBS Segment Labels reads."""
    import importlib.util
    import sys
    mod = sys.modules.get("dbs_griptape_labels")
    if mod is None:     # by path, under its own name: another 'labels' module may be on Nuke's path
        spec = importlib.util.spec_from_file_location(
            "dbs_griptape_labels", os.path.join(LIBRARY, "geoproj_core", "labels.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules["dbs_griptape_labels"] = mod
    return mod


def show_labels(node):
    """The node's 'show labels' button: preset + extra labels, by role (as DBS_SceneProjection)."""
    lab = _labels_module()
    extra = node["extra_labels"].value() if "extra_labels" in node.knobs() else ""
    try:
        found = lab.effective_labels(node["label_preset"].value(), extra)
    except Exception as e:          # LabelError: unknown role or shape
        nuke.message(str(e))
        return
    by_role = {}
    for k, r in found.items():
        base, _, shape = r.partition(":")
        by_role.setdefault(base, []).append("%s (%s)" % (k, shape) if shape else k)
    nuke.message("%d labels (%s + extra):\n\n%s" % (len(found), node["label_preset"].value(), "\n".join(
        "%s: %s" % (r, ", ".join(by_role[r])) for r in lab.ROLES if r in by_role)))


LABELS_PLACEHOLDER = ("one label per line:  text:role   or   text:object:shape\n"
                      "e.g.   lamp:object:revolve\n"
                      "       rug:floor\n"
                      "       painting:ignore\n"
                      "roles: floor wall ceiling object backdrop ignore - shapes: box card cylinder cone "
                      "sphere revolve relief")


class LabelsEditor(object):
    """The 'extra labels' box (a PyCustom_Knob), as DBS_SceneProjection's: tall and always open,
    where Nuke's own multiline knob shows one line with a scroll bar. The text is kept in the
    node's hidden 'extra_labels' knob, which is all the rest of the code reads."""

    def __init__(self):
        self.node = nuke.thisNode()
        self.edit = None

    def makeUI(self):
        try:
            from PySide6 import QtWidgets
        except ImportError:
            from PySide2 import QtWidgets
        self.edit = QtWidgets.QPlainTextEdit()
        self.edit.setPlaceholderText(LABELS_PLACEHOLDER)
        self.edit.setMinimumHeight(110)
        self.edit.setPlainText(self.node["extra_labels"].value())
        self.edit.textChanged.connect(self._changed)
        return self.edit

    def _changed(self):
        text = self.edit.toPlainText()
        if text != self.node["extra_labels"].value():
            self.node["extra_labels"].setValue(text)

    def updateValue(self):
        """Called by Nuke when the knob changes from outside (undo, script load)."""
        if self.edit is not None and self.edit.toPlainText() != self.node["extra_labels"].value():
            self.edit.setPlainText(self.node["extra_labels"].value())


# ---- plate colour (as DBS_SceneProjection / ComfyBridge) --------------------------------------

def _parse_viewer_process(text):
    """'ACES 1.0 - SDR Video (sRGB - Display)' -> ('sRGB - Display', 'ACES 1.0 - SDR Video');
    'sRGB' (Nuke colour management) -> (LUT, 'sRGB'); '' / 'None' -> None."""
    text = (text or "").strip()
    m = re.match(r"^(.+?)\s*\((.+)\)$", text)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    if text and text.lower() not in ("none", "raw"):
        return LUT, text
    return None


def _viewer_process():
    """(display, view) of the active Viewer's transform, (LUT, name), or None."""
    name = None
    try:
        av = nuke.activeViewer()
        if av is not None:
            name = av.node().name()
    except Exception:
        name = None
    for n in ([name] if name else []) + ["Viewer1"]:
        try:
            return _parse_viewer_process(nuke.knob(n + ".viewerProcess"))
        except Exception:
            continue
    return None


def _working_space():
    for k in ("workingSpaceLUT", "colorManagement_workingSpace"):
        try:
            v = nuke.root()[k].value()      # the name (nuke.knob() gives a menu's index)
            if v and not str(v).isdigit():
                return v
        except Exception:
            pass        # not every Nuke setup has it
    return "scene_linear"


def _pick_colorspace(write, candidates):
    """The first of `candidates` the Write's colorspace menu has (case ignored), else None."""
    try:
        have = {v.split("\t")[0].split("/")[-1].lower(): v.split("\t")[0] for v in write["colorspace"].values()}
    except Exception:
        return None
    for c in candidates:
        if c.lower() in have:
            return have[c.lower()]
    return None


def _colour_for_png(node, src, write):
    """Set up how the plate is written: 'viewer transform' (an OCIODisplay with the Viewer's
    display/view before a raw Write, or the Viewer's LUT on the Write) or plain sRGB. Returns the
    node the Write must read (src, or the OCIODisplay it made: the caller deletes it)."""
    mode = node["in_color"].value() if "in_color" in node.knobs() else "sRGB"
    if mode == IN_VIEWER:
        dv = _viewer_process()
        if dv is None:
            raise ValueError("Cannot read the Viewer transform.\nOpen a Viewer or set 'input color' to sRGB.")
        if dv[0] != LUT:
            disp = nuke.nodes.OCIODisplay(colorspace=_working_space(), display=dv[0], view=dv[1])
            disp.setInput(0, src)
            write["raw"].setValue(True)
            return disp
        cs = _pick_colorspace(write, (dv[1],))
        if cs:
            write["colorspace"].setValue(cs)
        return src
    cs = _pick_colorspace(write, CS_SRGB)
    if cs:
        write["colorspace"].setValue(cs)
    return src


def _plate_frame(src, frame, out, tracked=False, node=None):
    """The plate image at this frame, as a file. A Read straight in: its own file (its sequence is
    on disk). Anything else (a Retime, a LensDistortion undistort, a Dot, a grade...): that node's
    image, rendered to PNGs in this run's folder `out`, so the frame is the one the tracked camera
    was solved on. With a tracked camera the frames DBS Track Scale needs are written too: the frame
    number is read from the name and the scale from those frames, so a lone PNG is not enough."""
    if src.Class() == "Read":
        path = src["file"].evaluate(frame)
        if not path or not os.path.isfile(path):
            raise ValueError("The plate frame %d is not on disk:\n%s" % (frame, path))
        return path.replace("\\", "/")
    stem = _script_folder_and_stem()[1]
    seq = os.path.join(out, "%s_plate.%%04d.png" % stem).replace("\\", "/")
    frames = [frame]
    if tracked:
        lo = max(int(nuke.root().firstFrame()), int(src.firstFrame()))
        hi = min(int(nuke.root().lastFrame()), int(src.lastFrame()))
        frames += [frame + o for o in SCALE_OFFSETS if lo <= frame + o <= hi]
    task = nuke.ProgressTask(NAME)
    with nuke.root():
        w = nuke.nodes.Write(file=seq, file_type="png", channels="rgb")
        feed = src
        try:
            feed = _colour_for_png(node, src, w) if node is not None else src
            w.setInput(0, feed)
            for i, f in enumerate(frames):
                if task.isCancelled():
                    raise ValueError("Cancelled.")
                task.setMessage("Writing plate frame %d" % f)
                task.setProgress(int(100 * i / len(frames)))
                nuke.execute(w, f, f)
        finally:
            nuke.delete(w)
            if feed is not src:
                nuke.delete(feed)
            del task
    path = seq % frame
    if not os.path.isfile(path):
        raise ValueError("Nuke did not write %s" % path)
    return path


def run(node):
    if node["_workflow_id"].value():
        nuke.message("It is already running.")
        return
    src, cam = node.input(0), node.input(1)
    if src is None:
        nuke.message("Connect the plate (a Read, or any node: an undistort, a grade...) to the 'plate' input.")
        return
    # Nodes made before these knobs existed: the current frame, the default folder.
    frame = int(node["ref_frame"].value()) if "ref_frame" in node.knobs() else int(nuke.frame())
    base = (node["out_dir"].evaluate() or "").strip() if "out_dir" in node.knobs() else ""
    extra = node["extra_labels"].value().strip() if "extra_labels" in node.knobs() else ""
    try:            # a typo in the extra labels: say so now, not minutes later from the engine
        _labels_module().effective_labels(node["label_preset"].value(), extra)
    except Exception as e:
        nuke.message("Labels: %s" % e)
        return
    out = _next_version_dir(base or _default_out_dir(node))
    try:
        os.makedirs(out)
        plate = _plate_frame(src, frame, out, tracked=cam is not None, node=node)
    except Exception as e:
        nuke.message("Could not get the plate frame %d:\n%s" % (frame, e))
        return
    inputs = {"plate_path": plate, "label_preset": node["label_preset"].value(),
              "geometry": node["geometry"].value(), "file_prefix": node["file_prefix"].value().strip(),
              "extra_labels": extra}
    if cam is not None:
        if "world_matrix" not in cam.knobs() or "focal" not in cam.knobs():
            nuke.message("'%s' is not a camera: connect the tracked camera to the 'camera' input." % cam.name())
            return
        inputs["camera_file"] = dbs_export_camera.export_camera(
            cam, os.path.join(out, cam.name() + ".dbs_camera.json").replace("\\", "/"), quiet=True)
        template = "dbs_tracked_projection.py"
    else:
        template = "dbs_still_projection.py"
        # No tracked camera: the lens and height the user knows (0 = MoGe estimates them).
        knobs = node.knobs()
        focal = float(node["focal"].value()) if "focal" in knobs else 0.0
        hap = float(node["haperture"].value()) if "haperture" in knobs else 36.0
        inputs["fov_x"] = math.degrees(2 * math.atan(hap / (2 * focal))) if focal > 0 and hap > 0 else 0.0
        inputs["camera_height"] = float(node["camera_height"].value()) if "camera_height" in knobs else 0.0
    for k in ("nk_file", "usd_file", "scale"):
        node[k].setValue("")
    node["_workflow_id"].setValue("starting")
    node["status"].setValue(_running_html("Starting on Griptape...", out, 0))
    threading.Thread(target=_run_thread, args=(node, os.path.join(WORKFLOWS, template), inputs, out),
                     daemon=True).start()


# ---- status, as DBS_SplatTrain shows it ------------------------------------------------------

RUN_COLOUR = "#f0b030"      # running: amber, big
DONE_COLOUR = "#8fd08f"     # finished: green
FAIL_COLOUR = "orange"      # failed

# The engine answers nothing else while a flow runs, so the progress is read from the files each
# step writes in <run>/outputs when it ends: (what the step's file ends with, % once it is there,
# what runs next). The labels (SAM3, with the models loading) take most of the time.
STAGES = (("_labels_", 70, "Depth and geometry (MoGe)"), ("_geo_", 82, "Fitting the shapes"),
          ("_proxy_depth_", 90, "Solving the track scale"), ("_track_scale_", 95, "Writing the .nk and .usd"),
          (".nk", 98, "Finishing"))
FIRST_STAGE = "Finding the labels (SAM3)"
FIRST_STAGE_S = 60          # its usual length: the bar creeps up to 65% meanwhile


def _bar(pct, width=24):
    k = int(round(max(0, min(100, pct)) * width / 100.0))
    return u"█" * k + u"░" * (width - k)


def _esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def _running_html(title, detail="", pct=None):
    """A step running, easy to see: big amber title, a progress bar when the % is known, the
    detail (step, time) under it."""
    html = '<font size=4 color="%s"><b>%s</b></font>' % (RUN_COLOUR, _esc(title))
    if pct is not None:
        html += '<br><font color="%s">%s</font>  <b>%d%%</b>' % (RUN_COLOUR, _bar(pct), pct)
    if detail:
        html += "<br>" + _esc(detail)
    return html


def _done_html(text):
    return '<font size=4 color="%s"><b>%s</b></font>' % (DONE_COLOUR, _esc(text))


def _fail_html(text):
    return '<font size=4 color="%s"><b>FAILED</b></font><br><font color="%s">%s</font>' % (
        FAIL_COLOUR, FAIL_COLOUR, _esc(text))


def _progress(out, elapsed, tracked):
    """(pct, what runs now) from the files the run has written so far in out/outputs."""
    names = []
    for _, _, files in os.walk(os.path.join(out, "outputs")):
        names += files
    stages = [s for s in STAGES if tracked or s[0] != "_proxy_depth_"]
    pct, now = min(65, int(65 * elapsed / float(FIRST_STAGE_S))), FIRST_STAGE
    for mark, p, nxt in stages:
        if any(mark in n for n in names):
            pct, now = p, nxt
    if not tracked and now == "Solving the track scale":
        now = "Writing the .nk and .usd"
    return pct, now


def _clock(sec):
    return "%d:%02d" % (sec // 60, sec % 60)


def _run_thread(node, workflow_file, inputs, out):
    wf = None
    t0 = time.time()
    tracked = "camera_file" in inputs
    try:
        # A fresh copy of the template, so the one in the library is never touched. It goes in the
        # run's folder: the engine writes a workflow's results to <workflow folder>/outputs.
        tmp = os.path.join(out, "dbs_nuke_run.py")
        with open(workflow_file, encoding="utf-8") as f:
            src = f.read()
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(src.replace("is_template = true", "is_template = false"))
        try:
            r = request({"request_type": "RunWorkflowFromScratchRequest", "file_path": tmp.replace("\\", "/")})
        finally:
            os.remove(tmp)
        wf = r.get("workflow_id")
        if not wf:
            raise EngineError("The engine did not open the workflow.")
        _ui(node, _workflow_id=wf)
        for k, v in inputs.items():
            request({"request_type": "SetParameterValueRequest", "node_name": "Inputs", "parameter_name": k,
                     "value": v}, wf)
        flow = request({"request_type": "GetTopLevelFlowRequest"}, wf).get("flow_name") or "ControlFlow_1"
        # The engine answers StartFlowRequest only when the flow ends (and nothing else meanwhile):
        # it waits in its own thread while this one shows the progress, from the files written.
        started = {}

        def _start():
            try:
                request({"request_type": "StartFlowRequest", "flow_name": flow}, wf, timeout=TIMEOUT_S)
            except Exception as e:
                started["error"] = e
            started["ended"] = True
        threading.Thread(target=_start, daemon=True).start()
        t_flow = time.time()
        while not started.get("ended"):
            time.sleep(1 if time.time() - t_flow < 5 else POLL_S)
            if started.get("ended"):
                break
            el = int(time.time() - t0)
            if el > TIMEOUT_S + 60:
                raise EngineError("No result after %d minutes." % (TIMEOUT_S // 60))
            pct, step = _progress(out, time.time() - t_flow, tracked)
            _ui(node, status=_running_html("Running on Griptape...", "%s  -  %s" % (step, _clock(el)), pct))
        nk = _get("Outputs", "nk_file", wf)
        if not nk:
            details = _get("Outputs", "result_details", wf)
            raise EngineError(str(details or started.get("error") or "The flow ended without a result."))
        usd = _get("Outputs", "usd_file", wf) or ""
        scale = ""
        if "camera_file" in inputs:
            s, px = _get("Outputs", "scale", wf), _get("Outputs", "scale_error_px", wf)
            if s:
                scale = "%.4f  (%.2f px)" % (float(s), float(px or 0))
        el = int(time.time() - t0)
        _ui(node, nk_file=nk, usd_file=usd, scale=scale,
            status=_done_html("Done in %s. Press Import setup." % _clock(el)))
    except Exception as e:
        _ui(node, status=_fail_html(str(e)[:600]))
    finally:
        if wf:
            try:
                request({"request_type": "CloseWorkflowRequest", "workflow_id": wf})
            except Exception:
                pass
        _ui(node, _workflow_id="")


def import_setup(node):
    nk = node["nk_file"].value()
    if not nk or not os.path.isfile(nk):
        nuke.message("No result yet: press Run first.")
        return
    with open(nk, encoding="utf-8") as f:
        text = f.read()
    # The .nk's Root block would reset this script's frame range: drop it.
    text = re.sub(r"(?ms)^Root \{\n.*?^\}\n", "", text, count=1)
    # The .nk's plate Read is never brought in: a plate rendered by Run (an undistort, a Retime...)
    # holds only the frames the scale needed, so it errors on every other frame and Nuke draws no
    # 3D at all. The setup hangs from this node's own plate input instead, which has every frame:
    # DBS_Projection right below this node, its plate from a Dot under the plate's node.
    full = node.fullName()
    src = nuke.tcl("full_name [input root.%s 0]" % full) if node.input(0) is not None else ""
    nx, ny = int(node["xpos"].value()), int(node["ypos"].value())
    gx, gy = nx, ny + 200
    m = re.search(r"(?ms)^Read \{\n.*?^\}\n", text)
    dx = gx
    if m and src:
        k = lambda name: float(nuke.tcl("value root.%s.%s" % (src, name)))
        is_dot = nuke.tcl("class [node root.%s]" % src) == "Dot"
        dx = int(k("xpos")) if is_dot else int(k("xpos") + 34)   # under a node's centre (80 px wide)
        dot = (" Dot {\n  name %s_plate\n  xpos %d\n  ypos %d\n }\n"
               % (node.name(), dx, gy + node.screenHeight() // 2 - 6))
        text = text[:m.start()] + "push [node root.%s]\n" % src + dot + text[m.end():]
    # The Group's own position (its header's first xpos/ypos) -> below this node.
    g = text.find("Group {")
    if g >= 0:
        text = text[:g] + re.sub(r"(?m)^ xpos -?\d+\n ypos -?\d+\n",
                                 " xpos %d\n ypos %d\n" % (gx, gy), text[g:], count=1)
        # Named after this node (DBS_SceneProjection_Griptape1 -> DBS_SceneProjection_Griptape1_setup), so it
        # reads which node it came from; its tab too. Nothing in the Group refers to its own name.
        setup = node.name() + "_setup"
        g = text.find("Group {")
        text = text[:g] + re.sub(r"(?m)^ name DBS_Projection$", " name " + setup, text[g:], count=1)
        text = text.replace("addUserKnob {20 dbs l DBS_Projection}", "addUserKnob {20 dbs l %s}" % setup, 1)
    # Results from before the label fix show '/n' where the label breaks lines.
    text = re.sub(r'(?m)^( label "frame \d+)/n(\d+ objects)(/ntracked camera)?"',
                  lambda mm: '%s\\n%s%s"' % (mm.group(1), mm.group(2), "\\ntracked camera" if mm.group(3) else ""),
                  text, count=1)
    fd, path = tempfile.mkstemp(prefix="dbs_import_", suffix=".nk")
    os.close(fd)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        # A Group's button callback runs inside the Group: paste into the graph that holds the
        # node (as DBS_SceneProjection does), or the setup lands hidden inside it.
        ctx = nuke.toNode(full.rsplit(".", 1)[0]) if "." in full else nuke.root()
        with ctx:
            nuke.selectAll()
            nuke.invertSelection()
            nuke.nodePaste(path)
            # nodePaste shifts what it pastes: put the pasted Group and Dot where they belong.
            for n in nuke.selectedNodes():
                if n.Class() == "Group":
                    n.setXYpos(gx, gy)
                elif n.Class() == "Dot" and src:
                    n.setXYpos(dx, gy + node.screenHeight() // 2 - 6)
    finally:
        os.remove(path)


def create():
    """Select the plate's Read and the tracked camera, then DBS > DBS_SceneProjection_Griptape."""
    sel = nuke.selectedNodes()
    cams = [n for n in sel if "world_matrix" in n.knobs() and "focal" in n.knobs()]
    reads = [n for n in sel if n.Class() == "Read"]
    for n in sel:
        n.setSelected(False)
    names = {n.name() for n in nuke.allNodes()}
    i = 1
    while "%s%d" % (NAME, i) in names:
        i += 1
    fd, tmp = tempfile.mkstemp(suffix=".nk")
    os.close(fd)
    try:
        with open(tmp, "w") as f:
            f.write(TEMPLATE % {"name": "%s%d" % (NAME, i), "ref": int(nuke.frame()), "ver": _library_version()})
        nuke.nodePaste(tmp)
    finally:
        os.remove(tmp)
    node = nuke.toNode("%s%d" % (NAME, i))
    if node is None:
        return
    if reads:
        node.setInput(0, reads[0])
        node.setXYpos(reads[0].xpos(), reads[0].ypos() + 120)
    if cams:
        node.setInput(1, cams[0])
    node.showControlPanel()


def install_menu():
    tb = nuke.menu("Nodes").addMenu("DBS", icon="DBS.png")
    # Icon next to this file (plugin path), + @2x; drawn by tools/make_icon.py.
    tb.addCommand(NAME, "import dbs_griptape; dbs_griptape.create()", icon="DBS_SceneProjection_Griptape.png")
