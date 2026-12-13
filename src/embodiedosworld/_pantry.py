"""Small CC0 food models. Source buffer layouts and attribution in modeled-kitchen.md."""
from math import sin, cos
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).with_name("render_assets")/"pantry"
COUNTS = {"croissant": 1031, "food_apple_01": 4019, "lemon": 2231}


def breakfast(a):
    # Stable serving board with a modest rotation relative to the counter edge.
    a.box("board", (.04, 1.035, .91), (.434, .27, .02),
          quat=(cos(.084), 0, 0, -sin(.084)))
    for key, x, y, yaw in (("croissant", -.049, 1.045, -.29),
                            ("food_apple_01", .143, 1.081, .43),
                            ("lemon", .183, .979, -.71)):
        # glTF streams: position, normal, UV and uint16 triangle indices.
        data = (ROOT/(key+".bin")).read_bytes()
        n = COUNTS[key]
        xyz = np.frombuffer(data, "<f4", n*3).reshape(n, 3)
        uv = np.frombuffer(data, "<f4", n*2, 24*n).reshape(n, 2)
        faces = np.frombuffer(data, "<u2", offset=32*n).reshape(-1, 3)
        points = xyz @ np.array([[cos(yaw), sin(yaw), 0], [0, 0, 1], [sin(yaw), -cos(yaw), 0]])
        points += [x, y, .92-points[:, 2].min()]
        a.mesh(key, points, faces, uv)
    rng = np.random.default_rng(99)
    for _ in range(28):
        x, y = rng.normal([-.059, .982], [.077, .048])
        dx, dy = x-.04, y-1.035
        on = abs(.986*dx-.167*dy) < .217 and abs(.167*dx+.986*dy) < .135
        r = rng.uniform(.00085, .0032)
        a.oval("crumb", (x, y, (.92 if on else .90)+r*.39), (r, .7*r, .47*r))


def scanned(part, images, key):
    for role, channel in (("color", "diff"), ("normal", "nor_gl")):
        name = key+"_"+channel
        images[name] = np.asarray(Image.open(ROOT/(name+".jpg")).convert("RGB"))
        part.maps[role] = name
