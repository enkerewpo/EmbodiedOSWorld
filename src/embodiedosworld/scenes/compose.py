"""Compose Menagerie models and tabletop geometry with MjSpec."""

import mujoco as mj
import numpy as np

from .. import SCENES
from ..downloads import robot_file
from ..robots import ROBOTS, load
from ..robots.grippers import initialize, install, wheels

_G = mj.mjtGeom
_blue = [.09, .44, .72, 1]
_ink = [.12, .16, .21, 1]
_contact = dict(solref=[.004, 1], solimp=[.95, .99, .001, .5, 2])
# Interior apothem and rim height measured from the outside bottom.
_vessels = {"cup": (.026, .082), "bowl": (.088, .055), "mug": (.032, .075)}


def _liquid_options(liquid, particles=0):
    if liquid is None or liquid is False:
        return None
    if particles:
        raise ValueError("liquid and legacy particles are mutually exclusive")
    if liquid is True:
        return {}
    if not isinstance(liquid, dict) or liquid.keys() - {
            "source", "particles", "volume_ml", "backend"}:
        raise ValueError("Expected liquid options or a boolean")
    count = liquid.get("particles", 1024)
    volume = liquid.get("volume_ml", 110.)
    if (type(count) is not int or count <= 0
            or type(volume) not in (float, int) or not 0 < volume < np.inf
            or liquid.get("backend", "auto") not in ("cpu", "cuda", "auto")
            or not isinstance(liquid.get("source", "cup"), str)):
        raise ValueError("Invalid liquid configuration")
    return liquid.copy()


def _lathe(radius, height, segments=96):
    """Surface of a round vessel with a wall of 4 mm, a floor of 6 mm and a rounded rim."""
    outer, arc = radius+.004, np.linspace(0, np.pi, 9)
    profile = [(0, 0), (outer-.0015, 0), (outer-.0004, .0004), (outer, .0015),
               *zip(radius+.002+.002*np.cos(arc), height-.002+.002*np.sin(arc)),
               (radius, .009), (radius-.0009, .0069), (radius-.003, .006), (0, .006)]
    turn = np.arange(segments)*2*np.pi/segments
    rings = [np.column_stack((r*np.cos(turn), r*np.sin(turn), np.full(segments, z))) for r, z in profile[1:-1]]
    points = np.vstack([[[0, 0, 0]], *rings, [[0, 0, .006]]])
    here, beside = np.arange(segments), (np.arange(segments)+1) % segments
    faces = [np.column_stack((np.zeros(segments, int), 1+beside, 1+here))]
    for k in range(len(rings)-1):
        a, b = 1+k*segments, 1+(k+1)*segments
        faces += [np.column_stack((a+here, a+beside, b+beside)), np.column_stack((a+here, b+beside, b+here))]
    last = 1+(len(rings)-1)*segments
    faces.append(np.column_stack((last+here, last+beside, np.full(segments, len(points)-1))))
    return points, np.vstack(faces)


def _container(spec, name, pos, color, fixed=False):
    radius, height = _vessels[name]
    b = spec.worldbody.add_body(name=name, pos=pos)
    if not fixed:
        b.add_freejoint()
    points, faces = _lathe(radius, height)
    spec.add_mesh(name=name+"_shape", uservert=points.ravel(), userface=faces.ravel())
    b.add_geom(type=_G.mjGEOM_MESH, meshname=name+"_shape", rgba=color, group=1, contype=0, conaffinity=0, mass=0)
    # What the fingers touch is a ring of 16 flat plates, out of sight.
    solid = dict(_contact, group=3, rgba=[0]*4)
    b.add_geom(type=_G.mjGEOM_CYLINDER, size=[radius+.004, .003, 0], pos=[0, 0, .003], mass=.03, **solid)
    for t in np.arange(16) * np.pi / 8:
        b.add_geom(type=_G.mjGEOM_BOX, size=[.002, (radius+.004)*np.tan(np.pi/16),
                   (height-.006)/2], pos=[(radius+.002)*np.cos(t),
                   (radius+.002)*np.sin(t), (height+.006)/2],
                   quat=[np.cos(t/2), 0, 0, np.sin(t/2)], mass=.003, **solid)


