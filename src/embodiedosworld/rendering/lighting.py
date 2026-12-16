"""Cycles radiometry: sun irradiance, local watts, meters, full angular diameters.

Every emitter casts shadows. The workbench uses patio sun/sky, no lamps, and
one fixed -1 EV exposure chosen against its white arm and dark joints.
"""
from dataclasses import asdict, dataclass
import logging
import math


@dataclass(frozen=True)
class Light:
    kind: str
    power: float
    color: tuple
    position: tuple = (0., 0., 0.)
    direction: tuple = (0., 0., -1.)
    size: tuple = (0., 0.)
    angle: float = 0.
    ies: bool = False
    ies_strength: float = 0.

    @property
    def ies_scale(self):
        # Cycles LM-63: candela -> isotropic watts uses 4*pi / D65 efficacy (177.83 lm/W).
        return self.ies_strength * (4 * math.pi / 177.83)


@dataclass(frozen=True)
class Lighting:
    lights: tuple
    environment_image: str
    environment_strength: float
    exposure: float
    look: str = "AgX - Medium High Contrast"
    transform: str = "AgX"
    environment_clamp: float = 12.
    visible_background: bool = True


IES = """IESNA:LM-63-1995
[TEST] EOW recessed opal
TILT=NONE
1 800 1 19 1 1 2 0.09 0.09 0
1 1 9
0 10 20 30 40 50 60 70 80 90 100 110 120 130 140 150 160 170 180
0
445 432 399 325 216 107 38 8 1 0 0 0 0 0 0 0 0 0 0
"""

# The authored Type-C profile is rotationally symmetric; share its angular samples.
IES_SAMPLES = tuple(zip(map(float, IES.splitlines()[-3].split()),
                        map(float, IES.splitlines()[-1].split())))


def description(cfg):
    """The same exported scene facts drive Blender and the live adapters."""
    space, modeled = cfg.get("scene"), cfg.get("modeled", False)
    floor = cfg["floor"]
    lights = []
    def add(kind, power, color, position=(0., 0., 0.), direction=(0., 0., -1.), **kw):
        lights.append(Light(kind, power, tuple(color),
                            (position[0], position[1], position[2]+floor), tuple(direction), **kw))
    if modeled and not space:
        add("sun", 10., (1., .91, .69), (3, -2, 3), cfg["sun"], angle=math.radians(.535))
        for pos in cfg["lamps"]:
            add("point", 11., (1., .62, .32), pos, size=(.072, .072), ies=True, ies_strength=.32)
        for x, length, h in ((0, .71, 1.45), (1.525, .724, 1.45), (-1.6, .55, 1.645)):
            add("rectangle", 1.8, (1, .67, .39), (x, 1.225, h), (0, .23, -1), size=(length, .045))
        add("rectangle", 32., (1, .93, .84), (-1.05, -3.86, 2.14), (.15, 1, -.24), size=(2.5, 2.5))
        return Lighting(tuple(lights), cfg["park"], 1.35, .05, "AgX - High Contrast")
    add("sun", 4. if space else 5., (1., .92, .79) if space else (1., .89, .73),
        direction=cfg["sun"], angle=.012 if space else .028)
    for pos in cfg["lamps"]:
        add("disk", cfg["lumens"]/300. if space else 74.,
            (1., .84, .66) if space else (1., .84, .68), pos, size=(.37, .37))
    exposure = -1. if space == "workbench" else 0. if space in (None, "patio") else 1.65
    return Lighting(tuple(lights), cfg["park"], .85, exposure)


def scene_facts(model, *, environment_image=None):
    from .studio import PARK, SKY, STUDIO, SUN, LAMPS, modeled, real_room
    from ..scenes import environments
    space, kitchen = environments.layout(model), modeled(model)
    try:
        floor = float(model.geom("floor").pos[2])
    except KeyError:
        floor = 0.
    cfg = dict(floor=floor, sun=SUN, lamps=LAMPS, modeled=kitchen)
    if kitchen:
        from .patina import SUN, DOWNLIGHTS
        cfg.update(sun=SUN, lamps=DOWNLIGHTS)
    if space:
        cfg.update(scene=space, sun=environments.SUN, lamps=environments.lamps(space, model),
                   lumens=environments.LUMENS)
    elif not real_room(model):
        cfg.update(scene="workbench", sun=environments.SUN, lamps=())
    if environment_image is None:
        from ..blocks.store import fetch
        try:
            environment_image = PARK if PARK.is_file() else fetch(SKY)
        except ValueError as error:
            logging.getLogger(__name__).warning(
                "No picture of the sky, so an indoor one takes its place. %s", error)
            environment_image = STUDIO
    cfg["park"] = str(environment_image)
    return cfg


def build_lighting(model, data=None, *, environment_image=None):
    return description(scene_facts(model, environment_image=environment_image))


def apply_cycles(scene, cfg, make):
    """Create emitters while preserving the accepted room settings."""
    import bpy
    from mathutils import Vector
    rig = description(cfg)
    scene.world.use_nodes = True
    tree = scene.world.node_tree
    env = tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(rig.environment_image)
    clamp = tree.nodes.new("ShaderNodeVectorMath")
    clamp.operation = "MINIMUM"
    clamp.inputs[1].default_value = (rig.environment_clamp,)*3
    tree.links.new(env.outputs[0], clamp.inputs[0])
    tree.links.new(clamp.outputs[0], tree.nodes["Background"].inputs[0])
    tree.nodes["Background"].inputs[1].default_value = rig.environment_strength
    for i, source in enumerate(rig.lights):
        kind = dict(sun="SUN", disk="AREA", rectangle="AREA", point="POINT")[source.kind]
        name = "Sun" if source.kind == "sun" else f"Lamp {i}"
        ob = make(name, bpy.data.lights.new(name, kind))
        ob.location = source.position
        ob.rotation_euler = Vector(source.direction).to_track_quat("-Z", "Y").to_euler()
        lamp = ob.data
        lamp.energy, lamp.color, lamp.use_shadow = source.power, source.color, True
        if source.kind == "sun":
            lamp.angle = source.angle
        elif source.kind in ("disk", "rectangle"):
            lamp.shape = "DISK" if source.kind == "disk" else "RECTANGLE"
            lamp.size, lamp.size_y = source.size
        else:
            lamp.shadow_soft_size = source.size[0]/2
        if source.ies:
            profile = bpy.data.texts.new("opal.ies")
            profile.write(IES)
            lamp.use_nodes = True
            ies = lamp.node_tree.nodes.new("ShaderNodeTexIES")
            ies.mode, ies.ies = "INTERNAL", profile
            ies.inputs["Strength"].default_value = source.ies_strength
            lamp.node_tree.links.new(ies.outputs[0], lamp.node_tree.nodes.get("Emission").inputs["Strength"])
    scene.view_settings.exposure = rig.exposure
    scene.view_settings.view_transform, scene.view_settings.look = rig.transform, rig.look
    if cfg.get("modeled") and not cfg.get("scene"):
        scene.cycles.max_bounces, scene.cycles.diffuse_bounces = 10, 5
    return asdict(rig)
