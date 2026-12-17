"""Metric finish maps shared between Studio and the offline Blender model."""
import numpy as np
from PIL import Image

from ..downloads import pack
from ..scenes.materials import FINISH, MAPS

# Higher daylight angle through the east sash. At the sill this reaches
# the floor 1.25 m inside the room. The garden is a separate backdrop.
SUN = (-.81, .245, -.533)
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
    wood = np.asarray(Image.open(pack("studio")/"wood_table_001_diff_1k.jpg").convert("L"), dtype="f")
    grain = (wood-wood.mean())/wood.std()
    store("veneer", 212+14*grain+9*noise(33, 3))
    relief("pores", grain, .052)
    store("wax", 105+6*grain+3*fine)
    # Oily thumb marks (whorl ridges), wear and dust on the handle side.
    touch = np.zeros_like(fine)
    for _ in range(15):
        u = x-rng.uniform(.82*n, .97*n)
        v = y-rng.uniform(.21*n, .72*n)
        r = np.hypot(u+.27*v, .68*v)
        touch += np.maximum(0, 1-r/22)*(1+.42*np.sin(r*3.2))
    brush = noise(6, n)
    # Keep roughness directional. Low-frequency stone noise here reads
    # as large changes of reflected radiance on smooth metal in Studio.
    store("brush", 78+3*brush+.8*fine+3*touch)
    relief("hairline", brush, .059)
    # Mineral rings where droplets dried on steel. Local patches keep the
    # dry preparation bench clear and avoid a uniform splatter pattern.
    spots = np.zeros_like(fine)
    for cx, cy in [(213, 359), (743, 855), (901, 514)]:
        for _ in range(52):
            i, j = rng.normal((cy, cx), (79, 62)).astype(int)
            if min(i, j, n-i, n-j) < 18:
                continue
            r = rng.uniform(1.6, 9.)
            yy, xx = np.mgrid[-16:17, -16:17]
            d = np.hypot(xx, yy*.87)
            spots[i-16:i+17, j-16:j+17] += .31*(d < r)+.8*np.exp(-((d-r)/1.4)**2)
    store("water", 72+1.5*fine+12*spots)
    store("salt", 246-12*spots)
    store("mortar", 224+8*cloud+8*fine-37*np.maximum(0, noise(17)-.6))
    store("patina", 90-16*np.exp(-((y/n-.51)/.23)**2)+2*fine)
    # Worn edges on painted door rails, patchy along the run.
    rim = np.minimum.reduce((x, y, n-x, n-y))
    rub = np.exp(-rim/12)*np.clip(.43+.25*cloud, 0, 1)
    store("lacquer", 92+2*fine+4*touch-14*rub)
    store("edge", 239+12*rub)


def coat(part, images):
    label = part.name.split("/")[1]
    _, key, number = label.split(":")
    color, part.rough, part.metal = FINISH[key]
    gain = 1.
    if key == "chalk":
        gain = .88+.14*((int(number)*137 % 101)/100)
    if key == "light" or key.startswith("lit_"):
        part.glow = 1.8
    part.color = (*[v*gain for v in color], .22 if key == "pane" else 1.)
    p, _, uv, _ = part.mesh
    if key in ("leaf", "sage", "horizon"):
        from ..scenes.garden import garden_maps
        garden_maps(part, images, key)
        return
    if key in MAPS:
        files, tile = MAPS[key]
        for role, file in files.items():
            name = f"{key}_{role}"
            if name not in images:
                with Image.open(file) as image:
                    images[name] = np.asarray(image.convert("RGB"))
            part.maps[role] = name
        if "roughness" in files:
            part.rough = 1.
        uv[:] *= .85/tile
        return
    if key in ("croissant", "lemon", "food_apple_01"):
        from ..scenes.pantry import scanned
        scanned(part, images, key)
        return
    if key in ("towel", "dishcloth"):
        from ..scenes.cloth import weave
        weave(part, images, key)
        return
    if key in ("brass", "nickel") and np.ptp(p[:, 2]) > .068 and np.ptp(p[:, 0]) < .018:
        # The pull's local Z axis runs along the bar.
        if "patina" not in images:
            maps(images)
        uv[:, 0] = .5+np.arctan2(p[:, 1], p[:, 0])/(2*np.pi)
        uv[:, 1] = .5+p[:, 2]/np.ptp(p[:, 2])
        part.maps["roughness"] = "patina"
        part.rough = 1.
    if len(p) != 24:
        return
    if "veneer" not in images:
        maps(images)
    if key in ("oak", "board", "cedar"):
        part.maps.update(color="veneer", roughness="wax", normal="pores")
        # Front plane of a box has Z as its first UV axis.
        uv[8:16] = uv[8:16, ::-1].copy()
        uv[:] *= (.95, .72)
        uv[:, 0] += (int(number)*.618) % 1
    elif key == "floor":
        part.maps.update(color="slate", normal="riven")
        uv[:] *= .85/1.2
    elif key == "grout":
        part.maps.update(color="mortar")
    elif key == "nickel" and part.name.startswith("sink/"):
        part.maps.update(color="salt", roughness="water")
        uv[:] /= np.maximum(uv.max(axis=0), 1e-6)
    elif key == "stone":
        part.maps.update(color="quartz", normal="glaze")
    elif key in ("paint", "lip", "chalk", "lime"):
        part.maps.update(normal="glaze")
        if key == "paint":
            part.maps.update(roughness="lacquer", color="edge")
            for face in uv.reshape(6, 4, 2):
                face /= np.maximum(face.max(axis=0), 1e-6)
    elif key == "steel":
        part.maps.update(normal="hairline", roughness="brush")
        if part.name.startswith("sink/"):
            part.maps.update(color="salt", roughness="water")
        uv[8:16] = uv[8:16, ::-1].copy()
        uv[:] /= np.maximum(uv.max(axis=0), 1e-6)
    if "roughness" in part.maps:
        part.rough = 1.
