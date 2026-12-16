"""Authoritative UsdLux scene lighting and separate display settings."""
import math
from pathlib import Path


IES = Path(__file__).with_name("opal.ies").read_text()

# The authored Type-C profile is rotationally symmetric; share its angular samples.
IES_SAMPLES = tuple(zip(map(float, IES.splitlines()[-3].split()),
                        map(float, IES.splitlines()[-1].split())))


def description(cfg):
    """The same exported scene facts drive Blender and the live adapters."""
    space, modeled = cfg.get("scene"), cfg.get("modeled", False)
    floor = cfg["floor"]
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux
    from .ovrtx_scene import light_transform, row_transform
    stage = Usd.Stage.CreateInMemory()
    world = UsdGeom.Xform.Define(stage, "/World")
    stage.SetDefaultPrim(world.GetPrim())
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    count = 0
    def add(kind, power, color, position=(0., 0., 0.), direction=(0., 0., -1.),
            size=(0., 0.), angle=0., ies=False, ies_strength=0.):
        nonlocal count
        schema = dict(sun=UsdLux.DistantLight, disk=UsdLux.DiskLight,
                      rectangle=UsdLux.RectLight, point=UsdLux.SphereLight)[kind]
        light = schema.Define(stage, f"/World/Light_{count}")
        count += 1
        light.CreateColorAttr(Gf.Vec3f(*color))
        light.CreateIntensityAttr(power / 177.83 if ies else power / math.pi)
        light.CreateNormalizeAttr(not ies)
        if ies:
            light.CreateExposureAttr(math.log2(ies_strength))
        UsdLux.ShadowAPI.Apply(light.GetPrim()).CreateShadowEnableAttr(True)
        if kind == "sun":
            light.CreateAngleAttr(math.degrees(angle))
        elif kind == "rectangle":
            light.CreateWidthAttr(size[0])
            light.CreateHeightAttr(size[1])
        else:
            light.CreateRadiusAttr(size[0] / 2)
        shaping = UsdLux.ShapingAPI.Apply(light.GetPrim())
        if ies:
            shaping.CreateShapingIesFileAttr(Sdf.AssetPath(str(Path(__file__).with_name("opal.ies"))))
            shaping.CreateShapingIesNormalizeAttr(False)
        position = (position[0], position[1], position[2] + floor)
        matrix = light_transform(position, direction)
        # Retain the authored direction magnitude along local Z. Planar emitters
        # occupy XY, so this does not change their emitting area or dimensions.
        matrix[2, :3] = [-v for v in direction]
        UsdGeom.Xformable(light).AddTransformOp().Set(Gf.Matrix4d(matrix.tolist()))
    def environment(strength):
        dome = UsdLux.DomeLight.Define(stage, "/World/Environment")
        dome.CreateIntensityAttr(strength)
        dome.CreateTextureFileAttr(Sdf.AssetPath(cfg["park"]))
        dome.CreateTextureFormatAttr("latlong")
        UsdLux.ShadowAPI.Apply(dome.GetPrim()).CreateShadowEnableAttr(True)
        UsdGeom.Xformable(dome).AddTransformOp().Set(Gf.Matrix4d(row_transform(
            [0, 0, 0], [[-1, 0, 0], [0, -1, 0], [0, 0, 1]]).tolist()))
        return stage
    if modeled and not space:
        add("sun", 10., (1., .91, .69), (3, -2, 3), cfg["sun"], angle=math.radians(.535))
        for pos in cfg["lamps"]:
            add("point", 11., (1., .62, .32), pos, size=(.072, .072), ies=True, ies_strength=.32)
        for x, length, h in ((0, .71, 1.45), (1.525, .724, 1.45), (-1.6, .55, 1.645)):
            add("rectangle", 1.8, (1, .67, .39), (x, 1.225, h), (0, .23, -1), size=(length, .045))
        add("rectangle", 32., (1, .93, .84), (-1.05, -3.86, 2.14), (.15, 1, -.24), size=(2.5, 2.5))
        return environment(1.35)
    add("sun", 4. if space else 5., (1., .92, .79) if space else (1., .89, .73),
        direction=cfg["sun"], angle=.012 if space else .028)
    for pos in cfg["lamps"]:
        add("disk", cfg["lumens"]/300. if space else 74.,
            (1., .84, .66) if space else (1., .84, .68), pos, size=(.37, .37))
    return environment(.85)


def scene_facts(model, *, environment_image=None):
    from .studio import SUN, LAMPS, modeled, real_room, sky_picture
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
    cfg["park"] = str(environment_image or sky_picture())
    return cfg


def build_lighting(model, data=None, *, environment_image=None):
    return description(scene_facts(model, environment_image=environment_image))