def _fill(world, origin, count, r):
    if r <= 0 or count < 0:
        raise ValueError("Expected positive particle radius and non-negative count")
    radius, height = _vessels["cup"]
    grid = np.arange(-int(radius/r), int(radius/r)+1) * 2.02*r
    layer = [(x, y) for x in grid for y in grid if np.hypot(x, y) + r < radius]
    layer.sort(key=lambda p: np.hypot(*p))
    if not layer or .006 + np.ceil(count/len(layer))*2.02*r > height:
        raise ValueError("Particles do not fit in the cup")
    for i in range(count):
        level, k = divmod(i, len(layer))
        pos = origin + [*layer[k], .006 + (level+.5)*2.02*r]
        b = world.add_body(name=f"drop{i}", pos=pos)
        # Frictionless spheres need translation only. Spin cannot affect impact.
        for axis in np.eye(3):
            b.add_joint(type=mj.mjtJoint.mjJNT_SLIDE, axis=axis, armature=0,
                        damping=0, frictionloss=0, limited=False)
        b.add_geom(type=_G.mjGEOM_SPHERE, size=[r, 0, 0], rgba=[.05, .73, .88, 1],
                   contype=2, conaffinity=2, margin=0, condim=1, priority=1, **_contact)


def particle_counts(data):
    """Count particle centers in the moving local polygon of each container."""
    ids = [i for i in range(data.model.nbody) if data.model.body(i).name.startswith("drop")]
    angles = np.arange(16) * np.pi / 8
    normals = np.stack([np.cos(angles), np.sin(angles)])
    # A cup placed in the bowl still owns its contents. Assign each drop
    # once, starting at the narrowest opening, as in the liquid solver.
    counts = {}
    remaining = np.ones(len(ids), dtype=bool)
    for name, (radius, height) in sorted(_vessels.items(), key=lambda item: item[1][0]):
        b = data.body(name)
        local = (data.xpos[ids] - b.xpos) @ b.xmat.reshape(3, 3)
        inside = (local[:, :2] @ normals < radius).all(axis=1)
        captured = remaining & inside & (local[:, 2] >= .006) & (local[:, 2] < height)
        counts[name] = int(captured.sum())
        remaining &= ~captured
    return counts


def _robot(name, outdoors):
    """The robot with its gripper, and the physics that every scene shares."""
    robot = ROBOTS[name]
    if robot.source.endswith(".xml"):
        spec = mj.MjSpec.from_file(str(robot_file(robot.source)))
        spec.compiler.fusestatic = False
        spec.default.geom.contype = 1
        spec.default.geom.mass = np.nan
        for camera in list(spec.cameras):
            if camera.name == "wrist":
                spec.delete(camera)
        if name == "tiago":
            from ..robots import tiago_finishes
            tiago_finishes.install(spec)
        install(spec, robot)
        if outdoors:
            wheels(spec, robot)
    else:
        spec = load(robot.source)()
    opt = spec.option
    opt.timestep = .001
    opt.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
    opt.solver = mj.mjtSolver.mjSOL_NEWTON
    opt.cone = mj.mjtCone.mjCONE_ELLIPTIC
    opt.impratio = 10
    spec.visual.quality.offsamples = 0
    spec.visual.global_.offwidth = 640
    spec.visual.global_.offheight = 480
    return spec, robot


