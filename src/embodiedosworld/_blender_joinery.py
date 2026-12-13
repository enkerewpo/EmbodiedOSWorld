"""Blender 4.0.2 fabrication, luminaire and lens setup for the modeled kitchen."""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def fabricate(obj, record):
    """Machine the closed stock with a four-segment cutter, in world metres."""
    if "/fixture:" not in record["name"]:
        return
    key = record["name"].split(":")[1]
    mesh = obj.data
    if key == "horizon":
        obj.visible_shadow = obj.visible_diffuse = False
    if key in ("leaf", "sage"):
        shader = mesh.materials[0].node_tree.nodes.get("Principled BSDF")
        shader.inputs["Subsurface Weight"].default_value = .22
        shader.inputs["Subsurface Scale"].default_value = .00045
        shader.inputs["Subsurface Radius"].default_value = (.51, 1., .22)
    if key == "steel":
        shader = mesh.materials[0].node_tree.nodes.get("Principled BSDF")
        shader.inputs["Anisotropic"].default_value = .37
    if key in ("smoke", "paint", "chalk"):
        shader = mesh.materials[0].node_tree.nodes.get("Principled BSDF")
        shader.inputs["Coat Weight"].default_value = .29
        shader.inputs["Coat Roughness"].default_value = .12
    if len(mesh.vertices) != 24 or len(mesh.polygons) != 12 or key in ("floor", "ceiling", "lime"):
        return
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=.00001)
    bmesh.ops.dissolve_limit(bm, angle_limit=.001, verts=list(bm.verts), edges=list(bm.edges))
    radius = {"board": .009, "stone": .003, "steel": .005, "chalk": .0016,
              "oak": .002, "linen": .0009}.get(key, .002)
    radius = min(radius, min(e.calc_length() for e in bm.edges)*.44)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=radius, segments=4, profile=.5,
                    affect="EDGES", clamp_overlap=True)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def light(scene, cfg, make):
    if bpy.app.version != (4, 0, 2):
        raise RuntimeError("Modeled kitchen requires Blender 4.0.2")
    world = scene.world
    world.use_nodes = True
    tree = world.node_tree
    env = tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(cfg["park"])
    # Keep diffuse skylight, with direct sun sampled independently.
    limit = tree.nodes.new("ShaderNodeVectorMath")
    limit.operation = "MINIMUM"
    limit.inputs[1].default_value = (12, 12, 12)
    tree.links.new(env.outputs[0], limit.inputs[0])
    tree.links.new(limit.outputs[0], tree.nodes["Background"].inputs[0])
    tree.nodes["Background"].inputs[1].default_value = 1.35

    def lamp(name, kind, xyz, power, rgb, direction=(0, 0, -1)):
        ob = make(name, bpy.data.lights.new(name, kind))
        ob.location = Vector(xyz)+Vector((0, 0, cfg["floor"]))
        ob.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
        ob.data.energy, ob.data.color = power, rgb
        return ob.data

    sun = lamp("Garden", "SUN", (3, -2, 3), 10., (1, .91, .69), cfg["sun"])
    sun.angle = math.radians(.535)
    # Authored rotationally symmetric LM-63 distribution, 10 degree samples.
    # This is a designed reflector, not a measured manufacturer's photometry.
    profile = bpy.data.texts.new("opal.ies")
    profile.write("""IESNA:LM-63-1995
[TEST] EOW recessed opal
TILT=NONE
1 800 1 19 1 1 2 0.09 0.09 0
1 1 9
0 10 20 30 40 50 60 70 80 90 100 110 120 130 140 150 160 170 180
0
445 432 399 325 216 107 38 8 1 0 0 0 0 0 0 0 0 0 0
""")
    for pos in cfg["lamps"]:
        led = lamp("Opal", "POINT", pos, 11, (1, .62, .32))
        led.shadow_soft_size = .036
        led.use_nodes = True
        ies = led.node_tree.nodes.new("ShaderNodeTexIES")
        ies.mode = "INTERNAL"
        ies.ies = profile
        ies.inputs["Strength"].default_value = .32
        led.node_tree.links.new(ies.outputs[0], led.node_tree.nodes.get("Emission").inputs["Strength"])
    for x, length, h in ((0, .71, 1.45), (1.525, .724, 1.45), (-1.6, .55, 1.645)):
        strip = lamp("Task", "AREA", (x, 1.225, h), 1.8, (1, .67, .39), (0, .23, -1))
        strip.shape = "RECTANGLE"
        strip.size, strip.size_y = length, .045
    fill = lamp("Bounce card", "AREA", (-1.05, -3.86, 2.14), 32, (1, .93, .84), (.15, 1, -.24))
    fill.size = 2.5
    scene.view_settings.exposure = .05
    scene.view_settings.look = "AgX - High Contrast"
    scene.cycles.max_bounces = 10
    scene.cycles.diffuse_bounces = 5


def optics(scene, camera, name):
    dof = camera.data.dof
    dof.use_dof = True
    dof.aperture_blades = 9
    dof.aperture_fstop = 7.1 if name == "room" else 5.6
    dof.focus_distance = dict(room=4.36, robot=1.88, table=.952, portrait=1.,
                              head_camera=2.56, external=1.43, wrist=.27)[name]
    print(name, "lens mm", camera.data.lens, "f/", dof.aperture_fstop, "focus", dof.focus_distance)
    # Warm-neutral white balance and cosine falloff in scene-linear space.
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    def node(kind):
        return tree.nodes.new("CompositorNode"+kind)
    mask = node("EllipseMask")
    mask.width = mask.height = 1.12
    mask.inputs["Value"].default_value = 1.
    blur = node("Blur")
    blur.filter_type = "GAUSS"
    blur.use_relative = True
    blur.factor_x = blur.factor_y = 34
    tree.links.new(mask.outputs[0], blur.inputs[0])
    ramp = node("ValToRGB")
    ramp.color_ramp.elements[0].color = (.815, .836, .88, 1)
    ramp.color_ramp.elements[1].color = (.974, 1, 1.06, 1)
    tree.links.new(blur.outputs[0], ramp.inputs[0])
    tint = node("MixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.
    tree.links.new(node("RLayers").outputs["Image"], tint.inputs[1])
    tree.links.new(ramp.outputs[0], tint.inputs[2])
    tree.links.new(tint.outputs[0], node("Composite").inputs[0])
