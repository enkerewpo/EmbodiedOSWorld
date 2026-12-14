"""Unitree Go2 with an AgileX PiPER arm on its back.

Shapes and joints come from MuJoCo Menagerie (Go2: BSD-3-Clause, PiPER: MIT). The gait was trained with the arm in
random poses, with loads in the gripper and with forces on it.
"""
import mujoco as mj
import numpy as np

from .. import interfaces
from ..downloads import robot_file
from . import go2
from .drivers import SlidingFingers
from .go2 import PERIOD, Legs

ARM = [f"arm_joint{i}" for i in range(1, 7)]
# The first three motors take a torque reference of 8 N m and deliver four times as much, the others take and deliver
# 8 N m (piper_sdk, INTERFACE_V2.MD and Q&A.MD).
TORQUE = np.array([32., 32., 32., 8., 8., 8.])
# The maker's piper_description.urdf lets these two joints turn less than Menagerie does.
RANGE = {"joint4": 1.745, "joint6": 2.094}
SPEED = np.pi  # the slowest joints turn by 180 degrees per second
GENTLE = 5.    # rad/s^2
CLOSE = .01    # m, for the hand on its way. Near a stretched or aligned wrist the last millimeters take many steps.
STIFFNESS, DAMPING = np.array([400., 400., 400., 100., 100., 50.]), np.array([12., 12., 12., 2., 2., 1.])
CARRY = np.array([-np.pi/3, 1.2, -1.35, 0., .15, 0.])  # folded above the head
OVER_TRAY = np.array([2.08, 1.4, -1., 0., 1.13, 0.])      # the hand points down above the box on the back
MOUNT = (.12, 0., .075)  # on a plate above the front of the trunk
# The first joint turns by 150 degrees to each side. With the base turned to the left, that covers ahead and behind.
MOUNT_TURN = np.pi/3
TRAY = (-.14, 0., .058)  # open box behind the arm that keeps a parcel while the hand is busy
TIP = .1358              # from the last joint to the end of the closed fingers
# The arm and gripper weigh 4.2 and 0.5 kg, but Menagerie has 2.4 kg. Mass and center of mass from the maker's
# piper_description.urdf (piper_ros, MIT), turned into the link frames of Menagerie.
LINKS = {"base_link": (1.02, (-.0047, 0, .0415)), "link1": (.71, (.0001, .0001, -.0044)),
         "link2": (1.17, (.1988, .0092, .0014)), "link3": (.50, (-.1278, .0450, -.0005)),
         "link4": (.38, (-.0001, .0009, -.0050)), "link5": (.383, (0, .0566, -.0037)),
         "link6": (.457, (-.0002, .0001, .0316)), "link7": (.025, (0, -.0468, -.0092)),
         "link8": (.025, (0, .0468, -.0092))}


def spec():
    """The model of the robot alone. Its legs and arm are driven by torques, its fingers by a position."""
    spec, arm = go2.spec(), mj.MjSpec.from_file(str(robot_file("agilex_piper/piper.xml")))
    # Attaching keeps the options of the dog. These are the same, so that nothing is lost.
    for name in ("cone", "impratio", "integrator"):
        setattr(arm.option, name, getattr(spec.option, name))
    for name, (mass, center) in LINKS.items():
        body = arm.body(name)
        body.inertia, body.fullinertia = body.inertia*mass/body.mass, [np.nan, 0, 0, 0, 0, 0]
        body.mass, body.ipos, body.gravcomp = mass, center, 0
    for name, limit in RANGE.items():
        arm.joint(name).range = [-limit, limit]
    for key in list(arm.keys):
        arm.delete(key)
    for actuator in list(arm.actuators):
        if actuator.name != "gripper":
            arm.delete(actuator)
    trunk = spec.body("base")
    trunk.add_frame(pos=MOUNT, quat=[np.cos(MOUNT_TURN/2), 0, 0, np.sin(MOUNT_TURN/2)]).attach_body(arm.body("base_link"), "arm_", "")
    trunk.add_geom(name="mount", type=mj.mjtGeom.mjGEOM_BOX, pos=[MOUNT[0], 0, .066], size=[.075, .06, .009], mass=.15,
                   rgba=[.14, .14, .14, 1], contype=0, conaffinity=0, group=2)
    for (x, y, z), size in (((0, 0, .001), (.111, .048, .001)), ((0, .047, .0275), (.111, .0015, .0275)),
                            ((0, -.047, .0275), (.111, .0015, .0275)), ((.1095, 0, .0275), (.0015, .047, .0275)),
                            ((-.1095, 0, .0275), (.0015, .047, .0275))):
        trunk.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=np.add(TRAY, (x, y, z)), size=size, mass=.05, group=2,
                       rgba=[.14, .14, .14, 1], friction=[.6, .005, .0001], solref=[.004, 1])
    for joint, torque in zip(ARM, TORQUE):
        motor = spec.add_actuator(name=joint, target=joint, trntype=mj.mjtTrn.mjTRN_JOINT)
        motor.set_to_motor()
        motor.ctrllimited, motor.ctrlrange = True, [-torque, torque]
    # One motor moves both fingers, so each of them presses with at most 20 N. The maker states 40 N.
    fingers = spec.actuator("arm_gripper")
    fingers.set_to_position(kp=2000, kv=40)
    fingers.forcerange = [-40, 40]
    for finger in ("7", "8"):
        # The mass of the motor behind them. Without it their contacts are soft.
        spec.joint("arm_joint"+finger).armature = .2
        for geom in spec.body("arm_link"+finger).geoms:
            geom.solref, geom.solimp = [.004, 1], [.95, .99, .001, .5, 2]
    hand = spec.body("arm_link6")
    hand.add_site(name="tip", pos=[0, 0, TIP], size=[.003, 0, 0], rgba=[0]*4)
    hand.add_camera(name="wrist", pos=[-.075, 0, TIP-.095], xyaxes=[0, -1, 0, -1, 0, .5], fovy=68)
    return spec


