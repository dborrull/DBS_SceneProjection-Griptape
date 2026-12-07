# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""fit.json (+ its meshes) -> a USD scene and a Nuke projection script. No Blender, no Nuke.

The geometry is written with Pixar's USD library (usd-core) in Nuke's axes (Y up, metres):
/structure (floor, walls, ceiling), /objects, /backdrop, one Mesh per primitive, plus the
projection camera at /cameras/plate_cam for other apps. The .nk reads the plate and builds the
projection with Nuke's USD 3D system (Nuke 15+): Camera4 -> Project3DShader -> GeoImport ->
GeoBindMaterial -> GeoTransform -> GeoScene -> ScanlineRender2, inside one Group.
"""

import glob
import json
import math
import os
import re

import numpy as np

# geofit's world is Z up; Nuke and USD here are Y up: (x, y, z) -> (x, z, -y). A rotation
# (det +1), so face winding and normals are kept.
Z_UP_TO_Y_UP = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])
GROUP_ORDER = ("structure", "objects", "backdrop", "other")
# Project3DShader's material in the USD stage follows the node's name (fixed inside the Group).
MATERIAL_PATH = "/materials/NukeMaterialOps/Project_NdkSurfaceShader"
TILE_COLOR = 0x3f7f6fff
VERSION = "0.1.0"


# ---- fit.json -------------------------------------------------------------------------------

def load_fit(fit_path):
    """fit.json with each primitive's mesh ("vertices" / "faces") back from its meshes file."""
    with open(fit_path, encoding="utf-8") as f:
        fit = json.load(f)
    meshes = fit.get("meshes")
    if meshes and os.path.isfile(meshes):
        d = np.load(meshes)
        for p in fit["primitives"]:
            if p["name"] + "__v" in d:
                p["vertices"], p["faces"] = d[p["name"] + "__v"], d[p["name"] + "__f"]
    return fit


def prim_mesh(p):
    """(points (N, 3) in geofit's Z-up world, face vertex counts, face vertex indices) or None.
    Faces wind counter-clockwise seen from outside / from the camera (USD's right-handed)."""
    if "vertices" in p:                               # round shapes, cutout cards, relief
        v, f = np.asarray(p["vertices"], float), np.asarray(p["faces"], int)
        return v, np.full(len(f), f.shape[1]), f.ravel()
    if p["type"] == "plane":
        c, u, v = (np.array(p[k], float) for k in ("center", "u_axis", "v_axis"))
        hu, hv = u * p["size_u"] / 2, v * p["size_v"] / 2
        pts = np.array([c - hu - hv, c + hu - hv, c + hu + hv, c - hu + hv])
        face = [0, 1, 2, 3] if np.cross(u, v) @ np.array(p["normal"]) > 0 else [0, 3, 2, 1]
        return pts, np.array([4]), np.array(face)
    if p["type"] == "box" or "size" in p:
        # A box (or, from an old fit.json without its meshes file, a round shape's bounds).
        sx, sy, sz = (s / 2 for s in p["size"])
        corners = np.array([(x, y, z) for z in (-sz, sz) for y in (-sy, sy) for x in (-sx, sx)])
        quads = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
        # Four vertices per face: with shared corners Nuke smooths the normals across the
        # edges and 'project on: front' drops part of a face seen edge-on.
        a = math.radians(p.get("rotation_z_deg", 0.0))
        rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])
        pts = corners[[i for q in quads for i in q]] @ rz.T + np.array(p["center"], float)
        return pts, np.full(6, 4), np.arange(24)
    return None


