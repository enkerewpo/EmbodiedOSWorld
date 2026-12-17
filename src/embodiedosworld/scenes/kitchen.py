"""Compose a kitchen from RoboCasa365 fixtures and local MJCF primitives.

See docs/kitchen.md for asset credits, modifications and joint conventions.
"""
from xml.etree import ElementTree

import mujoco as mj
import numpy as np

from .kitchen_assets import add_object, appliance, root as _asset_root, texture

_G = mj.mjtGeom
_PAINT = [.24, .39, .39, 1]
_TRIM = [.30, .48, .47, 1]
_STEEL = [.68, .72, .76, 1]
_BRASS = [.82, .59, .32, 1]
_INNER = [.81, .81, .74, 1]


def _fixture(root, path):
    return ElementTree.parse(root / path).find(".//body[@name='object']")


def _vec(node, key):
    return np.fromstring(node.attrib[key], sep=" ")


def _box(body, pos, size, color, **kwargs):
    return body.add_geom(type=_G.mjGEOM_BOX, pos=pos, size=size, rgba=color,
                         density=350, **kwargs)


def _inside(body, pos, size):
    body.add_site(name=body.name + "_inside", type=_G.mjGEOM_BOX, pos=pos, size=size,
                  rgba=[0]*4)


def _case(body, fixture, scale, color, offset=(0, 0, 0)):
    for geom in fixture.findall("geom[@class='cab']"):
        _box(body, _vec(geom, "pos") * scale + offset, _vec(geom, "size") * scale, color)


def _handle(body, template, x, y, z=0, horizontal=False):
    # The three cylinders share a local frame. Turning it also turns both supports.
    frame = body.add_frame(pos=[x, y, z], quat=[1, 0, int(horizontal), 0])
    for geom in template.findall("geom"):
        radius, half_length = _vec(geom, "size")
        quat = _vec(geom, "quat") if "quat" in geom.attrib else [1, 0, 0, 0]
        bar = body.add_geom(type=_G.mjGEOM_CYLINDER, pos=_vec(geom, "pos") * .75,
                            size=[radius*.75, half_length*.75, 0], quat=quat,
                            rgba=_BRASS, density=700)
        bar.set_frame(frame)


def _hinge(body, name, pos, axis, limit, damping, degree):
    door = body.add_body(name=name, pos=pos)
    door.add_joint(name=name, type=mj.mjtJoint.mjJNT_HINGE, axis=axis,
                   limited=True, range=[0, np.degrees(limit) if degree else limit],
                   damping=damping, frictionloss=.08)
    return door


def _cabinet(world, floor, fixture, shaker, handle, degree):
    cabinet = world.add_body(name="cabinet", pos=[0, 1.16, floor+.49])
    _case(cabinet, fixture, np.ones(3), _PAINT)
    _inside(cabinet, [0, -.02, 0], [.36, .28, .26])
    for side in ("left", "right"):
        template = fixture.find(f"body[@name='hinge{side}door']")
        joint = template.find("joint")
        limits = _vec(joint, "range")
        sign = np.sign(limits.sum())
        # Put the pivot in front of the trim to clear the neighboring drawers.
        pivot = _vec(template, "pos") - [0, .035, 0]
        door = _hinge(cabinet, f"cabinet_{side}", pivot,
                      sign * _vec(joint, "axis"), np.ptp(limits),
                      float(joint.attrib["damping"]), degree)
        # The panel template lies in XY. Stand it upright, center the trims
        # on its face and leave clearance at the frame and opposite leaf.
        panel = shaker.find("geom[@name='door']")
        center = _vec(panel, "pos")
        center[0] = sign * center[0]
        center[1] += .035
        size = _vec(panel, "size")[[0, 2, 1]] * [.958, .85, .985]
        _box(door, center, size, _PAINT)
        for trim in shaker.findall("body/geom"):
            pos = center + _vec(trim, "pos") * [.958, 1, .985]
            pos[1] -= size[1] + .005
            _box(door, pos, _vec(trim, "size")[[0, 2, 1]] * [.958, 1, .985], _TRIM)
        _handle(door, handle, -sign*.32, -.010)


