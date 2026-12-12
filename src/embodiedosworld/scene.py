"""Compose Menagerie models and tabletop geometry with MjSpec."""
import os
from pathlib import Path

import mujoco as mj
import numpy as np

from .robots import ROBOTS

_G = mj.mjtGeom
_blue = [.09, .44, .72, 1]
_ink = [.12, .16, .21, 1]
_contact = dict(solref=[.004, 1], solimp=[.95, .99, .001, .5, 2])
# Interior apothem and rim height measured from the outside bottom.
_vessels = {"cup": (.026, .082), "bowl": (.088, .055), "mug": (.032, .075)}


def _tool(spec, robot):
    for key in list(spec.keys):
        spec.delete(key)
    for a in list(spec.actuators):
        if a.target in robot.joints or "gripper" in a.name:
            spec.delete(a)
    if robot.mount == "link6":
        spec.delete(spec.equalities[0])
        for name in ("link7", "link8"):
            spec.delete(spec.body(name))
        # Angled adapter keeps the wrist away from its pitch stop.
        palm = spec.body("link6").add_body(name="palm", pos=[0, 0, .067],
                                            quat=[.955336, 0, .29552, 0])
    elif robot.mount == "arm_7_link":
        spec.delete(spec.joint("reference"))
        for pair in list(spec.excludes):
            if "finger" in pair.bodyname1:
                spec.delete(pair)
        for side in ("left", "right"):
            spec.delete(spec.body(f"gripper_{side}_finger_link"))
        palm = spec.body(robot.mount).add_body(name="palm", pos=[0, 0, .145])
    else:
        site = spec.site(robot.mount)
        palm = site.parent.add_body(name="palm", pos=site.pos, quat=site.quat)
    if robot.base == "base_link" and robot.mount == "pinch_site":
        # Adjacent collision meshes overlap at the fixed shoulder bearing.
        spec.add_exclude(bodyname1="base_link", bodyname2="shoulder_link")
    for joint in robot.joints:
        a = spec.add_actuator(name=joint, target=joint, trntype=mj.mjtTrn.mjTRN_JOINT)
        a.set_to_position(kp=2400, dampratio=1)
    palm.add_geom(type=_G.mjGEOM_BOX, size=[.06, .019, .016], pos=[0, 0, .016],
                  mass=.16, rgba=_ink)
    palm.add_site(name=robot.tcp, pos=[0, 0, .11], size=[.002, 0, 0], rgba=[0]*4)
    palm.add_camera(name="wrist", pos=[0, -.068, .015],
                    xyaxes=[1, 0, 0, 0, -1, .48], fovy=68)
    for sign, name in zip((-1, 1), robot.gripper):
        finger = palm.add_body(name=name, pos=[sign*.006, 0, .11])
        finger.add_joint(name=name, type=mj.mjtJoint.mjJNT_SLIDE,
                         axis=[sign, 0, 0], damping=12, range=[0, .045], limited=True)
        finger.add_geom(type=_G.mjGEOM_BOX, size=[.006, .014, .051],
                        pos=[0, 0, -.027], mass=.065, rgba=_ink, condim=4,
                        friction=[1.5, .008, .0001], **_contact)
        a = spec.add_actuator(name=name, target=name, trntype=mj.mjtTrn.mjTRN_JOINT,
                              forcerange=[-20, 20], forcelimited=True)
        a.set_to_position(kp=3000, kv=28)
    for body in spec.bodies:
        if body.name != "world":
            body.gravcomp = 1


def _container(world, name, pos, color):
    radius, height = _vessels[name]
    b = world.add_body(name=name, pos=pos)
    if name != "bowl":
        b.add_freejoint()
    b.add_geom(type=_G.mjGEOM_CYLINDER, size=[radius+.004, .003, 0],
               pos=[0, 0, .003], mass=.03, rgba=color, **_contact)
    for t in np.arange(16) * np.pi / 8:
        b.add_geom(type=_G.mjGEOM_BOX, size=[.002, (radius+.004)*np.tan(np.pi/16),
                   (height-.006)/2], pos=[(radius+.002)*np.cos(t),
                   (radius+.002)*np.sin(t), (height+.006)/2],
                   quat=[np.cos(t/2), 0, 0, np.sin(t/2)], mass=.003,
                   rgba=color, **_contact)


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
                   condim=1, priority=1, **_contact)


