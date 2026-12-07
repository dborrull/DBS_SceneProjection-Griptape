# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Export a tracked camera from Nuke for DBS Shot Camera (Griptape Nodes).

Easiest: the DBS_CameraExport node (DBS button of the Nodes toolbar, see dbs_griptape.py).
By hand: select the camera (CameraTracker's camera, a Camera3 / Camera4, one read from an FBX
or Alembic...), open the Script Editor, paste this file's contents and run it. It asks where
to save <name>.dbs_camera.json and writes, for every frame of the script's frame range, the
camera's evaluated world matrix, focal, film back and window translate. It reads one node only,
so it also works in Nuke Non-commercial.
"""

import json

import nuke


def export_camera(cam=None, path=None, first=None, last=None, quiet=False):
    cam = cam or nuke.selectedNode()
    knobs = cam.knobs()
    if "world_matrix" not in knobs or "focal" not in knobs:
        raise ValueError("Select a camera node (it has no world_matrix / focal knob).")
    root = nuke.root()
    first = int(first if first is not None else root["first_frame"].value())
    last = int(last if last is not None else root["last_frame"].value())
    fmt = root.format()
    path = path or nuke.getFilename("Save the camera for DBS Shot Camera", "*.json",
                                    cam.name() + ".dbs_camera.json", type="save")
    if not path:
        return None
    if not path.endswith(".json"):
        path += ".json"

    def at(name, f, n=1):
        k = cam[name]
        return [float(k.valueAt(f, i)) for i in range(n)] if n > 1 else float(k.valueAt(f))

    frames = {}
    for f in range(first, last + 1):
        frames[str(f)] = {
            "matrix": [float(cam["world_matrix"].valueAt(f, i)) for i in range(16)],
            "focal": at("focal", f), "haperture": at("haperture", f), "vaperture": at("vaperture", f),
            "win_translate": at("win_translate", f, 2) if "win_translate" in knobs else [0.0, 0.0]}
    data = {"format": "dbs_camera", "version": 1, "camera": cam.fullName(),
            "width": fmt.width(), "height": fmt.height(), "first": first, "last": last,
            "matrix_layout": "row-major 4x4 world matrix, translation in the last column, Y up, "
                             "camera looks down -Z",
            "frames": frames}
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
    if not quiet:
        nuke.message("DBS camera: %d frames (%d-%d) of %s\n-> %s" % (len(frames), first, last, cam.name(), path))
    return path


if __name__ == "__main__":   # pasted in the Script Editor
    export_camera()
