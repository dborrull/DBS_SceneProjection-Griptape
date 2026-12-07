# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""A tracked shot camera: reading it and solving the scale between MoGe and the track.

Cameras are kept in Nuke's convention: Y up, the camera looks down -Z, R = camera-to-world
rotation (its columns are the camera's axes in the world), t = its position. Sources:
- <name>.dbs_camera.json from nuke/dbs_export_camera.py (Nuke's evaluated world_matrix per frame);
- a USD file with an animated UsdGeom.Camera (3DEqualizer, SynthEyes, Nuke's GeoExport...).

The scale (track units per MoGe unit) comes from the plate itself: SIFT matches between the
reference frame and a few other frames, each match lifted to 3D with MoGe's point at the
reference pixel, placed in the track's world by the reference camera and a scale s, and
reprojected through the camera at the other frame; s = the smallest median reprojection error.
(Adapted from DBS_SceneProjection's SolveTrackScale.)
"""

import json
import math

import numpy as np

Z_UP_TO_Y_UP = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])


# ---- reading ----------------------------------------------------------------------------------

def _frame_from_matrix(m, focal, hap, vap, win):
    m = np.asarray(m, float).reshape(4, 4)
    R = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)        # drop any scale on the axes
    return {"R": R, "t": m[:3, 3].copy(), "focal": float(focal), "haperture": float(hap),
            "vaperture": float(vap), "win_translate": [float(win[0]), float(win[1])]}


def load_camera(path):
    """-> {"frames": {frame: {R, t, focal, haperture, vaperture, win_translate}}, "width",
    "height", "source", "name"}."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("format") != "dbs_camera":
            raise ValueError("%s is not a DBS camera file (export it with nuke/dbs_export_camera.py)." % path)
        frames = {int(k): _frame_from_matrix(v["matrix"], v["focal"], v["haperture"], v["vaperture"],
                                             v.get("win_translate", [0, 0]))
                  for k, v in d["frames"].items()}
        return {"frames": frames, "width": d.get("width"), "height": d.get("height"),
                "source": "nuke", "name": d.get("camera", "")}
    return _load_usd(path)


def _load_usd(path):
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(path)
    cams = [p for p in stage.Traverse() if p.IsA(UsdGeom.Camera)]
    if not cams:
        raise ValueError("No camera in %s." % path)
    prim = cams[0]
    cam = UsdGeom.Camera(prim)
    xf = UsdGeom.Xformable(prim)
    to_y = Z_UP_TO_Y_UP if UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z else np.eye(3)
    times = sorted(set(xf.GetTimeSamples()) | set(cam.GetFocalLengthAttr().GetTimeSamples()))
    if not times:
        times = [stage.GetStartTimeCode() if stage.HasAuthoredTimeCodeRange() else 1.0]
    frames = {}
    for t in times:
        tc = Usd.TimeCode(t)
        m = np.array(xf.ComputeLocalToWorldTransform(tc)).T       # USD: row vectors -> columns
        m[:3, :3], m[:3, 3] = to_y @ m[:3, :3], to_y @ m[:3, 3]
        hap = cam.GetHorizontalApertureAttr().Get(tc)
        vap = cam.GetVerticalApertureAttr().Get(tc)
        ox = cam.GetHorizontalApertureOffsetAttr().Get(tc) or 0.0
        oy = cam.GetVerticalApertureOffsetAttr().Get(tc) or 0.0
        frames[int(round(t))] = _frame_from_matrix(m, cam.GetFocalLengthAttr().Get(tc), hap, vap,
                                                   [2.0 * ox / hap, 2.0 * oy / hap])
    return {"frames": frames, "width": None, "height": None, "source": "usd", "name": str(prim.GetPath())}


def fov_x_deg(frame):
    return math.degrees(2.0 * math.atan(frame["haperture"] / (2.0 * frame["focal"])))


def euler_xyz(R):
    """Nuke rot_order XYZ angles (degrees) of R = Rz.Ry.Rx."""
    rx = math.atan2(R[2, 1], R[2, 2])
    ry = math.asin(max(-1.0, min(1.0, -R[2, 0])))
    rz = math.atan2(R[1, 0], R[0, 0])
    return [math.degrees(a) for a in (rx, ry, rz)]


def knobs(frame):
    """Camera4 / Camera3 knob values for one frame."""
    return {"translate": frame["t"].tolist(), "rotate": euler_xyz(frame["R"]), "focal": frame["focal"],
            "haperture": frame["haperture"], "vaperture": frame["vaperture"],
            "win_translate": frame["win_translate"]}


# ---- scale -------------------------------------------------------------------------------------

TRI_MIN_ANGLE_DEG = 1.0   # triangulated points: rays at least this far apart (else depth is noise)
TRI_MAX_PX = 2.0          # ...reprojecting within this many px in both frames
TRI_MOGE_RATIO = 1.5      # ...and within this factor of MoGe's depth at the solved scale
FRAME_OFFSETS = (-24, -12, 12, 24, -6, 6, -48, 48)   # other frames tried, nearest first after these


def _fpx(frame, W):
    return frame["focal"] / frame["haperture"] * W


def _project(w, frame, W, H):
    c = (w - frame["t"]) @ frame["R"]
    cx = W / 2 * (1 - frame["win_translate"][0])
    cy = H / 2 + frame["win_translate"][1] * W / 2
    f = _fpx(frame, W)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.stack([cx + f * c[:, 0] / -c[:, 2], cy - f * c[:, 1] / -c[:, 2]], 1), -c[:, 2]


def _rays(uv, frame, W, H):
    cx = W / 2 * (1 - frame["win_translate"][0])
    cy = H / 2 + frame["win_translate"][1] * W / 2
    f = _fpx(frame, W)
    d = np.stack([(uv[:, 0] - cx) / f, -(uv[:, 1] - cy) / f, -np.ones(len(uv))], 1) @ frame["R"].T
    return frame["t"], d / np.linalg.norm(d, axis=1, keepdims=True)


def _triangulate(a, b, fa, fb, W, H):
    o1, d1 = _rays(a, fa, W, H)
    o2, d2 = _rays(b, fb, W, H)
    w0 = o1 - o2
    bb = (d1 * d2).sum(1)
    dd, ee = d1 @ w0, d2 @ w0
    den = 1 - bb ** 2
    with np.errstate(divide="ignore", invalid="ignore"):
        s = (bb * ee - dd) / den
        t = (ee - bb * dd) / den
    w = (o1 + s[:, None] * d1 + o2 + t[:, None] * d2) / 2
    p1, z1 = _project(w, fa, W, H)
    p2, z2 = _project(w, fb, W, H)
    e = np.maximum(np.hypot(*(p1 - a).T), np.hypot(*(p2 - b).T))
    angle = np.degrees(np.arccos(np.clip(bb, -1, 1)))
    keep = (den > 1e-12) & (z1 > 0) & (z2 > 0) & (e <= TRI_MAX_PX) & (angle >= TRI_MIN_ANGLE_DEG)
    return w, keep


def pick_frames(camera, ref, available, n=8):
    """Other frames to match against the reference: FRAME_OFFSETS that the camera and the plate
    both have, at most n."""
    have = set(camera["frames"]) & set(available)
    out = [ref + o for o in FRAME_OFFSETS if ref + o in have]
    return out[:n]


def solve_scale(points, ref_rgb, others, camera, ref, log=print):
    """points: MoGe's (H, W, 3) points of the reference frame (OpenCV camera axes); ref_rgb: the
    reference image (Hi, Wi, 3) uint8; others: [(frame, rgb uint8 of the same size)].
    -> {"scale", "median_px", "matches", "per_frame", "points" (triangulated, track world)}."""
    import cv2

    Hi, Wi = ref_rgb.shape[:2]
    H, W = points.shape[:2]
    fref = camera["frames"][ref]
    sift = cv2.SIFT_create(4000, contrastThreshold=0.01)
    clahe = cv2.createCLAHE(3.0, (8, 8))
    gray = lambda rgb: clahe.apply(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))
    kr, dr = sift.detectAndCompute(gray(ref_rgb), None)
    lifted, pairs, seen = [], [], []
    for f, img in others:
        kf, df = sift.detectAndCompute(gray(img), None)
        if dr is None or df is None:
            continue
        good = [m for m, n in cv2.BFMatcher().knnMatch(dr, df, k=2) if m.distance < 0.75 * n.distance]
        if len(good) < 8:
            log("  frame %d: %d matches, skipped" % (f, len(good)))
            continue
        a = np.float32([kr[m.queryIdx].pt for m in good])
        b = np.float32([kf[m.trainIdx].pt for m in good])
        _, inl = cv2.findFundamentalMat(a, b, cv2.FM_RANSAC, 1.5, 0.999)
        if inl is not None:
            a, b = a[inl.ravel() > 0], b[inl.ravel() > 0]
        ix = np.clip((a[:, 0] * W / Wi).astype(int), 0, W - 1)
        iy = np.clip((a[:, 1] * H / Hi).astype(int), 0, H - 1)
        p = points[iy, ix]
        ok = np.isfinite(p).all(1) & (p[:, 2] > 0)
        lifted.append((p[ok] * [1, -1, -1], b[ok], camera["frames"][f]))
        pairs.append((a[ok], b[ok], camera["frames"][f], p[ok][:, 2]))
        seen.append(f)
        log("  frame %d: %d matches" % (f, int(ok.sum())))

    def errors(s, items):
        out = []
        for xc, uv, fr in items:
            w = (s * xc) @ fref["R"].T + fref["t"]
            p, z = _project(w, fr, Wi, Hi)
            e = np.hypot(*(p - uv).T)
            out.append(np.where(z > 1e-6, e, 1e6))
        return np.concatenate(out) if out else np.zeros(0)

    def curves(grid, items):
        """(frames, grid) median reprojection error of each frame at each scale."""
        return np.array([[np.median(errors(s, [it])) for s in grid] for it in items])

    def combined(c):
        # Each frame's curve divided by its own minimum, then summed: a frame with a sharp
        # minimum (sideways parallax) decides, a flat one (camera moving along its view, the
        # scale barely changes the reprojection) hardly counts.
        return (c / np.maximum(c.min(1, keepdims=True), 1e-3)).sum(0)

    result = {"scale": None, "median_px": None, "matches": int(sum(len(x[0]) for x in lifted)),
              "per_frame": {}, "frames": seen, "ref": ref}
    items = [(f, it) for f, it in zip(seen, lifted) if len(it[0]) >= 8]
    if result["matches"] < 8 or not items:
        return result
    grid = np.logspace(-3, 3, 601)
    c = curves(grid, [it for _, it in items])
    k = int(np.argmin(combined(c)))
    fine = np.logspace(np.log10(grid[max(k - 2, 0)]), np.log10(grid[min(k + 2, len(grid) - 1)]), 201)
    cf = curves(fine, [it for _, it in items])
    kf = int(np.argmin(combined(cf)))
    result["scale"] = float(fine[kf])
    result["median_px"] = float(np.median(errors(result["scale"], [it for _, it in items])))
    for (f, it), row in zip(items, c):
        j = int(np.argmin(row))
        # sharpness: error 1.5x away from the frame's best scale / error at it (1 = flat)
        lo, hi = np.interp(np.log10(grid[j]) + np.array([-1, 1]) * np.log10(1.5), np.log10(grid), row)
        result["per_frame"][str(f)] = {"scale": float(grid[j]), "median_px": float(row[j]),
                                       "matches": len(it[0]), "sharpness": float(min(lo, hi) / max(row[j], 1e-3))}
    pts3 = []
    for a, b, fr, zm in pairs:
        w, keep = _triangulate(a, b, fref, fr, Wi, Hi)
        _, zr = _project(w, fref, Wi, Hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = zr / (result["scale"] * zm)
        keep &= np.isfinite(ratio) & (np.abs(np.log(np.where(ratio > 0, ratio, 1e-9))) <= np.log(TRI_MOGE_RATIO))
        pts3 += w[keep].tolist()
    result["points"] = pts3
    return result


# ---- alignment -----------------------------------------------------------------------------------

def alignment(fit_R, fit_t, shot, scale):
    """Similarity taking the fitted scene (Nuke axes, fit units) into the track's world:
    x' = A x + b, A = scale * Ra, Ra = R_shot R_fit^T, so the fitted camera lands on the shot
    camera at the reference frame. -> (A 3x3, b 3)."""
    Ra = shot["R"] @ np.asarray(fit_R).T
    A = scale * Ra
    return A, shot["t"] - A @ np.asarray(fit_t)