def _stand(world, station, top, floor, kind):
    """What a fixed arm is bolted to: a kitchen counter, a bench beside the worktable or a pedestal."""
    x, y, _ = station
    width = x-.19
    if kind == "counter":
        world.add_geom(type=_G.mjGEOM_BOX, pos=[width-.22, y, top-.022],
                       size=[.22, .36, .022], material="oak")
        h = (top-.044-floor)/2
        world.add_geom(type=_G.mjGEOM_BOX, pos=[width-.22, y, floor+h],
                       size=[.205, .335, h], rgba=_ink)
    elif kind == "bench":
        world.add_geom(name="bench", type=_G.mjGEOM_BOX, pos=[width-.22, y, top-.022],
                       size=[.22, .36, .022], rgba=[.69, .59, .47, 1])
        h = (top-.044-floor)/2
        for dy in (-.32, .32):
            world.add_geom(type=_G.mjGEOM_BOX, pos=[width-.40, y+dy, floor+h],
                           size=[.018, .018, h], rgba=_ink)
            world.add_geom(type=_G.mjGEOM_BOX, pos=[x-.37, y+dy, floor+.16],
                           size=[.202, .012, .018], rgba=_ink)
        world.add_geom(type=_G.mjGEOM_BOX, pos=[width-.40, y, floor+.16],
                       size=[.012, .302, .018], rgba=_ink)
    else:
        h = (top-floor)/2
        world.add_geom(type=_G.mjGEOM_CYLINDER, pos=[0, 0, floor+h],
                       size=[.105, h, 0], rgba=_ink)


def _scene_file(scene, name, particles, cloth):
    """The contents of a scene file, or None for a built-in scene."""
    if scene is None or scene in SCENES:
        return None
    from . import files
    if isinstance(scene, str) and not scene.endswith(".json"):
        raise ValueError(f"Choose a scene from {SCENES} or give a .json scene file")
    custom = files.read(scene)
    if particles or cloth:
        raise ValueError("Scene files support liquid, not legacy particles or cloth")
    if "ground" in custom and not ROBOTS[name].mobile:
        raise ValueError("A scene with 'ground' needs a robot that moves around: "
                         + ", ".join(key for key, robot in ROBOTS.items() if robot.mobile))
    return custom


def _check_options(scene, kitchen, legacy_objects, particles, walks):
    if walks and (scene or kitchen or particles):
        raise ValueError("This robot has no worktable. Give it a scene file with 'ground'")
    if scene is not None and kitchen:
        raise ValueError(f"Choose a scene from {SCENES} or a kitchen, separately")
    if kitchen not in (False, True, "real", "modeled"):
        raise ValueError("kitchen must be a boolean, 'real' or 'modeled'")
    if type(legacy_objects) is not bool or (legacy_objects and kitchen != "modeled"):
        raise ValueError("legacy_objects is a boolean override for the modeled kitchen")
    if kitchen in ("real", "modeled") and not legacy_objects and particles:
        raise ValueError("Use liquid with the real kitchen, not legacy particles")


def _table(world, station):
    x, y, z = station
    world.add_geom(name="table", type=_G.mjGEOM_BOX, pos=[x+.045, y, z-.022],
                   size=[.235, .36, .022], rgba=[.69, .59, .47, 1], **_contact)


def _table_legs(world, station, floor):
    x, y, z = station
    h = (z-.044-floor)/2
    for dx in (-.15, .24):
        for dy in (-.32, .32):
            world.add_geom(type=_G.mjGEOM_BOX, pos=[x+dx, y+dy, floor+h],
                           size=[.018, .018, h], rgba=_ink)


def _cubes(world, station):
    for i, color in enumerate(([.92, .67, .08, 1], [.77, .1, .19, 1])):
        b = world.add_body(name=f"block{i}", pos=station+[.12, -.13+.08*i, .024])
        b.add_freejoint()
        b.add_geom(type=_G.mjGEOM_BOX, size=[.024]*3, rgba=color, mass=.08, **_contact)


def _task_objects(spec, station, cups, fixed_bowl):
    """What the built-in tasks need on the worktable."""
    if cups:
        _container(spec, "cup", station, [.9, .26, .09, 1])
        _container(spec, "bowl", station+[.02, .235, 0], _blue, fixed=fixed_bowl)
        _container(spec, "mug", station+[-.11, .11, 0], [.28, .65, .49, 1])
    _cubes(spec.worldbody, station)


