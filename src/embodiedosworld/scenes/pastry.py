"""Kitchen island finishes in local material coordinates, shared by both renderers."""
import mujoco as mj
import numpy as np
from PIL import Image


def _board(images):
    """A flush maple insert with a routed juice groove in honed stone."""
    from ..rendering.studio import ASSETS

    rng = np.random.default_rng(719)
    grain = np.asarray(Image.open(ASSETS/"wood_table_001_diff_1k.jpg").convert("L"), "f")
    grain = (grain-grain.mean())/grain.std()
    v, u = np.indices(grain.shape, dtype="f")/len(grain)
    x, y = (u-.5)*470, (v-.5)*720  # millimeters from the countertop center
    dx, dy = abs(x-74)-90, abs(y+105)-138
    edge = np.hypot(dx.clip(0), dy.clip(0))+np.minimum(np.maximum(dx, dy), 0)-19
    fine = rng.standard_normal(grain.shape, dtype="f")
    stone = np.array([181, 174, 160])+((fine*6+grain*2)-51*(fine > 2.2))[..., None]
    slat = np.floor((x+40)/38).astype(int)
    wood = 1+.067*grain+.031*fine+.054*np.sin(23*slat)
    wood -= .18*(np.mod(x+40, 38) < .6)
    wood -= .42*np.exp(-((edge+12)/2.3)**2)
    wood -= .54*(edge > -1.5)
    for _ in range(70):
        i, j = rng.integers([204, 515], [525, 830])
        length = rng.integers(13, 100)
        t = np.arange(length)
        wood[i+(t*rng.uniform(-.64, .64)).astype(int), j+t] += rng.uniform(-.14, .12)
    pixels = np.where((edge < 0)[..., None], wood[..., None]*[208, 154, 95], stone)
    images["inlay"] = np.uint8(pixels.clip(0, 255))


def _slice(images, key):
    """Layer cake side and glazed top in two padded atlas regions."""
    rng = np.random.default_rng(782 if key == "block0" else 791)
    n = 256
    y, x = np.indices((n, n))
    fine = rng.normal(size=x.shape)
    crumb = np.asarray(Image.fromarray(rng.normal(size=(56, 56)).astype("f")).resize((n, n)))
    height = y+1.6*np.sin(x*.048)+.7*crumb
    sponge, icing = (([193, 124, 59], [246, 197, 85]) if key == "block0"
                     else ([99, 48, 31], [151, 37, 41]))
    layer = np.mod(height, 78)
    side = np.where((layer < 58)[..., None], sponge, [242, 216, 174])
    side[layer > 73] = icing
    side[height > 229] = icing
    side = side*(1+.13*fine+.12*crumb-.25*(crumb < -1.15))[..., None]
    top = np.array(icing)*(1+.045*crumb+.04*fine)[..., None]
    top[(fine > 1.9) | (crumb > 1.35)] = [245, 223, 193]
    images[key] = np.uint8(np.vstack([np.pad(a, ((8, 8), (0, 0), (0, 0)), mode="edge")
                                      for a in (side, top)]).clip(0, 255))


def dress(model, part, images, body):
    p, _, uv, _ = part.mesh
    if body == "world":
        part.color, part.metal = (1., 1., 1., 1.), 0.
        _board(images)
        part.maps = {"color": "inlay"}
        part.rough = .47
        # Only the upper face receives the cutting board.
        uv[:] = .04 + uv*.1
        uv[20:24] = [[0, 0], [1, 0], [1, 1], [0, 1]]
    elif body.startswith("block"):
        _slice(images, body)
        part.maps = {"color": body}
        part.color, part.rough = (1., 1., 1., 1.), .51
        uv[:16, 0] = .5+np.where(np.arange(16) < 8, p[:16, 1], p[:16, 0])/.049
        uv[:16, 1] = .25+p[:16, 2]*256/(544*.048)
        uv[16:] = (.5, .75)+p[16:, :2]/(.049, .102)
    elif part.maps:  # Textured tableware keeps its own picture.
        if body == "bowl":
            part.color, part.rough = (.79, .65, .52, 1.), .46
    else:
        # Speckled stoneware, with an exposed clay foot and reactive rim.
        rng = np.random.default_rng(147)
        # Glaze in the model's own color: instructions name it and the robot's cameras see it.
        mat = model.geom_matid[part.geom]
        linear = (model.geom_rgba[part.geom] if mat < 0 else model.mat_rgba[mat])[:3]
        clay = 255*np.where(linear <= .0031308, 12.92*linear, 1.055*linear**(1/2.4)-.055)
        key = "glaze-"+"-".join(f"{c:.0f}" for c in clay)
        if key not in images:
            y, x = np.indices((256, 512))
            fine = rng.normal(size=x.shape)
            field = 1+.018*fine+.021*np.sin(y*.76)+.028*np.sin(.09*y+.03*x)
            field -= .52*(fine > 2.45)
            rgb = field[..., None]*clay
            rgb[y < 21] = [154, 109, 71]
            rgb[(y > 239) & (y < 246)] *= .54
            rgb[y >= 246] = [232, 215, 180]
            images[key] = np.uint8(rgb.clip(0, 255))
        i = part.geom
        rot = np.empty(9)
        mj.mju_quat2Mat(rot, model.geom_quat[i])
        local = p @ rot.reshape(3, 3).T+model.geom_pos[i]
        h = {"cup": .082, "cup2": .082, "mug": .075, "bowl": .055}[body]
        uv[:] = np.column_stack((.5+(local[:, 0]+.53*local[:, 1])/.135,
                                 .01+.98*local[:, 2]/h))
        part.maps = {"color": key}
        part.color, part.rough = (1., 1., 1., 1.), .27