def _drawers(world, floor, fixture, handle, travel=.42):
    inner = fixture.find("body[@name='inner_box']")
    slide = inner.find("joint")
    for name, z in (("drawer_top", .64), ("drawer_bottom", .34)):
        case = world.add_body(name=name+"_case", pos=[.62, 1.16, floor+z])
        _case(case, fixture, [1, 1, .5], _PAINT)
        drawer = case.add_body(name=name)
        drawer.add_joint(name=name, type=mj.mjtJoint.mjJNT_SLIDE,
                         axis=-_vec(slide, "axis"), range=[0, travel], limited=True,
                         damping=float(slide.attrib["damping"]), frictionloss=.5)
        _case(drawer, inner, [.8, .84, .41], _INNER, [0, -.051, 0])
        _inside(drawer, [0, -.0678, 0], [.144, .2352, .1066])
        _box(drawer, [0, -.323, 0], [.216, .02, .145], _TRIM)
        _handle(drawer, handle, 0, -.365, horizontal=True)


def _fridge(world, floor, handle, degree):
    fridge = world.add_body(name="fridge", pos=[-.815, 1.16, floor+.94])
    for sign in (-1, 1):
        _box(fridge, [sign*.367, 0, 0], [.023, .34, .94], _STEEL)
        _box(fridge, [0, 0, sign*.91], [.344, .34, .03], _STEEL)
    _box(fridge, [0, .32, 0], [.344, .02, .88], _INNER)
    for h in (-.45, .05, .50):
        _box(fridge, [0, 0, h], [.344, .29, .012], _INNER)
    _inside(fridge, [0, -.02, 0], [.344, .32, .88])
    door = _hinge(fridge, "fridge_door", [-.39, -.38, 0], [0, 0, -1],
                  1.65, 3, degree)
    _box(door, [.39, 0, 0], [.389, .034, .93], _STEEL)
    _box(door, [.39, -.035, -.87], [.36, .002, .025], [.31, .35, .38, 1])
    _handle(door, handle, .71, -.056, .15)


def _counter(spec, floor, marble, real=False):
    spec.add_texture(type=mj.mjtTexture.mjTEXTURE_2D, name="marble", file=str(marble))
    material = spec.add_material(name="countertop", texuniform=True, texrepeat=[3, 3])
    material.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = "marble"
    counter = spec.worldbody.add_body(name="counter", pos=[.64, 1.16, floor+.83])
    _box(counter, [0, .024, -.735], [1.035, .274, .095], _PAINT)
    _box(counter, [.62, 0, -.51], [.42, .30, .17], _PAINT)
    _box(counter, [.62, -.32, -.34], [.42, .02, .30], _PAINT)
    _box(counter, [1.02, 0, -.19], [.02, .30, .15], _PAINT)
    _box(counter, [.62, -.35, -.34], [.37, .01, .25], _TRIM)
    # Leave the basin open through the slab, including its physical walls.
    w0, d0 = (.234, .250) if real else (.27, .22)
    left, right = .62-w0, .62+w0
    for x, y, w, d in (((left-1.04)/2, 0, (left+1.04)/2, .355),
                       ((right+1.04)/2, 0, (1.04-right)/2, .355),
                       (.62, -(.355+d0)/2, w0, (.355-d0)/2),
                       (.62, (.355+d0)/2, w0, (.355-d0)/2)):
        _box(counter, [x, y, -.02], [w, d, .02], [1]*4, material="countertop")
    if real:
        return
    sink = counter.add_body(name="sink", pos=[.62, 0, 0])
    _box(sink, [0, 0, -.19], [.27, .22, .01], _STEEL)
    for sign in (-1, 1):
        _box(sink, [sign*.26, 0, -.09], [.01, .22, .09], _STEEL)
        _box(sink, [0, sign*.21, -.09], [.25, .01, .09], _STEEL)
    _inside(sink, [0, 0, -.09], [.25, .2, .09])
    for a, b in (([0, .27, 0], [0, .27, .28]), ([0, .27, .28], [0, .02, .28]),
                 ([0, .02, .28], [0, .02, .22])):
        sink.add_geom(type=_G.mjGEOM_CAPSULE, fromto=[*a, *b], size=[.019, 0, 0],
                      rgba=_STEEL)