def _furnish(spec, station, floor, custom, scene, kitchen, legacy_objects):
    """Add the surroundings. Returns the blocks of a scene file."""
    if custom:
        from . import files
        return files.build(spec, custom, floor, station)
    if scene:
        from .environments import build as populate
        populate(spec, scene, floor)
    elif kitchen in ("real", "modeled"):
        from .kitchen import add_real
        add_real(spec, station, modeled=kitchen == "modeled", legacy_objects=legacy_objects)
        if kitchen == "modeled":
            from .environments import daylight
            daylight(spec)
    elif kitchen:
        from .kitchen import add
        add(spec, station)
    return []


def build(name="panda", particles=0, radius=.005, cloth=False, kitchen=False,
          legacy_objects=False, domain=None, scene=None, blocks=None):
    """Return a compiled model and initialized data, ready for mj_step. `blocks` collects those of a scene."""
    custom = _scene_file(scene, name, particles, cloth)
    outdoors = custom is not None and "ground" in custom
    _check_options(scene, kitchen, legacy_objects, particles, ROBOTS[name].station is None and not outdoors)
    furnished = kitchen in ("real", "modeled")
    spec, robot = _robot(name, outdoors)
    fixed, table = not robot.mobile, robot.station and not outdoors
    robot_geoms = set(spec.geoms)
    world = spec.worldbody
    origin = np.array(robot.station or (0, 0, 0))
    if table:
        _table(world, origin)
    floor = -.025 if fixed else 0
    if fixed and (scene or furnished):
        # Fixed arms have a base at z=0, TIAGo has wheels on the floor.
        # Keep the calibrated robot and work coordinates while lowering the room.
        floor = origin[2] - .83
    world.add_geom(name="floor", type=_G.mjGEOM_PLANE, pos=[0, 0, floor],
                   size=[0, 0, .1], rgba=[.27, .32, .39, 1])
    if fixed:
        _stand(world, origin, spec.body(robot.base).pos[2], floor,
               "counter" if furnished else "bench" if scene else "pedestal")
    if table:
        _table_legs(world, origin, floor)
    if table and not custom:
        _task_objects(spec, origin, cups=not furnished or legacy_objects, fixed_bowl=not (kitchen or scene))
    made = _furnish(spec, origin, floor, custom, scene, kitchen, legacy_objects)
    if blocks is not None:
        blocks += made
    # Particles collide with each other and rigid scene surfaces. Exclude the
    # robot's detailed link meshes and visual-only geoms from bead contacts.
    for geom in set(spec.geoms) - robot_geoms:
        if geom.contype or geom.conaffinity:
            geom.conaffinity |= 2
    _fill(world, origin, particles, radius)
    # Sleeping removes contacts from data.contact. Keep all bodies awake
    # when grading support predicates and when simulating flex constraints.
    if particles and not (cloth or kitchen or scene):
        spec.option.enableflags |= mj.mjtEnableBit.mjENBL_SLEEP
    if cloth:
        world.make_flex(name="cloth", type="grid", dim=2, count=[7, 7, 1],
                        spacing=[.016]*3, radius=.003, mass=.04, equality=1,
                        pos=origin+[.14, -.17, .12])
    world.add_camera(name="external", pos=origin+[.77, -1., .85],
                     xyaxes=[1, .85, 0, -.85*.65, .65, .85**2+1], fovy=46)
    # Apple's OpenGL turns every surface behind a spot light black, walls included.
    lamp = dict(cutoff=180, diffuse=[.33]*3) if scene or furnished else {}
    world.add_light(pos=origin+[.35, -.4, 1.25], dir=[-.35, .4, -1], castshadow=False, **lamp)
    if domain:
        if name != "panda" or (kitchen is not True and not legacy_objects) or particles or cloth:
            raise ValueError("Lift randomization requires Panda with the original lift objects")
        from .randomization import configure, calibrate
        configure(spec, origin, domain)
    model = spec.compile()
    model.vis.map.znear = .02/model.stat.extent  # the wrist camera has to see its own fingers
    if domain:
        calibrate(model, domain)
    data = mj.MjData(model)
    initialize(model, data, robot)
    mj.mj_forward(model, data)
    return model, data
