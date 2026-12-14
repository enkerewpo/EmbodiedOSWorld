"""Shared visual details for streets and interiors."""
from math import cos, radians, sin

import mujoco as mj
import numpy as np

from embodiedosworld.scenes import gltf
from embodiedosworld.scenes.materials import MAPS


def trim(a, finish, xyz, dims, **kwargs):
    a.box(finish, xyz, dims, contype=0, conaffinity=0, **kwargs)


def pipe(a, finish, start, end, radius):
    a.solid(finish, mj.mjtGeom.mjGEOM_CYLINDER, [radius, 0, 0],
            fromto=[*(start-a.origin), *(end-a.origin)], contype=0, conaffinity=0)


def texture(a, files, name, path, tile, tint=(1., 1., 1.)):
    a.finish(name, tint)
    MAPS[name] = (dict(color=files[path+"/Diffuse.jpg"], normal=files[path+"/nor_gl.jpg"],
                       roughness=files[path+"/Rough.jpg"]), tile)


def road_paint(a, files):
    """White road paint. The stones of the asphalt show through it."""
    a.finish("paintwork", (.74, .74, .71))
    MAPS["paintwork"] = dict(normal=files["asphalt_pit_lane/nor_gl.jpg"],
                             roughness=files["asphalt_pit_lane/Rough.jpg"]), 2.


def specimen(a, files, asset, indices, offset, at, scale=1., turn=0., depth=1.):
    """Instance just one plant or fitting from a glTF containing several side by side."""
    parts = gltf.read(f"{asset}/{asset}.gltf", tuple(sorted(files.items())))
    angle = radians(turn)/2
    # The scene exporter only keeps authored UVs for meshes prefixed with surface_.
    for i in range(len(parts)) if indices is None else indices:
        key, p, normals, uv, faces = parts[i]
        name = f"surface_specimen_{asset}_{i}_{scale}_{depth}"
        if a.spec.mesh(name) is None:
            vertices = (p-offset)*scale
            vertices[:, 2] *= depth
            a.spec.add_mesh(name=name, uservert=vertices.ravel(), usernormal=normals.ravel(),
                            usertexcoord=uv.ravel(), userface=faces.ravel(), maxhullvert=32,
                            inertia=mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX)
        a.body.add_geom(name=f"scan:{key}:{next(a.serial)}", type=mj.mjtGeom.mjGEOM_MESH,
                        meshname=name, pos=at-a.origin, quat=[cos(angle), 0, 0, sin(angle)],
                        rgba=[.38, .43, .21, 1], contype=0, conaffinity=0, mass=0)


def scan(a, files, asset, at, scale=1., turn=0.):
    specimen(a, files, asset, None, (0, 0, 0), at, scale, turn)


def foliage(key):
    """Rebuild the missing alpha channel of leaf cards supplied as black-backed JPEGs."""
    from io import BytesIO
    from PIL import Image

    look = gltf.MATERIALS[key]
    path = look["maps"]["color"]
    if not isinstance(path, str):
        return
    with Image.open(path) as im:
        pixels = np.asarray(im, dtype=float)
    # Suppress JPEG noise outside the silhouette and lift the leaves in backlight.
    alpha = np.clip((pixels.max(axis=2)-18)/32, 0, 1)
    rgb = np.clip(pixels*[1.21, 1.36, 1.17], 0, 255)
    rgba = Image.fromarray(np.dstack((rgb, 255*alpha)).astype("uint8"))
    data = BytesIO()
    rgba.save(data, "PNG")
    data.seek(0)
    look["maps"]["color"] = data


def brighten(key, factor):
    """Multiply the colors of a scanned material."""
    from io import BytesIO
    from PIL import Image

    look = gltf.MATERIALS[key]
    path = look["maps"]["color"]
    if not isinstance(path, str):
        return
    with Image.open(path) as im:
        pixels = np.clip(np.asarray(im.convert("RGB"), dtype=float)*factor, 0, 255)
    data = BytesIO()
    Image.fromarray(pixels.astype("uint8")).save(data, "PNG")
    data.seek(0)
    look["maps"]["color"] = data
