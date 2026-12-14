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


def porch(a, rise, half=1.9, width=3., start=4.3, side=1, name=""):
    """Landing, steps and a ramp in front of a door at the zero of `a`, down to a street that is `rise` lower.

    The ramp begins `start` meters to the right (`side` 1) or to the left (-1). Without `side` there is none. `name`
    goes before the names of both. Needs the finishes pavers, basalt, cast and bronze.
    """
    deep, reach = 1.7, start if side else half
    a.box("pavers", ((side or 1)*(reach-half)/2, -deep/2, -rise/2), (reach+half, deep, rise))
    steps = -int(-rise//.17)
    a.block("stairs", (0, -deep-steps*.16, -rise), name=name+"steps", rise=rise, width=width, going=.32,
            rails=False, finish="pavers")
    for j in range(steps):
        trim(a, "iron", (0, -deep-.32*(j+1)+.044, .001-j*rise/steps), (width, .034, .003))
    if side:
        _ramp(a, rise, half, start, side, name)


def _ramp(a, rise, half, start, side, name):
    run = 12*rise
    a.block("ramp", (side*(start+run/2), -.91, -rise), turn=90*side, name=name+"ramp", rise=rise, width=1.26,
            rails=False, finish="cast")
    # Recess the supporting plinth under the sloping deck.
    count = max(1, round(run/.10))
    for j in range(count):
        height = rise*(1-(j+1)/count)-.026
        if height > 0:
            a.box("basalt", (side*(start+run*(j+.5)/count), -.91, -rise+height/2), (run/count, 1.24, height))
    posts = max(1, round(run/.92))
    level = [half-.21, 3.] if start > half+1.5 else []
    for y in (-1.55, -.27):
        # Beside the steps only the street side needs a rail. The other side is the wall.
        flat = level if y < -1 else []
        for x in flat+[start+run*j/posts for j in range(posts+1)]:
            z = -max(0, x-start)/12
            pipe(a, "iron", (side*x, y, z-.04), (side*x, y, z+.94), .028)
        for h in (.14, .54, .94):
            finish = "bronze" if h == .94 else "iron"
            if flat:
                pipe(a, finish, (side*flat[0], y, h), (side*start, y, h), .026)
            pipe(a, finish, (side*start, y, h), (side*(start+run), y, h-rise), .026)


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
