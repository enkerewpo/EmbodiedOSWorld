"""Blender 4.0.2 fabrication, luminaire and lens setup for the modeled kitchen."""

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
