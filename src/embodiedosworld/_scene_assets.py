"""Compact Blender exports from Poly Haven. See docs/scenes.md for sources."""
from functools import lru_cache
from pathlib import Path

import mujoco as mj
import numpy as np

ROOT = Path(__file__).with_name("render_assets")/"scenes"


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