def _legacy_bottle(world, origin):
    bottle = world.add_body(name="bottle", pos=np.asarray(origin)+[.17, .075, .001])
    bottle.add_freejoint()
    for height, radius, half_length, color in (
        (.069, .032, .069, _PAINT), (.151, .018, .013, _PAINT),
        (.174, .019, .01, _BRASS)
    ):
        bottle.add_geom(type=_G.mjGEOM_CYLINDER, pos=[0, 0, height],
                        size=[radius, half_length, 0], rgba=color, density=400)


def add(spec, origin):
    """Add the kitchen to a tabletop MjSpec before compilation."""
    root = _asset_root()
    marble = root / "counters/counter_with_opening/visuals/marble.png"
    try:
        handle = _fixture(root, "handles/bar_handle.xml")
        cabinet = _fixture(root, "cabinets/cabinet_hinge.xml")
        shaker = _fixture(root, "cabinets/cabinet_panels/shaker.xml")
        drawer = _fixture(root, "cabinets/drawer.xml")
        if not marble.is_file():
            raise FileNotFoundError(marble)
    except FileNotFoundError as exc:
        raise FileNotFoundError(
            "Missing kitchen assets. Run eosworld run -m embodiedosworld.downloads.fetch_kitchen") from exc
    world = spec.worldbody
    floor = spec.geom("floor").pos[2]
    # Bound the rendered grid so that the wide view does not clip a giant
    # triangle on software renderers. Plane collisions remain infinite.
    spec.geom("floor").size = [4, 4, .15]
    _cabinet(world, floor, cabinet, shaker, handle, spec.compiler.degree)
    _drawers(world, floor, drawer, handle)
    _fridge(world, floor, handle, spec.compiler.degree)
    _counter(spec, floor, marble)
    _legacy_bottle(world, origin)
    towel = world.make_flex(name="towel", type="grid", dim=2, count=[4, 3, 1],
                            spacing=[.063]*3, radius=.004, mass=.06, equality=1,
                            pos=[0, 1, floor+.84])
    towel.rgba = [.86, .42, .22, 1]
    _box(world, [0, 1.57, floor+1.5], [4, .045, 1.5], [.81, .79, .73, 1])
    _box(world, [.64, 1.49, floor+1.035], [1.04, .028, .205], [.67, .75, .75, 1])
    world.add_light(type=mj.mjtLightType.mjLIGHT_DIRECTIONAL, dir=[-.3, .8, -.8],
                    ambient=[.10]*3, diffuse=[.43]*3, specular=[.10]*3, castshadow=False)
    world.add_camera(name="kitchen", pos=[1.45, -2.39, 1.63],
                     xyaxes=[1, .395, 0, -.395*.33, .33, 1.156], fovy=46)


