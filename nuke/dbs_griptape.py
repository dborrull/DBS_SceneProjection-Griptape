# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""DBS_GriptapeProjection: run the DBS projection workflow from Nuke, on your Griptape Nodes engine.

DBS button of the Nodes toolbar > DBS_GriptapeProjection, with the plate's Read and the tracked
camera selected (both come connected). Press Run: the camera is exported next to the script
(<camera>.dbs_camera.json), the plate frame is the Read's file at the current frame, and the
workflow template (tracked with a camera, still without) runs on the Griptape Nodes engine
already running on this machine (`gtn engine`), with its models and GPU. When it finishes, the
.nk and .usd paths appear on the node; 'Import setup' pastes the projection setup in the script.

Runs in a background thread: Nuke stays usable. Talks to the engine with `gtn request`.

Install: in ~/.nuke/menu.py
    nuke.pluginAddPath("<this repo>/nuke")
    import dbs_griptape
    dbs_griptape.install_menu()
"""

import json
import os
import subprocess
import tempfile
import threading
import time

import nuke

import dbs_export_camera

NAME = "DBS_GriptapeProjection"
HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS = os.path.join(os.path.dirname(HERE), "griptape_nodes_dbs_library", "workflows")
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
 addUserKnob {26 _help l "" +STARTLINE T "Input 'plate': the plate (a Read, or the undistorted plate). Input 'camera': the tracked camera (none: still projection).\nGo to the frame to project and press Run. Needs the Griptape Nodes engine running (gtn engine)."}
 addUserKnob {22 test_connection l "Test connection" t "Is the Griptape Nodes engine running, and has it the DBS Library?" T "import dbs_griptape\ndbs_griptape.test_connection()" +STARTLINE}
 addUserKnob {4 label_preset l "label preset" M {urban interior exterior all}}
 addUserKnob {4 geometry l geometry M {shapes boxes cards relief}}
 addUserKnob {1 file_prefix l "file prefix" t "Empty: named after the plate (shot.1500.png -> shot_1500)."}
 addUserKnob {22 run l "  Run  " T "import dbs_griptape\ndbs_griptape.run(nuke.thisNode())" +STARTLINE}
 addUserKnob {26 status l "" +STARTLINE T "Ready."}
 addUserKnob {26 _out l "<b>Result</b>"}
 addUserKnob {2 nk_file l ".nk"}
 addUserKnob {2 usd_file l ".usd"}
 addUserKnob {1 scale l "track scale" t "Track units per MoGe unit, and the median reprojection error (px)."}
 addUserKnob {22 import_setup l "Import setup" T "import dbs_griptape\ndbs_griptape.import_setup(nuke.thisNode())" +STARTLINE}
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


def _gtn():
    for p in (os.path.join(os.path.expanduser("~"), ".local", "bin", "gtn.exe"),
              os.path.join(os.path.expanduser("~"), ".local", "bin", "gtn")):
        if os.path.isfile(p):
            return p
    return "gtn"


def request(payload, workflow_id=None, timeout=300):
    """Send one request to the running engine; the result dict, or EngineError."""
    cmd = [_gtn(), "request", "-e", _engine_id()] + (["-w", workflow_id] if workflow_id else []) + [json.dumps(payload)]
    env = dict(os.environ, COLUMNS="100000", PYTHONIOENCODING="utf-8")
    for v in ("PYTHONPATH", "PYTHONHOME"):          # Nuke's Python must not leak into gtn's
        env.pop(v, None)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.run(cmd, capture_output=True, env=env, creationflags=flags, timeout=timeout)
    except FileNotFoundError:
        raise EngineError("'gtn' was not found: install Griptape Nodes.")
    except subprocess.TimeoutExpired:
        raise EngineError("The Griptape Nodes engine did not answer.")
    out = p.stdout.decode("utf-8", "replace")
    if "{" not in out:
        raise EngineError("The Griptape Nodes engine is not running: start it with 'gtn engine'.\n%s"
                          % (out + p.stderr.decode("utf-8", "replace"))[-400:])
    d = json.loads(out[out.index("{"):], strict=False)
    pl = d.get("payload", {})
    if pl.get("event_type") != "EventResultSuccess":
        res = pl.get("result") or {}
        msgs = [m.get("message") for m in (res.get("result_details") or {}).get("result_details", [])]
        raise EngineError("%s failed: %s" % (payload["request_type"], "; ".join(m for m in msgs if m) or out[-400:]))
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


def _camera_path(cam):
    script = nuke.root().name()
    folder = os.path.dirname(script) if script and script != "Root" else os.path.expanduser("~")
    return os.path.join(folder, cam.name() + ".dbs_camera.json").replace("\\", "/")


def _script_folder_and_stem():
    script = nuke.root().name()
    if script and script != "Root":
        return os.path.dirname(script), os.path.splitext(os.path.basename(script))[0]
    return os.path.expanduser("~"), "untitled"


def _plate_frame(src, frame):
    """The plate image at this frame, as a file. A Read straight in: its own file. Anything else
    (a LensDistortion undistort, a Dot, a grade...): that node's image, rendered to a PNG next to
    the script, so the frame is the one the tracked camera was solved on."""
    if src.Class() == "Read":
        path = nuke.filename(src, nuke.REPLACE)
        if not path or not os.path.isfile(path):
            raise ValueError("The plate frame is not on disk:\n%s" % path)
        return path.replace("\\", "/")
    folder, stem = _script_folder_and_stem()
    path = os.path.join(folder, "%s_plate.%04d.png" % (stem, frame)).replace("\\", "/")
    with nuke.root():
        w = nuke.nodes.Write(file=path, file_type="png", channels="rgb")
        w.setInput(0, src)
        try:
            nuke.execute(w, frame, frame)
        finally:
            nuke.delete(w)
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
    try:
        plate = _plate_frame(src, int(nuke.frame()))
    except Exception as e:
        nuke.message("Could not get the plate frame:\n%s" % e)
        return
    inputs = {"plate_path": plate, "label_preset": node["label_preset"].value(),
              "geometry": node["geometry"].value(), "file_prefix": node["file_prefix"].value().strip()}
    if cam is not None:
        if "world_matrix" not in cam.knobs() or "focal" not in cam.knobs():
            nuke.message("'%s' is not a camera: connect the tracked camera to the 'camera' input." % cam.name())
            return
        inputs["camera_file"] = dbs_export_camera.export_camera(cam, _camera_path(cam), quiet=True)
        template = "dbs_tracked_projection.py"
    else:
        template = "dbs_still_projection.py"
    for k in ("nk_file", "usd_file", "scale"):
        node[k].setValue("")
    node["_workflow_id"].setValue("starting")
    node["status"].setValue("Starting on the Griptape engine...")
    threading.Thread(target=_run_thread, args=(node, os.path.join(WORKFLOWS, template), inputs),
                     daemon=True).start()


def _run_thread(node, workflow_file, inputs):
    wf = None
    t0 = time.time()
    try:
        # A fresh copy of the template, so the one in the library is never touched.
        fd, tmp = tempfile.mkstemp(prefix="dbs_nuke_run_", suffix=".py")
        os.close(fd)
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
        request({"request_type": "StartFlowRequest", "flow_name": flow}, wf)
        while True:
            time.sleep(POLL_S)
            el = int(time.time() - t0)
            nk = _get("Outputs", "nk_file", wf)
            details = _get("Outputs", "result_details", wf)
            if nk or details:
                break
            if el > TIMEOUT_S:
                raise EngineError("No result after %d minutes." % (TIMEOUT_S // 60))
            _ui(node, status="Running on the Griptape engine... %d:%02d" % (el // 60, el % 60))
        if not nk:
            raise EngineError(str(details))
        usd = _get("Outputs", "usd_file", wf) or ""
        scale = ""
        if "camera_file" in inputs:
            s, px = _get("Outputs", "scale", wf), _get("Outputs", "scale_error_px", wf)
            if s:
                scale = "%.4f  (%.2f px)" % (float(s), float(px or 0))
        el = int(time.time() - t0)
        _ui(node, nk_file=nk, usd_file=usd, scale=scale,
            status="Done in %d:%02d. Press Import setup." % (el // 60, el % 60))
    except Exception as e:
        _ui(node, status="FAILED: %s" % str(e)[:600])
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
    for n in nuke.selectedNodes():
        n.setSelected(False)
    nuke.nodePaste(nk)


def create():
    """Select the plate's Read and the tracked camera, then DBS > DBS_GriptapeProjection."""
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
            f.write(TEMPLATE % {"name": "%s%d" % (NAME, i)})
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
    tb.addCommand(NAME, "import dbs_griptape; dbs_griptape.create()", icon="DBS_GriptapeProjection.png")
