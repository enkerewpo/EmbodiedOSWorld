"""Blender worker for bake_kitchen.py. Scene coordinates are Z-up meters."""
import json
from pathlib import Path
import sys
import struct
import zlib

import bpy
from mathutils import Matrix
import numpy as np


def object_for(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def surface(record):
    """Translate the selected UsdShade context without classifying scene objects."""
    mat = bpy.data.materials.new(record["name"])
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    nodes.clear()
    native = {entry["path"]: nodes.new(entry["id"]) for entry in record["surface"]}

    def socket(collection, key):
        return collection[int(key)] if key.isdecimal() else collection[key]

    for entry in record["surface"]:
        node = native[entry["path"]]
        # Native node modes can change socket layout, so properties come first.
        properties = [f for f in entry["inputs"] if f["name"].startswith("property:")]
        properties.sort(key=lambda f: f["name"] == "property:colorspace")
        for field in properties:
            name, value = field["name"].split(":", 1)[1], field["value"]
            if name == "image":
                node.image = bpy.data.images.load(str(work/value), check_existing=True)
            elif name == "colorspace":
                node.image.colorspace_settings.name = value
            else:
                old = getattr(node, name)
                setattr(node, name, int(value) if isinstance(old, int) else value)
        for field in entry["inputs"]:
            if field["name"].startswith("property:"):
                continue
            if field["value"] is not None:
                socket(node.inputs, field["socket"]).default_value = field["value"]
    for entry in record["surface"]:
        for field in entry["inputs"]:
            if field["source"]:
                source, key = field["source"]
                link(socket(native[source].outputs, key),
                     socket(native[entry["path"]].inputs, field["socket"]))
    return mat


def geometry(name, points, triangles, uv, normals=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points.tolist(), [], triangles.tolist())
    mesh.update()
    layer = mesh.uv_layers.new()
    layer.data.foreach_set("uv", np.asarray(uv[triangles].ravel(), np.float32))
    if normals is not None:
        mesh.polygons.foreach_set("use_smooth", np.ones(len(triangles), bool))
        if hasattr(mesh, "use_auto_smooth"):
            mesh.use_auto_smooth = True
        mesh.normals_split_custom_set_from_vertices(normals.tolist())
    return object_for(name, mesh)



def fabricate(ob, parameters):
    """Apply native mesh parameters, independent of object names or scene."""
    for name in ("visible_shadow", "visible_diffuse"):
        if name in parameters:
            setattr(ob, name, parameters[name])
    operation = parameters.get("fabrication")
    if not operation:
        return
    import bmesh
    mesh = ob.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=operation["merge_distance"])
    bmesh.ops.dissolve_limit(bm, angle_limit=operation["dissolve_angle"],
                            verts=list(bm.verts), edges=list(bm.edges))
    radius = min(operation["radius"], min(e.calc_length() for e in bm.edges)*operation["edge_fraction"])
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=radius, segments=operation["segments"],
                    profile=operation["profile"], affect=operation["affect"],
                    clamp_overlap=operation["clamp_overlap"])
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def construct():
    for record in cfg["objects"]:
        with np.load(work/f"mesh{record['id']}.npz") as geo:
            p, n, uv, f = [geo[k] for k in ("p", "n", "uv", "faces")]
        uv[:, 1] = 1-uv[:, 1]
        mat = surface(record)
        ob = geometry(record["name"], p, f, uv, n)
        ob.data.materials.append(mat)
        fabricate(ob, record["geometry"])


def render(path, size):
    scene.render.resolution_x, scene.render.resolution_y = size
    if not cfg["display"].get("metering"):
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        return
    from display import display_rgb

    # Read the single render as scene-linear floats. Render Result's pixel
    # buffer is not available in every background Blender configuration.
    linear_path = path.with_suffix(".exr")
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(linear_path)
    try:
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(str(linear_path), check_existing=False)
        try:
            rgba = np.empty(size[0]*size[1]*4, np.float32)
            image.pixels.foreach_get(rgba)
            rgb = display_rgb(rgba.reshape(size[1], size[0], 4)[::-1, :, :3], cfg["display"])
            save_png(path, rgb)
        finally:
            bpy.data.images.remove(image)
    finally:
        linear_path.unlink(missing_ok=True)


def save_png(path, rgb):
    """Write already transformed bytes without Blender applying another look."""
    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    height, width, _ = rgb.shape
    rows = b"".join(b"\0" + row.tobytes() for row in rgb)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


work = Path(sys.argv[-1])
cfg = json.loads((work/"scene.json").read_text(encoding="utf-8"))
out = Path(cfg["output"])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Outdoors")
scene.world.light_settings.distance = .38
scene.render.engine = "CYCLES"
scene.render.resolution_percentage = 100
scene.cycles.samples = cfg["samples"]
scene.cycles.seed = 23
scene.cycles.use_adaptive_sampling = False
device = cfg["device"]
if device != "CPU":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = device
    prefs.refresh_devices()
    for entry in prefs.devices:
        entry.use = entry.type == device
    if not any(entry.use for entry in prefs.devices):
        raise RuntimeError(f"No Cycles {device} device available")
    scene.cycles.device = "GPU"
print("Cycles devices", device, flush=True)
scene.cycles.max_bounces = 6
scene.cycles.use_denoising = False
scene.cycles.sample_clamp_indirect = 5
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.camera = camera = object_for("Sensor", bpy.data.cameras.new("Sensor"))
modeled = cfg.get("modeled", False)
if modeled:
    sys.path.insert(0, str(Path(__file__).parent))
    import blender_joinery as joinery
sys.path.insert(0, str(Path(__file__).parent))
from lighting import apply_cycles
apply_cycles(scene, cfg["lights"], cfg["display"], object_for)
construct()
for name, view in cfg["views"].items():
    matrix = Matrix(np.reshape(view["rotation"], (3, 3))).to_4x4()
    matrix.translation = view["eye"]
    camera.matrix_world = matrix
    camera.data.sensor_fit = "VERTICAL"
    camera.data.lens = camera.data.sensor_height/(2*np.tan(np.radians(view["fovy"])/2))
    if modeled:
        # The wrist looks between the fingers. Using Blender's default
        # 10 cm clip plane includes geometry hidden by both live sensors.
        camera.data.clip_start = cfg["near"]
        if not cfg.get("scene"):
            joinery.optics(scene, camera, name)
        if "focus_m" in view:
            camera.data.dof.focus_distance = view["focus_m"]
            print("Manual focus", view["focus_m"], "m")
    render(out/f"{name}.png", view["size"])
