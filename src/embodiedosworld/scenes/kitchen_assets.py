"""RoboCasa365 sparse asset adapter. Sources and modifications in docs/kitchen-assets.md."""
import os
from pathlib import Path
from xml.etree import ElementTree

import mujoco as mj
import numpy as np

_G = mj.mjtGeom
_HIDDEN = dict(group=3, rgba=[0]*4)


def root():
    return Path(os.getenv("EMBODIEDOSWORLD_KITCHEN", Path(__file__).resolve().parents[3] /
                          "third_party/kitchen")).resolve()


def texture(spec, name, file, repeat=None):
    spec.add_texture(name=name, type=mj.mjtTexture.mjTEXTURE_2D, file=str(file))
    if repeat is not None:
        mat = spec.add_material(name=name, texuniform=True, texrepeat=repeat)
        mat.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = name


def _visuals(spec, body, path, scale, pos=(0, 0, 0), quat=(1, 0, 0, 0), tint=None):
    """Copy only the textured visual layer. Each fixture atlas is shared by its parts."""
    xml = ElementTree.parse(path / "model.xml")
    prefix = body.name + "_"
    textures = {}
    for tex in xml.findall("asset/texture"):
        file = path / tex.get("file")
        if file not in textures:
            textures[file] = prefix + file.stem
            texture(spec, textures[file], file)
    for m in xml.findall("asset/material"):
        rgba = np.fromstring(m.get("rgba", "1 1 1 1"), sep=" ")
        if tint is not None:
            rgba = tint(m.get("name"), rgba)
        mat = spec.add_material(name=prefix+m.get("name"), rgba=rgba,
                                specular=min(.55, float(m.get("specular", .3))),
                                shininess=min(.8, float(m.get("shininess", .35))))
        if m.get("texture"):
            tex = xml.find(f"asset/texture[@name='{m.get('texture')}']")
            mat.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = textures[path / tex.get("file")]
    for mesh in xml.findall("asset/mesh"):
        if mesh.get("file").startswith("visual"):
            spec.add_mesh(name=prefix+mesh.get("name"), file=str(path / mesh.get("file")),
                          scale=scale)
    obj = xml.find(".//body[@name='object']")

    def add_part(target, node):
        for geom in node.findall("geom[@material]"):
            target.add_geom(type=_G.mjGEOM_MESH, meshname=prefix+geom.get("mesh"),
                            material=prefix+geom.get("material"), pos=pos, quat=quat,
                            group=1, contype=0, conaffinity=0, mass=0)
    return obj, add_part


# Source asset, interior radius, height, raw mesh half-width and half-height.
_VESSELS = {
    "glass": ("lightwheel/glass_cup/GlassCup023", .026, .082, .033803, .07357),
    "cup": ("objaverse/cup/cup_5", .026, .082, .5, .5),
    "mug": ("objaverse/mug/mug_13", .028, .075, .35742, .41489),
    "bowl": ("objaverse/bowl/bowl_7", .088, .055, .5, .16548),
    "bottle": ("objaverse/water_bottle/water_bottle_10", .028, .185, .17092, .5),
    "bottle2": ("objaverse/water_bottle/water_bottle_1", .028, .165, .18329, .5),
}


def add_object(spec, kind, name, pos):
    """Add a free vessel to a built-in kitchen."""
    body = spec.worldbody.add_body(name=name, pos=pos)
    body.add_freejoint()
    # The second cup of the kitchens is teal.
    return vessel(spec, body, kind, (.08, .42, .51) if name == "cup2" else None)


