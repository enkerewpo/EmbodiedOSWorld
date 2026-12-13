"""Seeded Panda lift variations, shared by collection and closed-loop rollouts."""
import numpy as np
from scipy.spatial.transform import Rotation

from ._kitchen_assets import root, texture

FACTORS = ("position", "yaw", "distractors", "lighting", "cameras", "texture")
TEXTURES = {"oak": "wood/wood_grain_1.png", "planks": "wood/wood_planks_wall.png",
            "tile": "tiles/white_square_tiles.png"}
# Keep the entire 20 cm square clear of the rim and the open jaws.
LAYOUT = {"mug": [-.12, .235], "bowl": [.06, .25], "block0": [.2, -.18],
          "block1": [.2, -.065], "bottle": [.21, .08]}


def arguments(parser):
    parser.add_argument("--randomize", nargs="+", choices=("all", *FACTORS), default=[])
    parser.add_argument("--xy-mm", type=float, default=80, help="Training square half-width")
    parser.add_argument("--outer-mm", type=float, help="Sample outside training square up to this half-width")
    parser.add_argument("--yaw-deg", type=float, default=180)
    parser.add_argument("--camera-mm", type=float, default=4)
    parser.add_argument("--camera-deg", type=float, default=2)


def options(args):
    return dict(factors=args.randomize, xy_mm=args.xy_mm, outer_mm=args.outer_mm,
                yaw_deg=args.yaw_deg, camera_mm=args.camera_mm, camera_deg=args.camera_deg)


def sample(seed, factors=(), xy_mm=80, outer_mm=None, yaw_deg=180, camera_mm=4, camera_deg=2):
    enabled = set(FACTORS if "all" in factors else factors)
    if (enabled.difference(FACTORS) or not 0 < xy_mm <= 100 or not 0 <= yaw_deg <= 180
            or not 0 <= camera_mm <= 20 or not 0 <= camera_deg <= 10
            or outer_mm is not None and ("position" not in enabled or not xy_mm < outer_mm <= 100)):
        raise ValueError("Invalid lift domain or outer square (maximum half-width 100 mm)")
    if not enabled:
        return None

    def rng(name):
        return np.random.default_rng([seed, 1 + FACTORS.index(name)])

    domain = dict(factors=sorted(enabled))
    if "position" in enabled:
        gen = rng("position")
        if outer_mm is None:
            xy = gen.uniform(-xy_mm, xy_mm, 2)
        else:
            # Uniform square annulus via area-uniform Chebyshev radius and side.
            radius = np.sqrt(gen.uniform(xy_mm**2, outer_mm**2))
            xy = gen.permutation([gen.choice([-1, 1])*radius, gen.uniform(-radius, radius)])
        domain.update(xy_mm=xy_mm, outer_mm=outer_mm, offset_m=(xy/1000).tolist(),
                      layout_m=LAYOUT)
    if "yaw" in enabled:
        domain.update(yaw_limit_deg=yaw_deg, yaw_deg=rng("yaw").uniform(-yaw_deg, yaw_deg))
    if "distractors" in enabled:
        gen = rng("distractors")
        domain["present"] = {name: bool(gen.integers(2)) for name in LAYOUT if name != "bottle"}
    if "lighting" in enabled:
        gen = rng("lighting")
        domain.update(intensity=gen.uniform(.7, 1.3), rgb_gain=gen.uniform(.8, 1.2, 3).tolist())
    if "cameras" in enabled:
        gen = rng("cameras")
        domain.update(camera_mm=camera_mm, camera_deg=camera_deg)
        domain["cameras"] = {
            name: dict(translation_m=(gen.uniform(-camera_mm, camera_mm, 3)/1000).tolist(),
                       xyz_deg=gen.uniform(-camera_deg, camera_deg, 3).tolist())
            for name in ("external", "wrist")}
    if "texture" in enabled:
        domain["texture"] = str(rng("texture").choice([*TEXTURES, "marble"]))
    return domain


def configure(spec, origin, domain):
    for name, xy in domain.get("layout_m", {}).items():
        spec.body(name).pos[:2] = origin[:2] + xy
    for name, present in domain.get("present", {}).items():
        if not present:
            spec.delete(spec.body(name))
    cup = spec.body("cup")
    cup.pos[:2] += domain.get("offset_m", [0, 0])
    a = np.deg2rad(domain.get("yaw_deg", 0))/2
    cup.quat = [np.cos(a), 0, 0, np.sin(a)]
    if "texture" in domain:
        name = domain["texture"]
        # Each room already defines some of these materials for its fixtures.
        file = (root() / "counters/counter_with_opening/visuals/marble.png" if name == "marble"
                else root() / "textures" / TEXTURES[name])
        texture(spec, "lift_surface", file, [1.4, 1.4])
        spec.geom("table").material = "lift_surface"
        spec.geom("table").rgba = [1]*4


def calibrate(model, domain):
    if "intensity" in domain:
        gain = domain["intensity"] * np.array(domain["rgb_gain"])
        model.light_diffuse[:] *= gain
        model.light_specular[:] *= gain
        model.vis.headlight.diffuse[:] *= gain
    for name, change in domain.get("cameras", {}).items():
        camera = model.camera(name)
        camera.pos[:] += change["translation_m"]
        mount = Rotation.from_quat(camera.quat, scalar_first=True)
        delta = Rotation.from_euler("xyz", change["xyz_deg"], degrees=True)
        camera.quat[:] = (mount * delta).as_quat(scalar_first=True)
