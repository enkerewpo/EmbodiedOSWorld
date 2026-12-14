"""Blender worker for bake_kitchen.py. Scene coordinates are Z-up meters."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector
import numpy as np


def object_for(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def surface(record):
    mat = bpy.data.materials.new(record["name"])
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = nodes.get("Principled BSDF").inputs
    color = record["color"]
    bsdf["Base Color"].default_value = color
    bsdf["Roughness"].default_value = record["rough"]
    bsdf["Metallic"].default_value = record["metal"]
    if color[3] < 1:
        bsdf["Transmission Weight"].default_value = .98
        bsdf["IOR"].default_value = 1.49
    if ":pane:" in record["name"]:
        # Window glass is thin: light goes straight through, and the rest is a sharp reflection.
        fresnel, clear = nodes.new("ShaderNodeFresnel"), nodes.new("ShaderNodeBsdfTransparent")
        gloss, mix = nodes.new("ShaderNodeBsdfGlossy"), nodes.new("ShaderNodeMixShader")
        clear.inputs[0].default_value = (.95, .98, .97, 1)
        gloss.inputs["Roughness"].default_value = 0
        # A pane is a box. Its far side needs the inverse index, or it turns into a mirror.
        side, index = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeMapRange")
        index.inputs["To Min"].default_value, index.inputs["To Max"].default_value = 1.45, 1/1.45
        link(side.outputs["Backfacing"], index.inputs["Value"])
        link(index.outputs["Result"], fresnel.inputs["IOR"])
        link(fresnel.outputs[0], mix.inputs[0])
        link(clear.outputs[0], mix.inputs[1])
        link(gloss.outputs[0], mix.inputs[2])
        link(mix.outputs[0], nodes["Material Output"].inputs["Surface"])
        return mat
    if record["glow"] > 0:
        bsdf["Emission Color"].default_value = color
        bsdf["Emission Strength"].default_value = 4
        if cfg.get("scene") == "patio" and not record["maps"]:
            # A lamp lights its room as a lamp does, but the camera sees it without glare.
            path, strength = nodes.new("ShaderNodeLightPath"), nodes.new("ShaderNodeMapRange")
            strength.inputs["To Min"].default_value, strength.inputs["To Max"].default_value = 30, 4
            link(path.outputs["Is Camera Ray"], strength.inputs["Value"])
            link(strength.outputs["Result"], bsdf["Emission Strength"])
    for role, key in record["maps"].items():
        if key == "hairline":
            # A large panel is flat. Its brush lines stretch the reflections, which a bump map turns into foil.
            bsdf["Anisotropic"].default_value = .8
            link(nodes.new("ShaderNodeTangent").outputs[0], bsdf["Tangent"])
            continue
        image = bpy.data.images.load(str(work/f"{key}.png"), check_existing=True)
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = image
        output = tex.outputs["Color"]
        if role != "color":
            image.colorspace_settings.name = "Non-Color"
        if role == "color":
            mix = nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "MULTIPLY"
            mix.inputs[0].default_value = 1
            link(output, mix.inputs[1])
            mix.inputs[2].default_value = color
            link(mix.outputs[0], bsdf["Base Color"])
            if image.channels == 4:
                link(tex.outputs["Alpha"], bsdf["Alpha"])
        elif role == "emissive":
            link(output, bsdf["Emission Color"])
            bsdf["Emission Strength"].default_value = record["glow"]
            if record["glow"] > 0:
                bsdf["Emission Strength"].default_value = .9
                # A lit screen shows its own picture and reflects little, or sunlight would wash it out.
                bsdf["Base Color"].default_value = (.01, .01, .01, 1)
                for old in bsdf["Base Color"].links:
                    mat.node_tree.links.remove(old)
        elif role == "normal":
            normal = nodes.new("ShaderNodeNormalMap")
            link(output, normal.inputs["Color"])
            link(normal.outputs[0], bsdf["Normal"])
        elif role == "orm":
            split = nodes.new("ShaderNodeSeparateColor")
            link(output, split.inputs[0])
            link(split.outputs[1], bsdf["Roughness"])
            link(split.outputs[2], bsdf["Metallic"])
        elif role in ("roughness", "metallic"):
            link(output, bsdf[role.title()])
    if not record["maps"] and record["glow"] <= 0 and color[3] == 1:
        weather(mat, record)
    return mat


COATED = {"iron", "paint", "lip", "enamel", "safety", "alloy", "graphite", "fins", "juniper", "marking"}


def weather(mat, record):
    """Give a plain finish rounded edges and the small flaws of a real one."""
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = nodes["Principled BSDF"].inputs
    finish = record["name"].split("fixture:")[-1].split(":")[0]
    coated = finish in COATED
    place = nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def noise(scale, detail=4):
        node = nodes.new("ShaderNodeTexNoise")
        node.inputs["Scale"].default_value, node.inputs["Detail"].default_value = scale, detail
        link(place, node.inputs["Vector"])
        return node.outputs[0]

    def ramp(value, low, high, start=0., end=1.):
        node = nodes.new("ShaderNodeMapRange")
        for key, number in zip(("From Min", "From Max", "To Min", "To Max"), (low, high, start, end)):
            node.inputs[key].default_value = number
        link(value, node.inputs["Value"])
        return node.outputs["Result"]

    def combine(operation, a, b):
        node = nodes.new("ShaderNodeMath")
        node.operation = operation
        link(a, node.inputs[0])
        if isinstance(b, (int, float)):
            node.inputs[1].default_value = b
        else:
            link(b, node.inputs[1])
        return node.outputs[0]

    def blend(mask, below, above):
        node = nodes.new("ShaderNodeMixRGB")
        link(mask, node.inputs[0])
        for socket, value in zip(node.inputs[1:], (below, above)):
            if isinstance(value, tuple):
                socket.default_value = value
            else:
                link(value, socket)
        return node.outputs[0]

    color, rough = tuple(record["color"]), record["rough"]
    edge = nodes.new("ShaderNodeBevel")
    edge.samples, edge.inputs["Radius"].default_value = 4, .003
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .16 if coated else .06
    bump.inputs["Distance"].default_value = .001
    link(noise(700 if coated else 260, 2), bump.inputs["Height"])
    link(edge.outputs[0], bump.inputs["Normal"])
    link(bump.outputs[0], bsdf["Normal"])
    patches = noise(7, 6)
    if not coated:
        link(ramp(patches, .3, .7, rough*.82, min(1, rough*1.25)), bsdf["Roughness"])
        link(blend(ramp(patches, .3, .7, 0, .22), color, (*[c*.72 for c in color[:3]], 1)), bsdf["Base Color"])
        return

    # Powder coat is not metal. Bare metal shows only where the edges have worn.
    flat = nodes.new("ShaderNodeNewGeometry")
    turn = nodes.new("ShaderNodeVectorMath")
    turn.operation = "DOT_PRODUCT"
    link(edge.outputs[0], turn.inputs[0])
    link(flat.outputs["True Normal"], turn.inputs[1])
    worn = combine("MULTIPLY", ramp(turn.outputs["Value"], .985, .90), ramp(noise(38, 8), .55, .66))
    up = nodes.new("ShaderNodeSeparateXYZ")
    link(flat.outputs["Normal"], up.inputs[0])
    dust = combine("MULTIPLY", ramp(up.outputs["Z"], -.4, 1, .05, .42), ramp(patches, .35, .7))
    coat = blend(ramp(noise(2.5, 5), .3, .7, 0, .5), color, tuple(min(1, c*1.35+.012) for c in color[:3])+(1,))
    link(blend(worn, blend(dust, coat, (.23, .205, .17, 1)), (.36, .35, .33, 1)), bsdf["Base Color"])
    link(worn, bsdf["Metallic"])
    grain = combine("ADD", ramp(noise(16, 8), .3, .7, .42, .66), combine("MULTIPLY", dust, .35))
    link(grain, bsdf["Roughness"])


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


def construct():
    points, triangles, coords = [], [], []
    materials, surface_uv = [], []
    for record in cfg["objects"]:
        with np.load(work/f"mesh{record['id']}.npz") as geo:
            p, n, uv, f = [geo[k] for k in ("p", "n", "uv", "faces")]
        uv[:, 1] = 1-uv[:, 1]
        mat = surface(record)
        if record["atlas"] and not cfg["views"]:
            face, (x, y, w, h) = record["atlas"]
            materials.append(mat)
            surface_uv.extend(uv[face*4:face*4+4])
            triangles.extend(f[face*2:face*2+2]-face*4+len(points))
            points.extend(p[face*4:face*4+4])
            coords.extend([[x, y], [x+w, y], [x+w, y+h], [x, y+h]])
            f = np.delete(f, [2*face, 2*face+1], axis=0)
        ob = geometry(record["name"], p, f, uv, n)
        ob.data.materials.append(mat)
        if modeled:
            joinery.fabricate(ob, record)
    if points:
        # Keep the material UVs for bounce rays and the reflection panorama.
        # Only bake writes use the second, non-overlapping UV layer.
        faces = np.array(triangles)
        target = geometry("Diffuse receivers", np.array(points), faces, np.array(surface_uv))
        mesh = target.data
        for index, mat in enumerate(materials):
            mesh.materials.append(mat)
            for poly in mesh.polygons[2*index:2*index+2]:
                poly.material_index = index
        atlas = mesh.uv_layers.new(name="Atlas")
        atlas.data.foreach_set("uv", (np.array(coords, np.float32)[faces].ravel()/cfg["size"]))
        mesh.uv_layers[0].active_render = True
        return target


def lighting():
    scene.world.use_nodes = True
    tree = scene.world.node_tree
    env = tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(cfg["park"])
    sky = env.outputs[0]
    if cfg.get("scene"):
        # Split off the HDR sun disc. Without a clamp it casts a second,
        # lower shadow in addition to the resolved directional source.
        clamp = tree.nodes.new("ShaderNodeVectorMath")
        clamp.operation = "MINIMUM"
        clamp.inputs[1].default_value = (12., 12., 12.)
        tree.links.new(sky, clamp.inputs[0])
        sky = clamp.outputs[0]
    tree.links.new(sky, tree.nodes["Background"].inputs[0])
    tree.nodes["Background"].inputs[1].default_value = .85
    sun = object_for("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.rotation_euler = Vector(cfg["sun"]).to_track_quat("-Z", "Y").to_euler()
    sun.data.energy, sun.data.angle, sun.data.color = 5., .028, (1., .89, .73)
    if cfg.get("scene"):
        scene.view_settings.exposure = 0 if cfg["scene"] == "patio" else 1.65
        sun.data.energy, sun.data.angle, sun.data.color = 4., .012, (1., .92, .79)
    for x, y, z in cfg["lamps"]:
        lamp = object_for("Ceiling light", bpy.data.lights.new("Ceiling light", "AREA"))
        lamp.location = x, y, z+cfg["floor"]
        lamp.data.shape, lamp.data.size = "DISK", .37
        lamp.data.energy, lamp.data.color = 74, (1., .84, .68)
        if cfg.get("scene"):
            # Approximate warm-white LED luminous efficacy of radiation.
            lamp.data.energy = cfg["lumens"]/300.
            lamp.data.color = (1., .84, .66)


def render(path, size):
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def bake(target):
    size = cfg["size"]
    destinations = []
    for mat in target.data.materials:
        nodes = mat.node_tree.nodes
        node = nodes.new("ShaderNodeTexImage")
        nodes.active = node
        destinations.append(node)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target
    values = {}
    passes = [("indirect", "DIFFUSE", {"INDIRECT"}), ("ao", "AO", set())]
    if cfg.get("scene") in ("apartment", "connected"):
        passes.append(("fill", "DIFFUSE", {"DIRECT"}))
    for key, mode, components in passes:
        # Resolve visibility of the sky and recessed lamps per texel.
        # Leave solar occlusion to the live shadow map, including the robot.
        if key == "fill":
            sun = bpy.data.objects["Sun"].data
            energy, sun.energy = sun.energy, 0.
        image = bpy.data.images.new(mode, size, size, float_buffer=True, is_data=True)
        for node in destinations:
            node.image = image
        bpy.ops.object.bake(type=mode, pass_filter=components,
                            uv_layer="Atlas", margin=3, margin_type="EXTEND")
        if key == "fill":
            sun.energy = energy
        pixels = np.empty(size*size*4, "f")
        image.pixels.foreach_get(pixels)
        rgba = pixels.reshape(size, size, 4)
        if mode == "DIFFUSE":
            values[key] = rgba[:, :, :3].astype("f2")
        else:
            values["ao"] = rgba[:, :, 0].astype("f2")
        print(key, np.percentile(rgba[:, :, 0], [50, 75, 95, 99]), flush=True)
    np.savez_compressed(out/"light.npz", **values)
    camera.location = cfg["probe"]
    camera.rotation_euler = (np.pi/2, 0, -np.pi/2)
    camera.data.type = "PANO"
    camera.data.panorama_type = "EQUIRECTANGULAR"
    scene.render.image_settings.file_format = "HDR"
    render(out/"probe.hdr", (1024, 512))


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
if modeled and not cfg.get("scene"):
    joinery.light(scene, cfg, object_for)
else:
    lighting()
target = construct()
if cfg["views"]:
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
else:
    bake(target)
