# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""The plate on disk: its file path from a Griptape image artifact, and reading frames of it."""

import os
import re

import numpy as np

PREFIX_TIP = ("Name prefix of the files written to the project's outputs. Empty: named after the "
              "plate (e.g. shot.1500.png -> shot_1500).")
CAMERA_EXTENSIONS = [".json", ".usd", ".usda", ".usdc"]
PLATE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".exr", ".tif", ".tiff", ".dpx"]
# A template's Start Flow ("Inputs") feeds these: an empty field there arrives here empty.
FROM_INPUTS = " In a DBS template, fill it in the Inputs node (the Start Flow at the left)."


def missing(what, here):
    """Error for an empty or wrong input, pointing at where to fill it in."""
    return ValueError("%s is missing: %s.%s" % (what, here, FROM_INPUTS))


def camera_picker():
    """Browse button for a tracked camera file."""
    from griptape_nodes.traits.file_system_picker import FileSystemPicker

    return FileSystemPicker(allow_files=True, allow_directories=False, file_extensions=CAMERA_EXTENSIONS)


def file_prefix(value, source, fallback):
    """The file_prefix to use: the one given, else a name from the plate (or a file made from
    it): 'shot.1500.png' -> 'shot_1500', 'shot_1500_geo_v002.npz' -> 'shot_1500'."""
    value = (value or "").strip()
    if value:
        return value
    try:
        path = source if isinstance(source, str) and os.path.isfile(source) else plate_file(source)
    except Exception:
        return fallback
    stem = os.path.splitext(os.path.basename(path))[0]
    stem = re.sub(r"(_geo)?(_v\d+)?$", "", stem)
    stem = re.sub(r"[^\w-]+", "_", stem).strip("_")
    return stem or fallback


def plate_file(artifact):
    """Absolute path of the plate on disk: Nuke's Read and the other frames need the file
    itself, not its pixels."""
    from griptape.artifacts import ImageArtifact, ImageUrlArtifact
    from griptape_nodes.files.file import File

    if isinstance(artifact, dict):
        value = artifact.get("value")
    elif isinstance(artifact, ImageUrlArtifact):
        value = artifact.value
    elif isinstance(artifact, ImageArtifact):
        raise ValueError("The plate arrived as pixels without a file: load it with Load Image from a file.")
    else:
        value = str(artifact) if artifact else None
    if not value or not isinstance(value, str):
        raise ValueError("The plate has no file path.")
    path = value if os.path.isfile(value) else File(value).resolve()
    if not os.path.isfile(path):
        raise ValueError("The plate file was not found: %s" % path)
    return path.replace("\\", "/")


def frame_path(seq, frame):
    """'plate.####.png', 1012 -> 'plate.1012.png'."""
    n = seq.count("#")
    return seq.replace("#" * n, "%0*d" % (n, frame)) if n else seq


def load_rgb(path):
    """(H, W, 3) uint8. 8/16-bit images through Pillow; EXR (linear) through OpenCV with a
    plain sRGB-ish curve, enough for feature matching."""
    if path.lower().endswith(".exr"):
        os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
        import cv2

        img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        if img is None:
            raise ValueError("Could not read %s" % path)
        img = img[..., :3][..., ::-1] if img.ndim == 3 else np.repeat(img[..., None], 3, -1)
        img = np.clip(np.nan_to_num(img.astype(np.float32)), 0, 1) ** (1 / 2.2)
        return (img * 255 + 0.5).astype(np.uint8)
    from PIL import Image

    im = Image.open(path)
    if im.mode in ("I;16", "I;16B", "I;16L", "I"):
        a = np.asarray(im, np.float32)
        a = (a / max(a.max(), 1.0) * 255).astype(np.uint8)
        return np.repeat(a[..., None], 3, -1)
    return np.asarray(im.convert("RGB"))