def particle_counts(data):
    """Count particle centres in the moving local polygon of each container."""
    ids = [i for i in range(data.model.nbody) if data.model.body(i).name.startswith("drop")]
    angles = np.arange(16) * np.pi / 8
    normals = np.stack([np.cos(angles), np.sin(angles)])
    counts = {}
    for name, (radius, height) in _vessels.items():
        b = data.body(name)
        local = (data.xpos[ids] - b.xpos) @ b.xmat.reshape(3, 3)
        inside = (local[:, :2] @ normals < radius).all(axis=1)
        counts[name] = int(np.sum(inside & (local[:, 2] >= .006) & (local[:, 2] < height)))
    return counts


def build(name="panda", particles=0, radius=.005, cloth=False):
    """Return a compiled model and initialized data, ready for mj_step."""
    robot = ROBOTS[name]
    root = Path(os.getenv("EMBODIEDOSWORLD_ASSETS", Path(__file__).resolve().parents[2] /
                          "third_party/menagerie"))
    path = root / robot.source
    if not path.exists():
        raise FileNotFoundError(f"{robot.source} missing. Run scripts/fetch_assets.py")
    spec = mj.MjSpec.from_file(str(path))
    spec.compiler.fusestatic = False
    spec.default.geom.contype = 1
    spec.default.geom.mass = np.nan
    for camera in list(spec.cameras):
        if camera.name == "wrist":
            spec.delete(camera)
    _tool(spec, robot)
    opt = spec.option
    opt.timestep = .001
    opt.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
    opt.solver = mj.mjtSolver.mjSOL_NEWTON
    opt.cone = mj.mjtCone.mjCONE_ELLIPTIC
    opt.impratio = 10
    spec.visual.quality.offsamples = 0
    spec.visual.global_.offwidth = 640
    spec.visual.global_.offheight = 480
    world = spec.worldbody
    origin = np.array(robot.station)
    x, y, z = origin
    world.add_geom(name="table", type=_G.mjGEOM_BOX, pos=[x+.045, y, z-.022],
                   size=[.235, .36, .022], rgba=[.69, .59, .47, 1], **_contact)
    floor = 0 if name == "tiago" else -.025
    world.add_geom(name="floor", type=_G.mjGEOM_PLANE, pos=[0, 0, floor],
                   size=[0, 0, .1], rgba=[.27, .32, .39, 1])
    if name != "tiago":
        h = (spec.body(robot.base).pos[2] - floor)/2
        world.add_geom(type=_G.mjGEOM_CYLINDER, pos=[0, 0, floor+h],
                       size=[.105, h, 0], rgba=_ink)
    h = (z-.044-floor)/2
    for dx in (-.15, .24):
        for dy in (-.32, .32):
            world.add_geom(type=_G.mjGEOM_BOX, pos=[x+dx, y+dy, floor+h],
                           size=[.018, .018, h], rgba=_ink)
    _container(world, "cup", origin, [.9, .26, .09, 1])
    _container(world, "bowl", origin+[.02, .235, 0], _blue)
    _container(world, "mug", origin+[-.11, .11, 0], [.28, .65, .49, 1])
    for i, color in enumerate(([.92, .67, .08, 1], [.77, .1, .19, 1])):
        b = world.add_body(name=f"block{i}", pos=origin+[.12, -.13+.08*i, .024])
        b.add_freejoint()
        b.add_geom(type=_G.mjGEOM_BOX, size=[.024]*3, rgba=color, mass=.08, **_contact)
    _fill(world, origin, particles, radius)
    if cloth:
        world.make_flex(name="cloth", type="grid", dim=2, count=[7, 7, 1],
                        spacing=[.016]*3, radius=.003, mass=.04, equality=1,
                        pos=origin+[.14, -.17, .12])
    world.add_camera(name="external", pos=origin+[.77, -1., .85],
                     xyaxes=[1, .85, 0, -.85*.65, .65, .85**2+1], fovy=46)
    world.add_light(pos=[x+.35, y-.4, z+1.25], dir=[-.35, .4, -1], castshadow=False)
    model = spec.compile()
    data = mj.MjData(model)
    for j, q in zip(robot.joints + robot.gripper, (*robot.home, .045, .045)):
        data.joint(j).qpos[0] = data.actuator(j).ctrl[0] = q
    if name == "tiago":
        data.joint("torso_lift_joint").qpos[0] = .15
        data.actuator("torso_lift_joint_position").ctrl[0] = .15
    mj.mj_forward(model, data)
    return model, data