def _turn(now, goal):
    """Rotation that brings one unit vector toward another."""
    turn = np.cross(now, goal)
    # The cross product shrinks again past a right angle.
    return turn if now @ goal > 0 else turn/max(np.linalg.norm(turn), 1e-6)


class LoadedLegs(Legs):
    """Legs that know what the arm does. The gait was trained on its own, as the arm changes the balance."""
    gait, stiffness = "go2_piper_gait.npz", 40.
    height = pitch = 0.  # of the trunk, relative to its usual height and to the ground

    def feel(self):
        arm = self._sim.arm
        return 5*self.height, 5*self.pitch, *(arm.get_joint_positions()-CARRY), *(.1*arm.get_joint_velocities())


class Fingers(SlidingFingers):
    max_force = 20.  # N on each finger


class CarriedArm(interfaces.ArmDriver):
    """The arm on the back. A hand at a target stays at that place in the world, whatever the trunk does."""
    max_speed = float(SPEED)
    max_distance = 1.2
    tolerance = .04

    def __init__(self, sim):
        self._sim, m = sim, sim.model
        self.names, self.limits = sim.robot.joints, np.array(sim.robot.limits)
        self._q = [m.joint(j).qposadr[0] for j in ARM]
        self._v = [m.joint(j).dofadr[0] for j in ARM]
        self._ctrl = [m.actuator(j).id for j in ARM]
        self._trunk = m.jnt_qposadr[m.body_jntadr[m.body(sim.robot.base).id]]
        # Where the arm should end up, and where it should be right now on the way there.
        self.joint_target, self.posture, self._speed = CARRY.copy(), CARRY.copy(), 1.5
        self.tcp_target = None
        self._rate, self._follow, self._line, self._tick = 0., False, iter(()), 0
        self._path = None
        self._alone = spec().compile()  # the robot without a scene, to solve for arm poses
        self._pose = mj.MjData(self._alone)

    def get_joint_positions(self):
        return self._sim.data.qpos[self._q]

    def get_joint_velocities(self):
        """Radians per second, in the same order."""
        return self._sim.data.qvel[self._v]

    def get_joint_commands(self):
        """The angles that the joints are following now."""
        return self.posture

    def measure(self):
        # The joints never rest while the hand holds its place, so this tells where the arm is meant to be.
        return self.joint_target if self.tcp_target is None else self.tcp_target

    def get_tcp_pose(self):
        tip, quat = self._sim.data.site("tip"), np.empty(4)
        mj.mju_mat2Quat(quat, tip.xmat)
        return tip.xpos.copy(), quat

    def reached(self):
        if self.tcp_target is None:
            return bool(abs(self.get_joint_positions()-self.joint_target).max() < self.tolerance)
        position, quaternion = self.get_tcp_pose()
        return np.linalg.norm(position-self.tcp_target[:3]) < .015 and abs(quaternion @ self.tcp_target[3:]) > .995

    def stop(self):
        self.move_joints(self.posture, blocking=False)

    def move_joints(self, q, speed=1., blocking=True):
        q = np.asarray(q, dtype=float)
        low, high = self.limits.T
        if q.shape != self.posture.shape or not (q >= low).all() or not (q <= high).all() or not 0 < speed < np.inf:
            raise ValueError("Invalid joint target or speed")
        self.joint_target, self._speed, self._follow = q.copy(), speed, False
        self.tcp_target, self._line, self._path, self.moving = None, iter(()), None, True
        if blocking:
            self._wait("Something holds the arm")

    def follow(self, points, times):
        points, times = self._check_path(points, times)
        now = np.arange(1, max(1, round(times[-1]*1000/PERIOD))+1)*PERIOD/1000
        knots, path = (times, points) if times[0] == 0 else (np.r_[0, times], np.vstack((self.posture, points)))
        self._path = iter(np.column_stack([np.interp(now, knots, q) for q in path.T]))
        self.tcp_target, self._line, self.moving = None, iter(()), True

    def move_tcp(self, position, quaternion=None, speed=.15, blocking=True):
        start, before = self.get_tcp_pose()
        point = np.asarray(position, float)
        target = before if quaternion is None else np.asarray(quaternion, float)
        if (point.shape != (3,) or target.shape != (4,) or not np.isfinite(point).all()
                or not 0 < np.linalg.norm(target) < np.inf or not 0 < speed < np.inf):
            raise ValueError("Invalid pose or speed")
        target, turn = target/np.linalg.norm(target), np.empty(3)
        mj.mju_subQuat(turn, target, before)
        seconds = max(np.linalg.norm(point-start)/speed, np.linalg.norm(turn)/1.5)

        def pose(part):
            now, axes = before.copy(), np.empty(9)
            mj.mju_quatIntegrate(now, turn, part)
            mj.mju_quat2Mat(axes, now)
            return start+part*(point-start), axes.reshape(3, 3)[:, 2], axes.reshape(3, 3)[:, 1]

        joints = self.posture
        for part in np.linspace(0, 1, 2+round(5*seconds)):
            joints = self.solve(*pose(part), start=joints, exact=True, tolerance=CLOSE)
            if joints is None:
                raise ValueError(f"The hand cannot get there, it stops after {100*part:.0f}% of the way")
        steps = max(1, round(seconds*1000/PERIOD))
        self._line, self._path = iter([pose((k+1)/steps) for k in range(steps)]), None
        self._goal, self.tcp_target, self.moving = pose(1), np.r_[point, target], True
        if blocking:
            self._wait("The hand did not get there")

    def _wait(self, problem):
        for _ in range(500):
            self._sim.step(PERIOD)
            if not self.moving and self.reached():
                return
        raise RuntimeError(problem)

    def aim(self, point, along, across=None, exact=False):
        """Follow with the joints at once, so that the hand stays at a point of the world. False if it cannot."""
        q = self.solve(point, along, across, exact=exact, tolerance=CLOSE)
        if q is not None:
            self.joint_target, self._follow = q, True
        return q is not None

    def update(self):
        d, dt = self._sim.data, self._sim.model.opt.timestep
        if self.tcp_target is not None and self._tick % PERIOD == 0:
            pose = next(self._line, None)
            self.moving = pose is not None
            self.aim(*(pose or self._goal), exact=True)
        elif self._path is not None and self._tick % PERIOD == 0:
            q = next(self._path, None)
            if q is None:
                self._path, self.moving = None, False
            else:
                self.joint_target, self._follow = q, True
        self._tick += 1
        gap = self.joint_target-self.posture
        far = abs(gap).max()
        if self._follow:
            rate = min(SPEED, far*1000/PERIOD)
        else:  # Speed up and slow down gently, as the hand may hold something.
            rate = min(self._rate+GENTLE*dt, self._speed, np.sqrt(2*GENTLE*far)+.01)
            self.moving = far > 1e-3
        self._rate = rate
        self.posture += gap*min(1, rate*dt/max(far, 1e-9))
        torque = STIFFNESS*(self.posture-d.qpos[self._q])-DAMPING*d.qvel[self._v]+d.qfrc_bias[self._v]
        d.ctrl[self._ctrl] = np.clip(torque, -TORQUE, TORQUE)

    def tip(self, joints):
        """Where the hand would be with other arm joints."""
        m, d = self._alone, self._pose
        d.qpos[:7] = self._sim.data.qpos[self._trunk:self._trunk+7]
        d.qpos[[m.joint(j).qposadr[0] for j in ARM]] = joints
        mj.mj_kinematics(m, d)
        return d.site("tip").xpos.copy()

    def solve(self, point, along, across=None, start=None, exact=False, tolerance=1e-3):
        """Arm joints that bring the hand to a point, or None. The fingers point along one direction and open across
        another. Unless it must be exact, the hand may also be turned by half a turn around its length."""
        m, d = self._alone, self._pose
        q = [m.joint(j).qposadr[0] for j in ARM]
        v = [m.joint(j).dofadr[0] for j in ARM]
        tip, jp, jr = d.site("tip"), np.zeros((3, m.nv)), np.zeros((3, m.nv))
        d.qpos[:7] = self._sim.data.qpos[self._trunk:self._trunk+7]
        d.qpos[q] = self.posture if start is None else start
        for _ in range(60):
            mj.mj_kinematics(m, d)
            mj.mj_comPos(m, d)
            axes = tip.xmat.reshape(3, 3)
            turn = _turn(axes[:, 2], along)
            rows = np.eye(3)-np.outer(axes[:, 2], axes[:, 2])
            if across is not None:
                side = axes[:, 1]*(1 if exact else np.sign(axes[:, 1] @ across))
                turn, rows = turn+np.outer(along, along) @ _turn(side, across), np.eye(3)
            error = np.r_[point-tip.xpos, .3*turn]
            if np.linalg.norm(error) < 1e-3:
                return d.qpos[q].copy()
            mj.mj_jacSite(m, d, jp, jr, tip.id)
            jacobian = np.vstack((jp[:, v], .3*rows @ jr[:, v]))
            step = jacobian.T @ np.linalg.solve(jacobian @ jacobian.T+1e-4*np.eye(6), error)
            d.qpos[q] = np.clip(d.qpos[q]+np.clip(step, -.3, .3), *self.limits.T)
        return d.qpos[q].copy() if np.linalg.norm(error) < tolerance else None
