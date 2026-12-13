"""Unitree Go2 with an AgileX PiPER arm on its back.

Shapes and joints come from MuJoCo Menagerie (Go2: BSD-3-Clause, PiPER: MIT). The gait was trained with the arm in
random poses, with loads in the gripper and with forces on it.
"""
import mujoco as mj
import numpy as np

from .go2 import ASSETS, PERIOD, Go2, wrap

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


def robot():
    """The spec of the robot. Its legs and arm are driven by torques, its fingers by a position."""
    paths = [ASSETS/folder for folder in ("unitree_go2/go2.xml", "agilex_piper/piper.xml")]
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"{path.name} missing. Run scripts/fetch_assets.py")
    spec, arm = (mj.MjSpec.from_file(str(path)) for path in paths)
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
    spec.body("arm_link6").add_site(name="tip", pos=[0, 0, TIP], size=[.003, 0, 0], rgba=[0]*4)
    return spec


def _turn(now, goal):
    """Rotation that brings one unit vector toward another."""
    turn = np.cross(now, goal)
    # The cross product shrinks again past a right angle.
    return turn if now @ goal > 0 else turn/max(np.linalg.norm(turn), 1e-6)


class Go2Piper(Go2):
    """A scene with the robot in it. Directions are unit vectors in the world, the hand is the end of the fingers."""
    gait, stiffness = "go2_piper_gait.npz", 40.

    def __init__(self, scene, x=0., y=0., yaw=0., floor=0.):
        super().__init__(scene, x, y, yaw)
        self.data.qpos[2] += floor
        m = self.model
        self.arm_q = [m.joint(j).qposadr[0] for j in ARM]
        self.arm_v = [m.joint(j).dofadr[0] for j in ARM]
        self.arm_u = [m.actuator(j).id for j in ARM]
        self.limits = np.array([m.joint(j).range for j in ARM])+[.02, -.02]
        self.data.qpos[self.arm_q] = CARRY
        mj.mj_forward(m, self.data)
        # Where the arm should end up, and where it should be right now on the way there.
        self.goal, self.posture, self.arm_speed = CARRY.copy(), CARRY.copy(), 1.5
        self._rate, self._follow = 0., False
        self.height = self.pitch = 0.  # of the trunk, relative to its usual height and to the ground
        self._body = robot().compile()  # the robot alone, to solve for arm poses
        self._pose = mj.MjData(self._body)

    def robot(self):
        return robot()

    def feel(self):
        d = self.data
        return (*(5*self.height, 5*self.pitch), *(d.qpos[self.arm_q]-CARRY), *(.1*d.qvel[self.arm_v]))

    def actuate(self):
        d, dt = self.data, self.model.opt.timestep
        gap = self.goal-self.posture
        far = abs(gap).max()
        if self._follow:
            rate = min(SPEED, far*1000/PERIOD)
        else:  # Speed up and slow down gently, as the hand may hold something.
            rate = min(self._rate+GENTLE*dt, self.arm_speed, np.sqrt(2*GENTLE*far)+.01)
        self._rate = rate
        self.posture += gap*min(1, rate*dt/max(far, 1e-9))
        torque = STIFFNESS*(self.posture-d.qpos[self.arm_q])-DAMPING*d.qvel[self.arm_v]+d.qfrc_bias[self.arm_v]
        d.ctrl[self.arm_u] = np.clip(torque, -TORQUE, TORQUE)

    def grip(self, opening):
        """Set the distance between the fingers, up to 70 mm. They close with limited force."""
        self.data.ctrl[self.model.actuator("arm_gripper").id] = opening/2

    @property
    def hand(self):
        return self.data.site("tip").xpos.copy()

    def _body_tip(self, joints):
        """Where the hand would be with other arm joints."""
        m, d = self._body, self._pose
        d.qpos[:7] = self.data.qpos[:7]
        d.qpos[[m.joint(j).qposadr[0] for j in ARM]] = joints
        mj.mj_kinematics(m, d)
        return d.site("tip").xpos.copy()

    def solve(self, point, along, across=None, start=None, exact=False, tolerance=1e-3):
        """Arm joints that bring the hand to a point, or None. The fingers point along one direction and open across
        another. Unless it must be exact, the hand may also be turned by half a turn around its length."""
        m, d = self._body, self._pose
        q = [m.joint(j).qposadr[0] for j in ARM]
        v = [m.joint(j).dofadr[0] for j in ARM]
        tip, jp, jr = d.site("tip"), np.zeros((3, m.nv)), np.zeros((3, m.nv))
        d.qpos[:7] = self.data.qpos[:7]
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

    def wait(self, seconds=1., until=None):
        """Stand still, at most until something happens."""
        for _ in range(round(seconds*1000/PERIOD)):
            self.step()
            if until is not None and until():
                return True
        return until is None

    def go(self, x, y, yaw, close=.02):
        """Short way to a place in any direction, with the arm ready to work there."""
        calm = 0
        for _ in range(1000):
            c, s = np.cos(self.yaw), np.sin(self.yaw)
            ahead = np.array([[c, s], [-s, c]]) @ ([x, y]-self.data.qpos[:2])
            turn, gap = wrap(yaw-self.yaw), np.linalg.norm(ahead)
            # Once it stands there, it may sway a little more.
            slack = 1.5 if calm else 1
            if gap < slack*close and abs(turn) < slack*.05:
                calm += 1
                self.step()
                if calm > 20:
                    return
                continue
            calm = 0
            speed = np.clip(1.5*ahead, [-.35, -.25], [.5, .25])
            if gap > close:  # The gait hardly moves at very small speeds.
                speed *= max(1, .12/np.linalg.norm(speed))
            self.step(*speed, np.clip(2*turn, -.8, .8))
        raise RuntimeError(f"The robot cannot get to ({x:.2f}, {y:.2f})")

    def move_arm(self, goal, speed=1.5, wait=True):
        """Move all joints together. Without waiting, the arm moves during the next steps."""
        self.goal, self.arm_speed, self._follow = np.array(goal, float), speed, False
        for _ in range(500 if wait else 0):
            self.step()
            if abs(self.data.qpos[self.arm_q]-self.goal).max() < .03:
                return
        if wait:
            raise RuntimeError("Something holds the arm")

    def reach(self, point, along, across=None, speed=1.5, exact=False, then=()):
        """Bring the hand near a point by the shortest motion of the joints. Returns False if it is out of reach.

        The arm bends so that it also gets to the poses in `then`, one after the other."""
        seeds = [self.posture, CARRY, OVER_TRAY, *np.random.default_rng(0).uniform(*self.limits.T, (40, 6))]
        found = [q for seed in seeds if (q := self.solve(point, along, across, seed, exact)) is not None
                 and self._continues(q, then, exact)]
        if not found:
            return False
        self.move_arm(min(found, key=lambda q: abs(q-self.posture).max()), speed)
        return True

    def _continues(self, joints, poses, exact):
        for pose in poses:
            joints = self.solve(*pose, start=joints, exact=exact, tolerance=CLOSE)
            if joints is None:
                return False
        return True

    def hold(self, point, along, across=None, drive=(0, 0, 0)):
        """Keep the hand at a point of the world for 20 ms, whatever the trunk does."""
        q = self.solve(point, along, across, tolerance=CLOSE)
        if q is None:
            raise RuntimeError(f"The hand cannot get to {np.round(point, 2)}")
        self.goal, self._follow = q, True
        self.step(*drive)

    def move_hand(self, point, along, across=None, speed=.15, until=None):
        """Move the hand in a straight line while the trunk stands."""
        start = self._body_tip(self.posture)
        steps = max(1, round(np.linalg.norm(point-start)/speed*1000/PERIOD))
        for k in range(1, steps+1):
            self.hold(start+(point-start)*k/steps, along, across)
            if until is not None and until():
                return True
        return until is None
