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
    if "daylight" in cfg:
        daylight = cfg["daylight"]
        add("sun", daylight["sun_power"], daylight["sun_color"],
            direction=daylight["sun"], angle=math.radians(.535))
        environment(1.)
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
    from ..scenes.light import get
    control = get(model)
    if control is not None and control.state is not None:
        cfg["daylight"] = control.environment
        cfg["park"] = control.environment["sky_file"]
    else:
        cfg["park"] = str(environment_image or sky_picture())
    return cfg


def build_lighting(model, data=None, *, environment_image=None):
    cfg = scene_facts(model, environment_image=environment_image)
    stage = description(cfg)
    if 'daylight' in cfg and data is not None:
        update_lamps(stage, model, data, lamp_records(model), cfg['daylight'])
    return stage



def display_settings(cfg):
    if "daylight" in cfg:
        return dict(exposure=cfg["daylight"]["exposure"], look="AgX - Medium High Contrast",
                    transform="AgX", environment_clamp=100000., visible_background=True,
                    metering=True, midtone_meter=True, max_gain=13.,
                    white_balance=[1., 1., 1.],
                    night=cfg["daylight"]["elevation"] < 0,
                    bloom=cfg["daylight"]["elevation"] < 0 and cfg["daylight"]["lamps"])
    space = cfg.get("scene")
    kitchen = cfg.get("modeled", False) and not space
    return dict(exposure=.05 if kitchen else -1. if space == "workbench" else
                0. if space in (None, "patio") else 1.65,
                look="AgX - High Contrast" if kitchen else "AgX - Medium High Contrast",
                transform="AgX", environment_clamp=12., visible_background=True,
                **({"max_bounces": 10, "diffuse_bounces": 5} if kitchen else {}))


def build_display_settings(model, data=None):
    cfg = scene_facts(model, environment_image=".")
    settings = display_settings(cfg)
    if "daylight" in cfg:
        import numpy as np
        from pxr import UsdLux
        daylight = cfg["daylight"]
        colors, weights = [], []
        for lamp in lamp_records(model):
            joint = lamp.get("joint")
            on = (data.qpos[model.joint(joint).qposadr[0]] > 0
                  if joint and data is not None else daylight["lamps"])
            if on:
                colors.append(UsdLux.BlackbodyTemperatureAsRgb(lamp["kelvin"]))
                weights.append(lamp["lumens"])
        if weights:
            white = np.average(colors, axis=0, weights=weights)
            white /= white @ [.2126, .7152, .0722]
            # Partial adaptation retains warmth; daylight dominates above 1000 lx.
            adaptation = .6/(1+daylight["illuminance"]/1000.)
            settings["white_balance"] = (white**-adaptation).tolist()
    return settings


def lights(stage):
    """Serialize standard UsdLux attributes for runtimes without OpenUSD."""
    from pxr import Sdf, UsdGeom, UsdLux
    import numpy as np
    def value(v):
        if type(v) in (str, bool, int, float) or v is None:
            return v
        if type(v) is Sdf.AssetPath:
            return v.resolvedPath or v.path
        # Gf matrices/vectors expose a contiguous numeric buffer; Python
        # iteration creates expensive USD wrappers for every matrix row.
        return np.asarray(v).tolist()
    result = []
    root = stage.GetPrimAtPath("/World")
    cache = UsdLux.ListAPI(root) if root else None
    prims = (map(stage.GetPrimAtPath, cache.GetLightListRel().GetTargets())
             if cache and cache.GetLightListCacheBehaviorAttr().Get() == "consumeAndHalt"
             else stage.Traverse())
    for prim in prims:
        if not prim.HasAPI(UsdLux.LightAPI):
            continue
        attrs = {}
        for attr in prim.GetAttributes():
            name = attr.GetName()
            if name.startswith("inputs:"):
                raw = attr.Get()
                if raw is not None:
                    attrs[name] = value(raw)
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


def lamp_records(model):
    """Read block emitters without coupling renderers to block behavior."""
    import json
    import mujoco as mj
    records = []
    for i in range(model.ntext):
        if (mj.mj_id2name(model, mj.mjtObj.mjOBJ_TEXT, i) or '').startswith('eow:lamp:'):
            start, size = model.text_adr[i], model.text_size[i]
            records.append(json.loads(model.text_data[start:start + size - 1]))
    # Room sites and legacy built-in fixtures use the same physical emitter path.
    cfg = scene_facts(model, environment_image='.')
    import numpy as np
    for position in cfg['lamps']:
        world = np.asarray(position) + [0, 0, cfg['floor']]
        candidates = [g for g in map(model.geom, range(model.ngeom))
                      if 'fixture:light:' in g.name and np.linalg.norm(g.pos - world) < .12]
        records.append(dict(body='world', position=world.tolist(), direction=[0, 0, -1],
                            up=[0, 1, 0], shape='disk', radius=.185,
                            lumens=cfg.get('lumens', 1100.), kelvin=3500., joint=None,
                            geom=candidates[0].name if candidates else None, glass_geom=None))
    return records


def update_lamps(stage, model, data, records, enabled):
    """Put emitters at their glass; switching changes no physics or geometry."""
    import numpy as np
    from .display import NITS  # Blender loads this file outside its package.
    from pxr import Gf, UsdGeom, UsdLux
    from .ovrtx_scene import light_transform
    for i, record in enumerate(records):
        path = f'/World/BlockLamp_{i}'
        shape = record.get('shape', 'rect')
        lamp = {'rect': UsdLux.RectLight, 'disk': UsdLux.DiskLight,
                'sphere': UsdLux.SphereLight}[shape].Define(stage, path)
        body = model.body(record['body']).id
        rotation = data.xmat[body].reshape(3, 3)
        position = data.xpos[body] + rotation @ np.asarray(record['position'])
        direction = rotation @ np.asarray(record['direction'])
        joint = record.get('joint')
        from ..scenes.light import lamp_name
        global_on = enabled.get('lamp_overrides', {}).get(lamp_name(record, i), enabled['lamps']) if isinstance(enabled, dict) else enabled
        on = bool(data.qpos[model.joint(joint).qposadr[0]] > 0) if joint else global_on
        values = {'intensity': record['lumens'] / (NITS * math.pi) if on else 0.,
                  'colorTemperature': record['kelvin'], 'enableColorTemperature': True,
                  'normalize': True}
        if shape == 'rect':
            values.update(width=record['size'][0], height=record['size'][1])
        else:
            values['radius'] = record['radius']
        # Bake USD's blackbody RGB too: lightweight adapters consume color.
        values['color'] = UsdLux.BlackbodyTemperatureAsRgb(record['kelvin'])
        values['enableColorTemperature'] = False
        for name, value in values.items():
            attr = lamp.GetPrim().GetAttribute('inputs:' + name)
            if attr.Get() != value:
                attr.Set(value)
        shadow = UsdLux.ShadowAPI.Apply(lamp.GetPrim()).CreateShadowEnableAttr()
        if shadow.Get() is None:
            shadow.Set(True)
        transform = UsdGeom.Xformable(lamp)
        ops = transform.GetOrderedXformOps()
        attr = ops[0].GetAttr() if ops else transform.AddTransformOp().GetAttr()
        matrix = light_transform(position, direction)
        if 'up' in record:
            up = rotation @ np.asarray(record['up'])
            z = -direction / np.linalg.norm(direction)
            x = np.cross(up, z)
            x /= np.linalg.norm(x)
            matrix[:3, :3] = np.array([x, np.cross(z, x), z])
        matrix = Gf.Matrix4d(matrix.tolist())
        if attr.Get() != matrix:
            attr.Set(matrix)
