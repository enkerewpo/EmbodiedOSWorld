"""Metric finish maps shared between Studio and the offline Blender model."""
import numpy as np
from PIL import Image

from ._joinery import FINISH
from ._studio_scene import ASSETS

# Brightest texel in the pinned 2048 x 1024 garden panorama (1228, 451).
# In Blender +X is the centre longitude, -Y is to camera right.
SUN = (-.796, .577, -.185)
DOWNLIGHTS = ((-1.34, .33, 2.68), (.62, -.67, 2.68), (-1.34, -2.56, 2.68), (1.54, -2.56, 2.68))


def maps(images):
    rng = np.random.default_rng(501)
    n = 1024

    def noise(x, y=None):
        src = rng.normal(size=(y or x, x)).astype("f")
        return np.asarray(Image.fromarray(src).resize((n, n), Image.Resampling.BICUBIC))

    def store(key, data):
        if data.ndim == 2:
            data = np.repeat(data[:, :, None], 3, axis=-1)
        images[key] = np.uint8(np.clip(data, 0, 255))

    def relief(key, height, strength):
        dy, dx = np.gradient(height)
        normal = np.dstack((-dx*strength, dy*strength, np.ones_like(dx)))
        normal /= np.linalg.norm(normal, axis=2, keepdims=True)
        store(key, 127.5+127.5*normal)

    # 1.2 m square of honed limestone, 600 mm modules with a 3 mm joint.
    y, x = np.indices((n, n))
    fine, cloud = noise(n), noise(7)+.6*noise(31)+.24*noise(92)
    edge = np.minimum(abs((x+256) % 512-256), abs((y+256) % 512-256))
    stone = 230+6*cloud+4*fine-32*(fine > 2.15)
    store("quartz", stone)
    store("slate", stone-57*(edge <= 1)-18*(edge == 2)+np.where(x//512 == y//512, 4, -4))
    relief("riven", cloud+.07*fine-2*(edge < 2), .14)
    relief("glaze", noise(22)+.2*noise(96)+.018*fine, .29)
    # Cross-grain pores and long rays from the bundled CC0 oak photograph.
    wood = np.asarray(Image.open(ASSETS/"wood_table_001_diff_1k.jpg").convert("L"), dtype="f")
    grain = (wood-wood.mean())/wood.std()
    store("veneer", 212+14*grain+9*noise(33, 3))
    relief("pores", grain, .052)
    store("wax", 105+6*grain+4*cloud+5*fine)
    # Oily thumb marks (whorl ridges), wear and dust on the handle side.
    touch = np.zeros_like(fine)
    for _ in range(15):
        u = x-rng.uniform(.82*n, .97*n)
        v = y-rng.uniform(.21*n, .72*n)
        r = np.hypot(u+.27*v, .68*v)
        touch += np.maximum(0, 1-r/22)*(1+.42*np.sin(r*3.2))
    brush = noise(6, n)
    store("brush", 76+6*brush+4*cloud+29*touch+3*fine+35*(fine > 3.1))
    relief("hairline", brush, .059)
    store("lacquer", 92+4*cloud+4*fine+11*touch)


def coat(part, images):
    label = part.name.split("/")[1]
    _, key, number = label.split(":")
    color, part.rough, part.metal = FINISH[key]
    gain = 1.
    if key == "chalk":
        gain = .88+.14*((int(number)*137 % 101)/100)
    if key == "light":
        part.glow = 1.8
    part.color = (*[v*gain for v in color], 1.)
    p, _, uv, _ = part.mesh
    if len(p) != 24:
        return
    if "veneer" not in images:
        maps(images)
    if key in ("oak", "board"):
        part.maps.update(color="veneer", roughness="wax", normal="pores")
        # Front plane of a box has Z as its first UV axis.
        uv[8:16] = uv[8:16, ::-1].copy()
        uv[:] *= (.95, .72)
        uv[:, 0] += (int(number)*.618) % 1
    elif key == "floor":
        part.maps.update(color="slate", normal="riven")
        uv[:] *= .85/1.2
    elif key == "stone":
        part.maps.update(color="quartz", normal="glaze")
    elif key in ("paint", "lip", "chalk", "lime"):
        part.maps.update(normal="glaze")
        if key == "paint":
            part.maps.update(roughness="lacquer")
    elif key == "steel":
        part.maps.update(normal="hairline", roughness="brush")
        uv[8:16] = uv[8:16, ::-1].copy()
        uv[:] /= np.maximum(uv.max(axis=0), 1e-6)
    if "roughness" in part.maps:
        part.rough = 1.
