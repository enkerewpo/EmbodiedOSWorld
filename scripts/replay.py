"""Replay a recorded trial through Blender Cycles. See docs/replay.md."""
import argparse
from bisect import bisect_right
import gzip
import json
from math import tan
import os
from pathlib import Path
import shutil
import subprocess
import sys

# Blender runs this script with its own Python, which has to find embodiedosworld in a checkout or an installed copy.
_HERE = Path(__file__).resolve()
PACKAGE = str(_HERE.parents[1]/"src" if (_HERE.parents[1]/"src").exists() else _HERE.parents[3])


def frames(directory, start, stop, stride):
    with gzip.open(directory / "poses.jsonl.gz", "rt", encoding="utf-8") as track:
        for index, line in enumerate(track):
            if stop is not None and index >= stop:
                break
            if index >= start and (index-start) % stride == 0:
                yield json.loads(line)


def _studio(scene):
    import bpy
    from mathutils import Vector

    sys.path.insert(0, PACKAGE)
    from embodiedosworld.downloads import pack
    world = scene.world = bpy.data.worlds.new("Studio")
    world.use_nodes = True
    nodes = world.node_tree.nodes
    env = nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(pack("studio") / "brown_photostudio_02_1k.hdr"))
    world.node_tree.links.new(env.outputs[0], nodes["Background"].inputs[0])
    nodes["Background"].inputs[1].default_value = .41
    scene.view_settings.exposure = -.65
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    z = next((o.matrix_world.translation.z for o in scene.objects
              if o.name.endswith("_table")), 0.)
    for pos, size, power, color in (
        ((-1.2, -.76, z+1.7), 1.25, 145, (1., .91, .78)),
        ((1.45, .3, z+1.9), 1.5, 68, (.8, .92, 1.)),
        ((.1, 1.28, z+1.55), .66, 42, (1., .95, .84)),
    ):
        light = bpy.data.lights.new("Softbox", "AREA")
        light.shape, light.size, light.energy, light.color = "DISK", size, power, color
        obj = bpy.data.objects.new("Softbox", light)
        scene.collection.objects.link(obj)
        obj.location = pos
        obj.rotation_euler = (Vector((.33, .1, z)) - obj.location).to_track_quat("-Z", "Y").to_euler()


def _recorded_lighting(row, directory):
    """Resolve portable assets without deriving time from frame or wall clocks."""
    lighting = row.get("lighting")
    if lighting is None:
        return None
    sources = []
    for recorded in lighting["sources"]:
        source = dict(recorded)
        for key in ("inputs:texture:file", "inputs:shaping:ies:file"):
            if key in source:
                source[key] = str(directory / source[key])
        sources.append(source)
    return sources, lighting["settings"]


def _set_lighting(scene, lighting):
    import bpy
    if PACKAGE not in sys.path:
        sys.path.insert(0, PACKAGE)
    from embodiedosworld.rendering.lighting import apply_cycles

    for obj in list(scene.objects):
        if obj.type == "LIGHT":
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data.users == 0:
                bpy.data.lights.remove(data)
    if scene.world is not None:
        world = scene.world
        images = [n.image for n in world.node_tree.nodes
                  if n.type == "TEX_ENVIRONMENT" and n.image] if world.use_nodes else []
        scene.world = None
        if world.users == 0:
            bpy.data.worlds.remove(world)
        for image in images:
            if image.users == 0:
                bpy.data.images.remove(image)
    def make(name, data):
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        return obj

    if lighting is None:
        _studio(scene)
    else:
        scene.world = bpy.data.worlds.new("Recorded lighting")
        apply_cycles(scene, *lighting, make)


def _set_surfaces(scene, row, materials):
    for name, value in row.get("lighting", {}).get("surfaces", {}).items():
        if name not in materials:
            obj = scene.objects.get(name)
            if obj is None or not obj.data.materials:
                continue
            # glTF may share a finish with non-emitting geometry.
            material = obj.data.materials[0].copy()
            obj.data.materials[0] = material
            materials[name] = material
        shader = materials[name].node_tree.nodes.get("Principled BSDF")
        if shader is None:
            continue
        shader.inputs["Emission Color"].default_value = (*value["emission"], 1.)
        shader.inputs["Emission Strength"].default_value = 1.
        if "diffuse" in value:
            shader.inputs["Base Color"].default_value = (*value["diffuse"], 1.)


def _water(scene):
    import bpy

    obj = bpy.data.objects.new("Water", bpy.data.meshes.new("Water"))
    scene.collection.objects.link(obj)
    mat = bpy.data.materials.new("Water")
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (.48, .85, .98, 1.)
    shader.inputs["Roughness"].default_value = .04
    shader.inputs["IOR"].default_value = 1.333
    shader.inputs["Transmission Weight"].default_value = .94
    obj.data.materials.append(mat)
    return obj


