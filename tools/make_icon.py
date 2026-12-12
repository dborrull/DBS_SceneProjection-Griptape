# DBS_SceneProjection for Griptape - by David Borrull (adapted from DBS_SceneProjection's tools/make_icon.py)
# MIT License - Copyright (c) 2026 David Borrull. See LICENSE.
"""Draws the DBS menu icon: nuke/DBS_SceneProjection_Griptape.png (24 px) and @2x (48 px).

python tools/make_icon.py        (needs Pillow)

A rounded amber square with a white graph node (the Griptape side) throwing a projection
frustum onto a box (the Nuke scene), drawn at 8x and scaled down. Amber, not teal, so it
reads apart from DBS_SceneProjection in the same menu.
"""

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AMBER = (214, 112, 38, 255)
WHITE = (255, 255, 255, 255)
SOFT = (255, 255, 255, 95)
S = 8                      # supersampling


def draw(size):
    n = size * S
    u = n / 48.0                                   # design units: a 48 x 48 grid
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1 * u, 1 * u, 47 * u, 47 * u], radius=9 * u, fill=AMBER)

    def P(x, y):
        return (x * u, y * u)

    lw = max(int(round(2.6 * u)), 1)
    # Box on the right, oblique view: front face, top, side.
    fx0, fy0, fx1, fy1 = 26, 20, 38, 35
    dx, dy = 5, -5
    front = [P(fx0, fy0), P(fx1, fy0), P(fx1, fy1), P(fx0, fy1)]
    top = [P(fx0, fy0), P(fx0 + dx, fy0 + dy), P(fx1 + dx, fy0 + dy), P(fx1, fy0)]
    side = [P(fx1, fy0), P(fx1 + dx, fy0 + dy), P(fx1 + dx, fy1 + dy), P(fx1, fy1)]
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(over).polygon(front, fill=SOFT)
    im.alpha_composite(over)
    d = ImageDraw.Draw(im)
    # Frustum from the node's output port to the front face's corners.
    port = (16, 27.5)
    for c in ((fx0, fy0), (fx0, fy1)):
        d.line([P(*port), P(*c)], fill=WHITE, width=max(int(round(1.6 * u)), 1))
    for poly in (front, top, side):
        d.line(poly + [poly[0]], fill=WHITE, width=lw, joint="curve")
    # Graph node: a rounded block with a header bar, an input port and an output port.
    d.rounded_rectangle([5 * u, 20 * u, 15 * u, 35 * u], radius=2.2 * u, fill=WHITE)
    d.rectangle([7 * u, 23 * u, 13 * u, 24.6 * u], fill=AMBER)
    r = 2.4
    d.ellipse([(port[0] - r) * u, (port[1] - r) * u, (port[0] + r) * u, (port[1] + r) * u],
              fill=WHITE, outline=AMBER, width=max(int(round(1.2 * u)), 1))
    d.ellipse([(5 - r) * u, (port[1] - r) * u, (5 + r) * u, (port[1] + r) * u],
              fill=WHITE, outline=AMBER, width=max(int(round(1.2 * u)), 1))
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    for size, name in ((24, "DBS_SceneProjection_Griptape.png"), (48, "DBS_SceneProjection_Griptape@2x.png")):
        path = os.path.join(ROOT, "nuke", name)
        draw(size).save(path)
        print("wrote", path)
