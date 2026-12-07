# DBS Griptape Nodes Library - by David Borrull
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""The plate on disk: its file path from a Griptape image artifact, and reading frames of it."""

import os

import numpy as np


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