def vessel(spec, body, kind, color=None):
    """Shape a body as a cup, mug, glass, bowl or bottle. It stands on its origin."""
    path, radius, height, half_width, half_height = _VESSELS[kind]
    name = body.name
    if not (root()/path).is_dir():
        raise FileNotFoundError(f"The model of the {kind} is missing. Run scripts/fetch_kitchen.py --real")
    outer = radius + .004
    scale = outer / half_width
    offset = [0, 0, height/2]
    rotation = [1, 0, 0, 0]
    if kind == "mug":
        # Handle lies along +X in OBJ coordinates. Align the cylinder with the grasp axis.
        rotation = [1, 0, 0, -1]
        offset[1] = -.14258*scale
    if kind == "bottle":
        offset[1] = .03707*scale

    def tint(material, rgba):
        if kind == "glass":
            return [.68, .90, .98, .32]
        if color is not None and material.startswith("Paint"):
            return [*color, 1]
        return rgba

    obj, visual = _visuals(spec, body, root()/path, [scale, scale, height/(2*half_height)],
                           offset, rotation, tint)
    visual(body, obj)
    contact = dict(solref=[.004, 1], solimp=[.95, .99, .001, .5, 2], **_HIDDEN)
    if kind.startswith("bottle"):
        # Sealed bottles retain their complete native decomposition.
        parts = obj.findall("geom[@class='collision']")
        xml = ElementTree.parse(root()/path/"model.xml")
        for part in parts:
            mesh = xml.find(f"asset/mesh[@name='{part.get('mesh')}']")
            key = name + "_" + mesh.get("name")
            spec.add_mesh(name=key, file=str(root()/path/mesh.get("file")),
                          scale=[scale, scale, height/(2*half_height)])
            body.add_geom(type=_G.mjGEOM_MESH, meshname=key, pos=offset,
                          mass=.096/len(parts), **contact)
        return body

    # Fit annular hulls to the source OBJ profiles instead of treating the entire
    # hollow vessel as a convex solid. The flat foot is shared by all sectors.
    inner0, inner1 = radius, radius
    foot = outer
    if kind == "bowl":
        foot, inner0, inner1 = .064, .058, .075
    elif kind == "glass":
        inner0, inner1 = .0265, .0255
    body.add_geom(type=_G.mjGEOM_CYLINDER, size=[foot, .003, 0], pos=[0, 0, .003],
                  mass=.03, **contact)
    vertices = [[r, sign*r*np.tan(np.pi/16), z]
                for z, radii in ((.006, (inner0, foot)), (height, (inner1, outer)))
                for r in radii for sign in (-1, 1)]
    spec.add_mesh(name=name+"_wall", uservert=np.ravel(vertices))
    # Engage the glass contact before the soft pad compresses. Keep this
    # allowance off the foot so the glass still rests flush on the countertop.
    margin = .00045 if kind == "glass" else 0.
    for t in np.arange(16)*np.pi/8:
        body.add_geom(type=_G.mjGEOM_MESH, meshname=name+"_wall",
                      quat=[np.cos(t/2), 0, 0, np.sin(t/2)], mass=.003, margin=margin, **contact)
    if kind == "mug":
        for y, z, dy, dz in ((-.044, .0375, .004, .021), (-.037, .057, .007, .004),
                             (-.037, .018, .007, .004)):
            body.add_geom(type=_G.mjGEOM_BOX, pos=[0, y, z], size=[.005, dy, dz],
                          mass=.002, **contact)
    body.add_site(name=name+"_inside", type=_G.mjGEOM_CYLINDER, rgba=[0]*4,
                  pos=[0, 0, (height+.006)/2], size=[max(inner0, inner1), (height-.006)/2, 0])
    return body


def appliance(spec, name, path, pos, scale=1.):
    """Preserve the source model's mesh, convex colliders and selected armatures."""
    body = spec.worldbody.add_body(name=name, pos=pos)
    obj, visual = _visuals(spec, body, root()/"fixtures"/path, [scale]*3)
    # All four assets express part vertices in the appliance frame. Unactuated
    # parts without a public joint (e.g. the turntable) are welded in place.
    moving = {"fridge_door": "fridge_door", "freezer0": "freezer",
              "door": name+"_door", "spout": "sink_spout"}

    def copy(target, node):
        visual(target, node)
        for geom in node.findall("geom[@class='collision']"):
            size = np.zeros(3)
            dims = np.fromstring(geom.get("size"), sep=" ")
            size[:len(dims)] = scale*dims
            kind = _G.mjGEOM_BOX if geom.get("type") == "box" else _G.mjGEOM_CYLINDER
            shape = dict(type=kind, size=size)
            if name == "sink" and kind == _G.mjGEOM_BOX:
                # Convert native basin panels to hulls without changing their transforms.
                key = f"sink_panel_{len(spec.meshes)}"
                vertices = [[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
                spec.add_mesh(name=key, uservert=np.ravel(vertices).astype(float), scale=size)
                shape = dict(type=_G.mjGEOM_MESH, meshname=key)
            target.add_geom(**shape, density=180,
                            pos=scale*np.fromstring(geom.get("pos"), sep=" "),
                            quat=np.fromstring(geom.get("quat"), sep=" "), **_HIDDEN)
        for part in node.findall("body"):
            child = target
            if part.get("name") in moving:
                label = moving[part.get("name")]
                child = target.add_body(name=label)
                joint = part.find("joint")
                slide = joint.get("type") == "slide"
                limits = np.fromstring(joint.get("range"), sep=" ")
                axis = np.fromstring(joint.get("axis"), sep=" ")
                if limits[1] == 0:
                    limits, axis = -limits[::-1], -axis
                if slide:
                    limits *= scale
                elif spec.compiler.degree:
                    limits = np.degrees(limits)
                child.add_joint(name=label, limited=True, axis=axis, range=limits,
                                type=mj.mjtJoint.mjJNT_SLIDE if slide else mj.mjtJoint.mjJNT_HINGE,
                                pos=scale*np.fromstring(joint.get("pos"), sep=" "),
                                damping=2., frictionloss=1., armature=.01)
            copy(child, part)
    copy(body, obj)
    region = {"fridge": "reg_fridge_shelf0", "sink": "reg_basin",
              "stove": "reg_int", "microwave": "reg_int"}[name]
    site = obj.find(f".//geom[@name='{region}']")
    body.add_site(name=name+"_inside", type=_G.mjGEOM_BOX, rgba=[0]*4,
                  pos=scale*np.fromstring(site.get("pos"), sep=" "),
                  size=scale*np.fromstring(site.get("size"), sep=" "))
    return body
