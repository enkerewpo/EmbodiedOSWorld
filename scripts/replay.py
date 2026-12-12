"""Render selected samples with Blender. See docs/replay.md for the command line."""
import argparse
import gzip
import json
from math import tan
from pathlib import Path
import sys


def frames(directory, start, stop, stride):
    with gzip.open(directory / "poses.jsonl.gz", "rt") as track:
        for index, line in enumerate(track):
            if stop is not None and index >= stop:
                break
            if index >= start and (index-start) % stride == 0:
                yield json.loads(line)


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
    scene.camera = scene.objects[args.camera]
    doc = json.loads(path.read_text())
    index = next(n["camera"] for n in doc["nodes"] if n["name"] == args.camera)
    yfov = doc["cameras"][index]["perspective"]["yfov"]
    camera = scene.camera.data
    camera.sensor_fit = "VERTICAL"
    camera.lens = camera.sensor_height / (2 * tan(yfov/2))
    scene.render.engine = "CYCLES"
    scene.cycles.samples = args.samples
    scene.render.resolution_x, scene.render.resolution_y = 1280, 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (.22, .22, .22)
    bpy.ops.object.light_add(type="AREA", location=(1.3, -.8, 2.4))
    light = bpy.context.object
    light.data.energy, light.data.size = 90, 1.5
    light.rotation_euler = (Vector((.45, 0, .2)) - light.location).to_track_quat("-Z", "Y").to_euler()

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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--camera", default="external", choices=("external", "kitchen"))
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--stop", type=int)
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--samples", type=int, default=32)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if args.stride < 1 or args.start < 0 or args.samples < 1:
        parser.error("start must be nonnegative and stride and samples must be positive")
    render(args)