def add_real(spec, origin, *, modeled=False, legacy_objects=False):
    """Build a textured kitchen with RoboCasa365 appliances and free vessels."""
    floor = spec.geom("floor").pos[2]
    try:
        if modeled:
            from . import joinery
            joinery.build(spec, floor)
            if legacy_objects:
                _legacy_bottle(spec.worldbody, origin)
                return
        else:
            _room(spec, floor)
        for name, x, y in (("glass", 0, 0), ("cup", -.12, 0), ("cup2", -.12, -.16),
                           ("mug", 0, -.16), ("bowl", .02, .235)):
            add_object(spec, "cup" if name == "cup2" else name, name,
                       np.asarray(origin)+[x, y, 0])
        for name, x in (("bottle", .39), ("bottle2", .51)):
            add_object(spec, name, name, [x, 1.24, floor+(.901 if modeled else .831)])
    except FileNotFoundError as exc:
        raise FileNotFoundError("Run eosworld run -m embodiedosworld.downloads.fetch_kitchen --real") from exc


def _room(spec, floor):
    root = _asset_root()
    world = spec.worldbody
    handle = _fixture(root, "handles/bar_handle.xml")
    cabinet = _fixture(root, "cabinets/cabinet_hinge.xml")
    shaker = _fixture(root, "cabinets/cabinet_panels/shaker.xml")
    drawer = _fixture(root, "cabinets/drawer.xml")
    _cabinet(world, floor, cabinet, shaker, handle, spec.compiler.degree)
    # Leave a gap between extended handles and the elevated tabletop.
    _drawers(world, floor, drawer, handle, travel=.39)
    _counter(spec, floor, root / "counters/counter_with_opening/visuals/marble.png", real=True)
    appliance(spec, "fridge", "fridges/Refrigerator032", [-.82, 1.10, floor+.909])
    appliance(spec, "stove", "stoves/Stove069", [-1.62, 1.14, floor+.465], .91)
    appliance(spec, "sink", "sinks/Sink002", [1.26, 1.16, floor+.892])
    appliance(spec, "microwave", "microwaves/Microwave040", [.46, 1.213, floor+1.51])
    texture(spec, "oak", root / "textures/wood/wood_grain_1.png", [1.4, 1.4])
    texture(spec, "planks", root / "textures/wood/wood_planks_wall.png", [.55, .55])
    texture(spec, "tile", root / "textures/tiles/white_square_tiles.png", [.85, .85])
    spec.geom("floor").size = [5, 5, .15]
    spec.geom("floor").rgba = [0]*4
    _box(world, [0, -1.5, floor-.026], [4, 3.1, .026], [1]*4,
         material="planks", contype=0, conaffinity=0)
    _box(world, [0, -1.5, floor+3.03], [4, 3.1, .03], [.96, .95, .90, 1])
    for side in (-1, 1):
        _box(world, [side*3.1, -1.5, floor+1.5], [.045, 3.1, 1.5], [.83, .86, .84, 1])
        _box(world, [side*3.05, -1.5, floor+.055], [.01, 3.1, .055], [.94, .93, .9, 1])
    spec.geom("table").material = "oak"
    spec.geom("table").rgba = [1]*4
    _box(world, [0, 1.57, floor+1.5], [4, .045, 1.5], [.88, .85, .79, 1])
    _box(world, [.64, 1.49, floor+1.08], [1.04, .028, .25], [1]*4, material="tile")
    _box(world, [.46, 1.215, floor+1.33], [.36, .26, .018], [1]*4, material="oak")
    for x, width in ((-.155, .24), (1.25, .425)):
        _box(world, [x, 1.305, floor+1.64], [width, .21, .34], _PAINT)
        for side in (-1, 1):
            panel = x+side*width/2
            _box(world, [panel, 1.08, floor+1.64], [width/2-.003, .015, .337],
                 [1]*4, material="oak")
            _handle(world, handle, x+side*.042, 1.043, floor+1.50)
    world.add_light(type=mj.mjtLightType.mjLIGHT_DIRECTIONAL, dir=[-.3, .8, -.8],
                    ambient=[.10]*3, diffuse=[.43]*3, specular=[.10]*3, castshadow=False)
    world.add_camera(name="kitchen", pos=[1.26, -3.04, floor+2.06],
                     xyaxes=[1, .30, 0, -.30*.34, .34, 1.09], fovy=44)
