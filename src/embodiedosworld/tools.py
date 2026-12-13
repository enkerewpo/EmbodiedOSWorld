"""Install native Menagerie end effectors and common simulation controllers."""
import mujoco as mj
import numpy as np

BASE_JOINTS = ("base_x", "base_y", "base_yaw")


def _mobile(spec, robot):
    # Constrain the chassis to SE(2). The velocity servos act on the chassis,
    # so passive wheel contacts must not resist the commanded planar motion.
    spec.delete(spec.joint("reference"))
    base = spec.body(robot.base)
    for i, name in enumerate(BASE_JOINTS):
        kind = mj.mjtJoint.mjJNT_SLIDE if i < 2 else mj.mjtJoint.mjJNT_HINGE
        base.add_joint(name=name, type=kind, axis=np.eye(3)[i])
        a = spec.add_actuator(name=name, target=name, trntype=mj.mjtTrn.mjTRN_JOINT)
        a.set_to_velocity(kv=12000 if i < 2 else 1500)
    for b in spec.bodies:
        if b.name.startswith(("wheel_", "caster_")):
            for g in b.geoms:
                g.contype = g.conaffinity = 0
    # A single convex hull fills the space between the bent PAL finger and
    # its pad. Keep its visual mesh and split the collision into shank and pad.
    for body in robot.gripper:
        finger = spec.body(body)
        finger.geoms[0].contype = finger.geoms[0].conaffinity = 0
        sign = 1 if "left" in body else -1
        for x, z, size in ((.009, -.094, [.014, .015, .037]),
                           (-.00375, -.1765, [.00375, .025, .0425])):
            finger.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=[sign*x, 0, z],
                            size=size, mass=0, group=3, rgba=[0]*4, contype=1)


def wheels(spec, robot):
    """Rest the chassis on its wheels, so that it can climb ramps and ride elevators. Call after install."""
    base = spec.body(robot.base)
    base.add_joint(name="base_z", type=mj.mjtJoint.mjJNT_SLIDE, axis=[0, 0, 1])
    for name, axis in (("base_pitch", [0, 1, 0]), ("base_roll", [1, 0, 0])):
        base.add_joint(name=name, type=mj.mjtJoint.mjJNT_HINGE, axis=axis, damping=200)
    base.gravcomp = 0
    # The servos already steer, so the wheels only carry the weight.
    for x, y, r in ((0, .2022, .0985), (.155, .102, .025), (-.19, .102, .025)):
        for side in (-1, 1):
            base.add_geom(type=mj.mjtGeom.mjGEOM_SPHERE, pos=[x, side*y, r], size=[r, 0, 0], mass=0,
                          friction=[.01, 0, 0], priority=2, rgba=[0]*4, group=3, contype=1, conaffinity=1)
    # Real motors stall at a curb.
    for name, force in zip(BASE_JOINTS, (300, 300, 150)):
        a = spec.actuator(name)
        a.forcelimited, a.forcerange = True, [-force, force]


def install(spec, robot, root):
    """Keep native linkages, collision shapes and coupled transmissions."""
    for key in list(spec.keys):
        spec.delete(key)
    for a in list(spec.actuators):
        if a.target in robot.joints:
            spec.delete(a)
    if robot.hand == "2f85":
        path = root / "robotiq_2f85/2f85.xml"
        if not path.exists():
            raise FileNotFoundError("Robotiq 2F-85 missing. Run scripts/fetch_assets.py")
        hand = mj.MjSpec.from_file(str(path))
        spec.option.cone = hand.option.cone
        spec.option.impratio = hand.option.impratio
        spec.attach(hand, prefix="rq_", site=spec.site(robot.mount))
        if robot.mount == "pinch_site":
            # Adjacent collision meshes overlap at the fixed shoulder bearing.
            spec.add_exclude(bodyname1="base_link", bodyname2="shoulder_link")
    if robot.hand == "piper":
        # A pedestal keeps the stock wrist within its pitch limits.
        spec.body(robot.base).pos[2] += .081
        spec.equalities[0].solref = [.003, 1]
        spec.equalities[0].solimp = [.99, .999, .001, .5, 2]
    if robot.hand == "xarm":
        # The upstream arm defaults also apply to the six finger pivots.
        # Their combined breakaway torque exceeds the nominal closing effort.
        for joint in spec.joints:
            if joint.name not in robot.joints:
                joint.frictionloss = .01
                joint.armature = .002
    if robot.hand == "tiago":
        _mobile(spec, robot)
    for joint in robot.joints:
        a = spec.add_actuator(name=joint, target=joint, trntype=mj.mjtTrn.mjTRN_JOINT)
        a.set_to_position(kp=2400, dampratio=1)
    if robot.hand in ("panda", "tiago", "piper"):
        for actuator in robot.actuators:
            a = spec.actuator(actuator)
            a.gainprm[0] = 3000*(.04/255 if robot.hand == "panda" else 1)
            a.biasprm[1:3] = [-3000, -40]
    for body in spec.bodies:
        if body.name != "world":
            body.gravcomp = 1
    for name in robot.gripper:
        for geom in spec.body(name).geoms:
            if geom.contype or geom.conaffinity:
                if robot.hand in ("panda", "tiago") and geom.type == mj.mjtGeom.mjGEOM_BOX:
                    # Allow for the Panda pad mesh extending 84 µm beyond its
                    # collision boxes and the soft contacts compressing under load.
                    geom.margin = .0002
                geom.condim = 4
                geom.friction = [1.5, .008, .0001]
                geom.solref = [.004, 1]
                geom.solimp = [.95, .99, .001, .5, 2]
    palm = spec.body("rq_base" if robot.hand == "2f85" else robot.mount)
    palm.add_site(name=robot.tcp, pos=[0, 0, robot.reach], size=[.002, 0, 0], rgba=[0]*4)
    palm.add_camera(name="wrist", pos=[-.075, 0, robot.reach-.095],
                    xyaxes=[0, -1, 0, -1, 0, .5], fovy=68)


def initialize(model, data, robot):
    """Set arm targets, open fingers and initialize the mobile torso."""
    for j, q in zip(robot.joints, robot.home):
        data.joint(j).qpos[0] = data.actuator(j).ctrl[0] = q
    if robot.hand == "tiago":
        data.joint("torso_lift_joint").qpos[0] = .15
        data.actuator("torso_lift_joint_position").ctrl[0] = .15
    if robot.hand in ("panda", "piper", "tiago"):
        for name in robot.gripper:
            joint = model.body(name).jntadr[0]
            data.joint(joint).qpos[0] = max(model.jnt_range[joint], key=abs)
        for name in robot.actuators:
            data.actuator(name).ctrl[0] = model.actuator(name).ctrlrange[1]