def nuke_camera(cam):
    """Camera knob values (Camera4 / Camera3) for geofit's camera. Nuke and geofit cameras
    share local axes (look down -Z, Y up); Nuke's rot_order XYZ is Rz.Ry.Rx."""
    R = Z_UP_TO_Y_UP @ np.array(cam["rotation_matrix"], float)
    t = Z_UP_TO_Y_UP @ np.array(cam["location"], float)
    rx = math.atan2(R[2, 1], R[2, 2])
    ry = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    rz = math.atan2(R[1, 0], R[0, 0])
    return {"translate": t.tolist(), "rotate": [math.degrees(x) for x in (rx, ry, rz)], "rot_order": "XYZ",
            "focal": cam["lens_mm"], "haperture": cam["sensor_width_mm"],
            "vaperture": cam["sensor_width_mm"] * cam["height"] / cam["width"],
            # Nuke's screen window spans 2 units across the width; geofit's shift is in widths.
            "win_translate": [2.0 * cam["shift_x"], 2.0 * cam["shift_y"]],
            "R": R, "t": t}


def shot_setup(fit, camera, ref, moge_scale):
    """A tracked shot: camera = shot_camera.load_camera(...), ref = the plate's frame,
    moge_scale = track units per MoGe unit (DBS Track Scale). -> {"A", "b"} (the similarity
    taking the fitted scene, Nuke axes, into the track's world), "camera", "ref", "scale"
    (track units per fit unit), "frame" (the shot camera at ref)}."""
    import shot_camera

    if ref not in camera["frames"]:
        raise ValueError("The camera has no frame %d, the plate's." % ref)
    nc = nuke_camera(fit["camera"])
    s = float(moge_scale) / float(fit.get("units_scale") or 1.0)
    A, b = shot_camera.alignment(nc["R"], nc["t"], camera["frames"][ref], s)
    return {"A": A, "b": b, "camera": camera, "ref": ref, "scale": s, "frame": camera["frames"][ref]}


def shot_curves(camera):
    """Per-frame Camera4 knob values of a shot camera, rotations unwrapped (no 360 flips).
    -> (frames, {knob: (n, k) array})."""
    import shot_camera

    frames = sorted(camera["frames"])
    ks = [shot_camera.knobs(camera["frames"][f]) for f in frames]
    out = {k: np.array([np.atleast_1d(np.asarray(d[k], float)) for d in ks])
           for k in ("translate", "rotate", "focal", "haperture", "vaperture", "win_translate")}
    out["rotate"] = np.degrees(np.unwrap(np.radians(out["rotate"]), axis=0))
    return frames, out


# ---- USD ------------------------------------------------------------------------------------

def write_usd(path, fit, shot=None):
    """The fitted geometry and camera as a USD stage at `path` (.usd = binary, .usda = text).
    With `shot` (shot_setup), the geometry goes into the track's world and the camera is the
    animated shot camera. Returns [(group, prim name)] of the meshes written."""
    from pxr import Gf, Sdf, Tf, Usd, UsdGeom, Vt

    stage = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    written, used = [], set()
    for p in fit["primitives"]:
        geo = prim_mesh(p)
        if geo is None:
            continue
        group = p.get("group") or ("structure" if p.get("kind") in ("floor", "wall", "ceiling") else "other")
        name = Tf.MakeValidIdentifier(p["name"])
        while (group, name) in used:
            name += "_"
        used.add((group, name))
        if not stage.GetPrimAtPath("/" + group):
            UsdGeom.Xform.Define(stage, "/" + group)
        pts, counts, idx = geo
        pts = pts @ Z_UP_TO_Y_UP.T
        if shot is not None:
            pts = pts @ shot["A"].T + shot["b"]
        pts = pts.astype(np.float32)
        mesh = UsdGeom.Mesh.Define(stage, "/%s/%s" % (group, name))
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(pts))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(counts.astype(np.int32)))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(idx.astype(np.int32)))
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*pts.min(0).tolist()), Gf.Vec3f(*pts.max(0).tolist())]))
        prim = mesh.GetPrim()
        prim.CreateAttribute("dbs:shape", Sdf.ValueTypeNames.String).Set(str(p.get("shape", p.get("kind", p["type"]))))
        if p.get("label"):
            prim.CreateAttribute("dbs:label", Sdf.ValueTypeNames.String).Set(str(p["label"]))
        written.append((group, name))

    UsdGeom.Xform.Define(stage, "/cameras")
    if shot is not None:
        _usd_shot_camera(stage, shot["camera"])
        stage.GetRootLayer().Save()
        return written
    cam, nc = fit["camera"], nuke_camera(fit["camera"])
    ucam = UsdGeom.Camera.Define(stage, "/cameras/plate_cam")
    m = np.eye(4)
    m[:3, :3], m[3, :3] = nc["R"].T, nc["t"]          # USD matrices act on row vectors
    ucam.AddTransformOp().Set(Gf.Matrix4d(m.tolist()))
    ucam.CreateFocalLengthAttr(float(cam["lens_mm"]))
    ucam.CreateHorizontalApertureAttr(float(nc["haperture"]))
    ucam.CreateVerticalApertureAttr(float(nc["vaperture"]))
    ucam.CreateHorizontalApertureOffsetAttr(float(cam["shift_x"] * cam["sensor_width_mm"]))
    ucam.CreateVerticalApertureOffsetAttr(float(cam["shift_y"] * cam["sensor_width_mm"]))
    ucam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 10000.0))
    stage.GetRootLayer().Save()
    return written