def display_settings(cfg):
    space = cfg.get("scene")
    kitchen = cfg.get("modeled", False) and not space
    return dict(exposure=.05 if kitchen else -1. if space == "workbench" else
                0. if space in (None, "patio") else 1.65,
                look="AgX - High Contrast" if kitchen else "AgX - Medium High Contrast",
                transform="AgX", environment_clamp=12., visible_background=True,
                **({"max_bounces": 10, "diffuse_bounces": 5} if kitchen else {}))


def build_display_settings(model):
    return display_settings(scene_facts(model, environment_image="."))


def lights(stage):
    """Serialize standard UsdLux attributes for runtimes without OpenUSD."""
    from pxr import Sdf, UsdGeom, UsdLux
    def value(v):
        if isinstance(v, Sdf.AssetPath):
            return v.resolvedPath or v.path
        if isinstance(v, (str, bool, int, float)) or v is None:
            return v
        return [value(x) for x in v]
    result = []
    for prim in stage.Traverse():
        if not prim.HasAPI(UsdLux.LightAPI):
            continue
        attrs = {a.GetName(): value(a.Get()) for a in prim.GetAttributes()
                 if a.GetName().startswith("inputs:") and a.Get() is not None}
        attrs.update(type=prim.GetTypeName(), path=str(prim.GetPath()))
        attrs["xformOp:transform"] = value(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0))
        result.append(attrs)
    return result


def apply_cycles(scene, sources, settings, make):
    """Map serialized standard UsdLux fields to Cycles emitters."""
    import bpy
    from mathutils import Vector
    for i, source in enumerate(sources):
        kind = source["type"]
        power = source.get("inputs:intensity", 1.) * 2**source.get("inputs:exposure", 0.)
        if kind == "DomeLight":
            scene.world.use_nodes = True
            tree = scene.world.node_tree
            env = tree.nodes.new("ShaderNodeTexEnvironment")
            env.image = bpy.data.images.load(source["inputs:texture:file"])
            clamp = tree.nodes.new("ShaderNodeVectorMath")
            clamp.operation = "MINIMUM"
            clamp.inputs[1].default_value = (settings["environment_clamp"],)*3
            tree.links.new(env.outputs[0], clamp.inputs[0])
            tree.links.new(clamp.outputs[0], tree.nodes["Background"].inputs[0])
            tree.nodes["Background"].inputs[1].default_value = power
            continue
        name = "Sun" if kind == "DistantLight" else f"Lamp {i}"
        light_type = dict(DistantLight="SUN", DiskLight="AREA", RectLight="AREA", SphereLight="POINT")[kind]
        cone = source.get("inputs:shaping:cone:angle", 90.)
        if cone < 90. and kind == "SphereLight":
            light_type = "SPOT"
        ob = make(name, bpy.data.lights.new(name, light_type))
        matrix = source["xformOp:transform"]
        ob.location = matrix[3][:3]
        ob.rotation_euler = Vector([-v for v in matrix[2][:3]]).to_track_quat("-Z", "Y").to_euler()
        lamp = ob.data
        lamp.energy, lamp.color = power * math.pi, source.get("inputs:color", (1., 1., 1.))
        lamp.use_shadow = source.get("inputs:shadow:enable", True)
        if kind == "DistantLight":
            lamp.angle = math.radians(source["inputs:angle"])
        elif kind in ("DiskLight", "RectLight"):
            lamp.shape = "DISK" if kind == "DiskLight" else "RECTANGLE"
            lamp.size = 2*source["inputs:radius"] if kind == "DiskLight" else source["inputs:width"]
            lamp.size_y = lamp.size if kind == "DiskLight" else source["inputs:height"]
        else:
            lamp.shadow_soft_size = source["inputs:radius"]
        if light_type == "SPOT":
            lamp.spot_size = math.radians(2*cone)
            lamp.spot_blend = source.get("inputs:shaping:cone:softness", 0.)
        if source.get("inputs:shaping:ies:file"):
            lamp.energy = source["inputs:intensity"] * 177.83
            lamp.use_nodes = True
            ies = lamp.node_tree.nodes.new("ShaderNodeTexIES")
            profile = bpy.data.texts.new("opal.ies")
            profile.write(Path(source["inputs:shaping:ies:file"]).read_text())
            ies.mode, ies.ies = "INTERNAL", profile
            ies.inputs["Strength"].default_value = 2**source.get("inputs:exposure", 0.)
            lamp.node_tree.links.new(ies.outputs[0], lamp.node_tree.nodes.get("Emission").inputs["Strength"])
    scene.view_settings.exposure = settings["exposure"]
    scene.view_settings.view_transform = settings["transform"]
    scene.view_settings.look = settings["look"]
    for key in ("max_bounces", "diffuse_bounces"):
        if key in settings:
            setattr(scene.cycles, key, settings[key])