def _surface(water, path):
    import numpy as np

    mesh = water.data
    mesh.clear_geometry()
    if path is not None:
        with np.load(path, allow_pickle=False) as data:
            mesh.from_pydata(data["vertices"].tolist(), [], data["faces"].tolist())
            mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
            if "normals" in data and len(mesh.vertices):
                # Preserve the smoothed density gradients across tessellation.
                if hasattr(mesh, "use_auto_smooth"):
                    mesh.use_auto_smooth = True
                mesh.normals_split_custom_set_from_vertices(data["normals"].tolist())
    mesh.update()


def render(args):
    import bpy
    from mathutils import Vector
    from mathutils.kdtree import KDTree

    directory = args.directory.resolve()
    output = directory / "frames"
    output.mkdir(exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = directory / "scene.gltf"
    bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False)
    scene = bpy.context.scene
    if args.camera not in scene.objects:
        raise ValueError(f"Camera {args.camera!r} was not recorded")
    scene.camera = scene.objects[args.camera]
    doc = json.loads(path.read_text(encoding="utf-8"))
    index = next(n["camera"] for n in doc["nodes"] if n["name"] == args.camera)
    yfov = doc["cameras"][index]["perspective"]["yfov"]
    camera = scene.camera.data
    camera.sensor_fit = "VERTICAL"
    camera.lens = camera.sensor_height / (2 * tan(yfov/2))
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except TypeError:
        # Some distro builds, including Blender 4.0 on arm64, omit OIDN.
        scene.cycles.use_denoising = False
        print("Cycles OpenImageDenoise unavailable. Rendering without denoising.")
    else:
        scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = args.size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    previous_lighting = None
    surface_materials = {}
    _studio(scene)
    samples = {int(p.stem): p for p in (directory / "liquid").glob("*.npz")}
    ticks = sorted(samples)
    if ticks:
        water = _water(scene)

    # Recover the original vertex IDs even if the importer reordered the mesh.
    first = next(frames(directory, 0, 1, 1))
    order = {}
    for name, points in first["flex"].items():
        mesh = scene.objects[name].data
        tree = KDTree(len(points))
        for i, point in enumerate(points):
            tree.insert(Vector(point), i)
        tree.balance()
        indices = []
        for vertex in mesh.vertices:
            _, i, distance = tree.find(vertex.co)
            if distance > 1e-5:
                raise ValueError(f"Unexpected vertex position in {name}")
            indices.append(i)
        if len(set(indices)) != len(points):
            raise ValueError(f"Ambiguous vertex mapping in {name}")
        order[name] = indices
    for row in frames(directory, args.start, args.stop, args.stride):
        lighting = _recorded_lighting(row, directory)
        if lighting != previous_lighting:
            _set_lighting(scene, lighting)
            previous_lighting = lighting
        _set_surfaces(scene, row, surface_materials)
        if ticks:
            sample = bisect_right(ticks, row["tick"]) - 1
            _surface(water, samples[ticks[sample]] if sample >= 0 else None)
        if args.camera == "wrist" and "wrist" in row:
            scene.camera.rotation_mode = "QUATERNION"
            scene.camera.location = row["wrist"][:3]
            scene.camera.rotation_quaternion = row["wrist"][3:]
        for name, pose in row["bodies"].items():
            obj = scene.objects[name]
            obj.rotation_mode = "QUATERNION"
            obj.location, obj.rotation_quaternion = pose[:3], pose[3:]
        for name, points in row["flex"].items():
            mesh = scene.objects[name].data
            for vertex, i in zip(mesh.vertices, order[name], strict=True):
                vertex.co = points[i]
            mesh.update()
        scene.render.filepath = str(output / f"{row['tick']:09d}.png")
        bpy.ops.render.render(write_still=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--cycles", action="store_true", help="launch Blender in background mode")
    parser.add_argument("--camera", default="external", choices=("external", "kitchen", "wrist", "observer"))
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stop", type=int)
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--size", nargs=2, type=int, default=(1280, 960), metavar=("WIDTH", "HEIGHT"))
    worker = "--" in sys.argv
    argv = sys.argv[sys.argv.index("--")+1:] if worker else sys.argv[1:]
    args = parser.parse_args(argv)
    if args.stride < 1 or args.start < 0 or args.samples < 1 or min(args.size) < 1:
        parser.error("start must be nonnegative and stride, size and samples must be positive")
    if not worker and args.cycles:
        python = os.environ.get("EOW_BLENDER_PYTHON")
        blender = shutil.which("blender")
        if python:
            cmd = [python]
        elif blender:
            cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "1",
                   "--python"]
        else:
            try:
                import bpy  # noqa: F401
            except ImportError:
                parser.error("Install Blender 4.x or set EOW_BLENDER_PYTHON to Python with bpy")
            return render(args)
        # Blender parses --cycles-* flags itself and treats --cycles as ambiguous.
        argv.remove("--cycles")
        return subprocess.call([*cmd, str(Path(__file__).resolve()), "--", *argv])
    if not worker:
        parser.error("Use --cycles to launch Blender")
    render(args)


if __name__ == "__main__":
    result = main()
    if result:
        sys.exit(result)