def _usd_shot_camera(stage, camera):
    from pxr import Gf, Usd, UsdGeom

    frames = sorted(camera["frames"])
    ucam = UsdGeom.Camera.Define(stage, "/cameras/shot_cam")
    op = ucam.AddTransformOp()
    attrs = {k: getattr(ucam, "Create%sAttr" % k)() for k in
             ("FocalLength", "HorizontalAperture", "VerticalAperture", "HorizontalApertureOffset",
              "VerticalApertureOffset")}
    for f in frames:
        fr, tc = camera["frames"][f], Usd.TimeCode(f)
        m = np.eye(4)
        m[:3, :3], m[3, :3] = fr["R"].T, fr["t"]
        op.Set(Gf.Matrix4d(m.tolist()), tc)
        hap = fr["haperture"]
        for k, v in (("FocalLength", fr["focal"]), ("HorizontalAperture", hap),
                     ("VerticalAperture", fr["vaperture"]),
                     ("HorizontalApertureOffset", fr["win_translate"][0] * hap / 2),
                     ("VerticalApertureOffset", fr["win_translate"][1] * hap / 2)):
            attrs[k].Set(float(v), tc)
    ucam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100000.0))
    stage.SetStartTimeCode(frames[0])
    stage.SetEndTimeCode(frames[-1])


# ---- plate ----------------------------------------------------------------------------------

def plate_sequence(path):
    """(Nuke file path with #### for the frame, first, last, frame of this image). A file whose
    name ends in a frame number with siblings on disk is read as the sequence; otherwise the
    single file, frame 1."""
    path = path.replace("\\", "/")
    m = re.match(r"^(.*?[._])(\d+)(\.[A-Za-z0-9]+)$", path)
    if m:
        head, num, ext = m.groups()
        frames = []
        for f in glob.glob(glob.escape(head) + "[0-9]" * len(num) + ext):
            fm = re.match(r"^.*?(\d+)%s$" % re.escape(ext), f.replace("\\", "/"))
            if fm:
                frames.append(int(fm.group(1)))
        if len(frames) > 1:
            return head + "#" * len(num) + ext, min(frames), max(frames), int(num)
    return path, 1, 1, 1


# ---- .nk ------------------------------------------------------------------------------------

def _q(s):
    """A .nk quoted string (paths with forward slashes, brackets escaped)."""
    return '"%s"' % str(s).replace("\\", "/").replace('"', "").replace("[", "\\[").replace("]", "\\]")


def _nk_string(s):
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("[", "\\[").replace("]", "\\]")
    return '"%s"' % s.replace("\n", "\\n")


