"""Compact Blender exports from Poly Haven. See docs/scenes.md for sources."""
from functools import lru_cache
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image

ROOT = Path(__file__).with_name("render_assets")/"scenes"
VARNISH = {"herringbone_parquet": .32, "wood_floor": .38}


@lru_cache(maxsize=16)
def _surfaces(asset):
    with np.load(ROOT/f"{asset}.npz", allow_pickle=False) as data:
        return [(key, data[key], data[key+"-tri"]) for key in data.files if not key.endswith("-tri")]


def model(a, asset, xyz, scale=1., yaw=0., *, leaves=False):
    """Share mesh buffers across instances. Only the separate proxies collide."""
    for key, vertices, faces in _surfaces(asset):
        if leaves and not key.endswith("_leaves"):
            continue
        name = f"surface_{key}_{scale}_{int(leaves)}"
        if a.spec.mesh(name) is None:
            points = vertices[:, :3].copy()
            if leaves:
                points[:, 2] -= points[:, 2].min()
            a.spec.add_mesh(name=name, uservert=(scale*points).ravel(),
                            usernormal=vertices[:, 3:6].ravel(), usertexcoord=vertices[:, 6:].ravel(),
                            userface=faces.ravel(), maxhullvert=32,
                            inertia=mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX)
        color = (.17, .36, .10) if key.endswith("_leaves") else (.48, .31, .19)
        a.body.add_geom(name=f"haven:{key}:{next(a.serial)}", type=mj.mjtGeom.mjGEOM_MESH,
                        meshname=name, pos=xyz-a.origin, rgba=[*color, 1.],
                        quat=[np.cos(yaw/2), 0, 0, np.sin(yaw/2)],
                        contype=0, conaffinity=0, mass=0)


def proxy(a, xyz, dims):
    a.body.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=xyz-a.origin,
                    size=np.asarray(dims)/2, rgba=[0]*4)


def planter(a, x, y, z, scale, variant=2, yaw=0.):
    model(a, f"potted_plant_0{variant}", (x, y, z), scale, yaw)
    h = (.53 if variant == 1 else .336)*scale
    a.body.add_geom(type=mj.mjtGeom.mjGEOM_CYLINDER, pos=(x, y, z+h/2)-a.origin,
                    size=[.225*scale, h/2, 0], rgba=[0]*4)


# Paint and fabric colours in sRGB. Preserve the variation in the survey
# instead of multiplying already dark leather and bare cement by a second dye.
_DYE = {
    "white_plaster_02": ((222, 216, 204), .43),
    "grey_plaster_02": ((182, 200, 190), .32),
    "sofa_02": ((59, 95, 99), 1.25),
    "modern_arm_chair_01_pillow": ((172, 144, 110), 1.50),
    "dining_chair_02": ((112, 79, 49), 1.),
    "precast_stone_paving": ((156, 147, 131), .78),
}


def material(part, images, key, tint=(1., 1., 1.)):
    part.color, part.rough, part.metal = (*tint, 1.), 1., 0.
    for role in ("color", "roughness", "normal"):
        name = key+"_"+role
        if name not in images:
            with Image.open(ROOT/(name+".jpg")) as image:
                pixels = np.asarray(image.convert("RGB"))
            if role == "roughness" and key in VARNISH:
                # Satin varnish, with the local grain of the surveyed wood.
                # Both engines read this same linear map with a unit factor.
                centre = VARNISH[key]
                grain = pixels.astype("f") - np.median(pixels)
                pixels = np.uint8(np.rint(np.clip(255*centre + grain, 64, 128)))
            if role == "color" and key in _DYE:
                dye, strength = _DYE[key]
                grain = pixels.astype("f") - pixels.mean(axis=(0, 1), dtype="f")
                pixels = np.uint8(np.clip(grain*strength + np.asarray(dye, "f"), 0, 255))
            images[name] = pixels
        part.maps[role] = name