# Group knobChanged: 'show only' / 'pattern' rewrite the Isolate node's mask (paths only, no
# Node objects). Wrapped in a function: knobChanged code shares a namespace with other scripts.
ISOLATE_CALLBACK = (
    "def _dbs_isolate(k):\n"
    "    if k.name() not in ('show_only', 'show_pattern'):\n"
    "        return\n"
    "    g = k.fullyQualifiedName().rsplit('.', 1).pop(0)\n"
    "    pat = ' '.join(t if t.startswith('/') else '//' + t for t in nuke.knob(g + '.show_pattern').split())\n"
    "    sel = nuke.knob(g + '.show_only')\n"
    "    mask = pat or ('' if sel == 'all' else '/' + sel)\n"
    "    nuke.knob(g + '.Isolate.mask_patterns', mask or '/*')\n"
    "    nuke.knob(g + '.Isolate.disable', 'false' if mask else 'true')\n"
    "_dbs_isolate(nuke.thisKnob())\n")


def _curve(frames, values):
    return "{curve %s}" % " ".join("x%d %.7g" % (f, v) for f, v in zip(frames, values))


def _shot_camera_node(camera):
    """The animated shot camera as a Camera4 block (inputs 0) for inside the Group."""
    frames, c = shot_curves(camera)
    val = lambda x: _curve(frames, x) if np.ptp(x) > 1e-9 else "%.7g" % x[0]
    anim = lambda k: "{%s}" % " ".join(val(c[k][:, i]) for i in range(c[k].shape[1]))
    one = lambda k: ("{%s}" % val(c[k][:, 0])) if np.ptp(c[k]) > 1e-9 else "%.7g" % c[k][0, 0]
    return """ Camera4 {
  inputs 0
  translate %s
  rotate %s
  rot_order XYZ
  focal %s
  haperture %s
  vaperture %s
  win_translate %s
  label "shot camera (render)"
  name ShotCamera
  xpos 380
  ypos -260
 }
""" % (anim("translate"), anim("rotate"), one("focal"), one("haperture"), one("vaperture"), anim("win_translate"))


def nk_script(usd_path, fit, plate_path, prims, info="", shot=None):
    """A whole Nuke script: Root (plate format and frame range), Read of the plate, the
    projection Group and a Viewer. prims: [(group, name)] in the USD. With `shot`
    (shot_setup), the projection camera is the shot camera at the plate's frame and the
    render goes through the animated shot camera. Returns the .nk text."""
    import shot_camera

    cam = fit["camera"]
    nc = nuke_camera(cam) if shot is None else shot_camera.knobs(shot["frame"])
    seq, first, last, ref = plate_sequence(plate_path)
    W, H = int(cam["width"]), int(cam["height"])
    fmt = '"%d %d 0 0 %d %d 1 DBS_plate"' % (W, H, W, H)
    vec = lambda v: "{%s}" % " ".join("%.6g" % x for x in v)
    groups = [g for g in GROUP_ORDER if any(pg == g for pg, _ in prims)] + \
        sorted(set(g for g, _ in prims) - set(GROUP_ORDER))
    show = ["all"] + ["%s/*" % g for g in groups] + ["%s/%s" % gn for gn in prims]
    # Scale about the projection camera: translate = t - s * t keeps the camera's view.
    xlate = " ".join('{"%.6g - %.6g*parent.scene_scale"}' % (x, x) for x in nc["translate"])
    v = dict(
        fmt=fmt, first=first, last=last, ref=ref, seq=_q(seq), usd=_q(usd_path),
        t=vec(nc["translate"]), r=vec(nc["rotate"]), focal=nc["focal"], hap=nc["haperture"],
        vap=nc["vaperture"], win=vec(nc["win_translate"]), xlate=xlate,
        mask=" ".join("/" + g for g in groups), info=_q(info), tile=TILE_COLOR, version=VERSION,
        show=" ".join(_q(x) for x in show), callback=_nk_string(ISOLATE_CALLBACK),
        show_t=_q("Show only this object or group (projection and render). all = everything."),
        pattern_t=_q("Free mask instead of the menu (when filled, it wins): names or paths, space "
                     "separated, * and ? wildcards; a name without a leading / is searched at any "
                     "depth. Examples: car_1   *trunk*   /objects/*   /structure/floor"),
        scale_t=_q("Live scale of the geometry about the projection camera: the projection does "
                   "not change. Use it to match the scale of a tracked scene."),
        label=_q("frame %d\\n%d objects%s" % (ref, len(prims), "\\ntracked camera" if shot else "")),
        render_cam=_shot_camera_node(shot["camera"]) if shot else "",
        cam_label=_q("projection camera" + (" (shot, frame %d)" % ref if shot else "")))
    return """#! Nuke script written by DBS Nuke Export (Griptape Nodes)
version 17.1 v1
Root {
 inputs 0
 frame %(ref)d
 first_frame %(first)d
 last_frame %(last)d
 format %(fmt)s
}
Read {
 inputs 0
 file %(seq)s
 format %(fmt)s
 first %(first)d
 last %(last)d
 origfirst %(first)d
 origlast %(last)d
 origset true
 name Plate
 xpos 0
 ypos -200
}
Group {
 inputs 1
 name DBS_Projection
 tile_color %(tile)d
 label %(label)s
 knobChanged %(callback)s
 addUserKnob {20 dbs l DBS_Projection}
 addUserKnob {7 scene_scale l "scene scale" t %(scale_t)s R 0.1 10}
 scene_scale 1
 addUserKnob {4 show_only l "show only" t %(show_t)s M {%(show)s}}
 addUserKnob {1 show_pattern l "pattern" t %(pattern_t)s}
 addUserKnob {26 info l "" +STARTLINE T %(info)s}
 addUserKnob {26 ver l "" +STARTLINE T "<small>DBS Library v%(version)s (Griptape Nodes)  -  by David Borrull</small>"}
 xpos 0
 ypos -80
}
 Input {
  inputs 0
  name plate
  xpos 0
  ypos -760
 }
 FrameHold {
  first_frame %(ref)d
  name Hold
  xpos 0
  ypos -700
 }
set N_hold [stack 0]
 Camera4 {
  inputs 0
  translate %(t)s
  rotate %(r)s
  rot_order XYZ
  focal %(focal).6g
  haperture %(hap).6g
  vaperture %(vap).6g
  win_translate %(win)s
  label %(cam_label)s
  name Camera
  xpos 200
  ypos -680
 }
set N_cam [stack 0]
push $N_cam
push $N_hold
 Project3DShader {
  inputs 2
  project_on front
  name Project
  xpos 0
  ypos -640
 }
set N_proj [stack 0]
 GeoImport {
  inputs 0
  file %(usd)s
  name Geo
  xpos -190
  ypos -575
 }
set N_geo [stack 0]
push $N_proj
push $N_geo
 GeoBindMaterial {
  inputs 2
  mask_patterns "%(mask)s"
  material_path %(material)s
  name Bind
  xpos 0
  ypos -570
 }
 GeoTransform {
  inputs 1
  mask_patterns "%(mask)s"
  translate {%(xlate)s}
  uniform_scale {{parent.scene_scale}}
  label "scene scale"
  name Xform
  xpos 0
  ypos -490
 }
 GeoVisibility {
  mask_patterns /*
  invert_mask true
  disable true
  label "show only"
  name Isolate
  xpos 0
  ypos -410
 }
set N_geo_out [stack 0]
push $N_cam
 Dot {
  name DotScene
  xpos 234
  ypos -290
 }
set N_dot_scene [stack 0]
%(render_cam)s Dot {
  name DotRender
  xpos 234
  ypos -226
 }
set N_dot_render [stack 0]
push $N_dot_scene
push $N_geo_out
 GeoScene {
  inputs 2
  name Scene
  xpos 0
  ypos -320
 }
set N_scene [stack 0]
push $N_dot_render
push $N_scene
 Constant {
  inputs 0
  channels rgba
  format %(fmt)s
  label "render format (the plate's)"
  name Format
  xpos -190
  ypos -254
 }
 ScanlineRender2 {
  inputs 3
  name Render
  xpos 0
  ypos -230
 }
 Output {
  name Output1
  xpos 0
  ypos -170
 }
end_group
Viewer {
 frame %(ref)d
 frame_range %(first)d-%(last)d
 name Viewer1
 xpos 0
 ypos 40
}
""" % dict(v, material=_q(MATERIAL_PATH))
