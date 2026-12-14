"""Drivers for robots whose joints follow positions: arms, grippers, wheels, heads and lifts."""
from abc import abstractmethod

import mujoco as mj
import numpy as np

from .. import interfaces

BASE_JOINTS = ("base_x", "base_y", "base_yaw")


class ServoArm(interfaces.ArmDriver):
    max_speed = 4.      # rad/s
    max_distance = 2.5  # m, from the base to a target of the hand

    def __init__(self, sim):
        self._sim, robot = sim, sim.robot
        self.names, self.limits = robot.joints, np.array(robot.limits)
        self._q = [sim.model.joint(n).qposadr[0] for n in robot.joints]
        self._v = [sim.model.joint(n).dofadr[0] for n in robot.joints]
        self._ctrl = [sim.model.actuator(n).id for n in robot.joints]
        self.joint_target = sim.data.ctrl[self._ctrl].copy()
        self.tcp_target = None
        self._path = iter(())

    def update(self):
        q = next(self._path, None)
        self.moving = q is not None
        if self.moving:
            self._sim.data.ctrl[self._ctrl] = q

    def stop(self):
        self.move_joints(np.clip(self.get_joint_positions(), *self.limits.T), blocking=False)

    def measure(self):
        return self.get_joint_positions()

    def reached(self):
        if self.tcp_target is None:
            return np.allclose(self.get_joint_positions(), self.joint_target, atol=self.tolerance)
        # The base may drive on meanwhile, so the hand has to be at its place on the robot.
        position, quaternion = self._sim.in_base(*self.get_tcp_pose())
        there, turned = self._target_in_base
        return np.linalg.norm(position-there) < .005 and abs(quaternion @ turned) > .999

    def get_joint_positions(self):
        return self._sim.data.qpos[self._q]

    def get_joint_velocities(self):
        """Radians per second, in the same order."""
        return self._sim.data.qvel[self._v]

    def get_joint_commands(self):
        """The angles that the joints are following now."""
        return self._sim.data.ctrl[self._ctrl]

    def get_tcp_pose(self):
        site = self._sim.data.site(self._sim.robot.tcp)
        quat = np.empty(4)
        mj.mju_mat2Quat(quat, site.xmat)
        return site.xpos.copy(), quat

    def _execute(self, path, duration, blocking, tcp_target=None):
        dt = self._sim.model.opt.timestep
        n = max(1, int(np.ceil(1.5*duration/dt)))
        u = np.linspace(0, 1, n+1)[1:]
        t = u*u*(3-2*u)
        knots = np.linspace(0, 1, len(path))
        self._path = iter(np.column_stack([np.interp(t, knots, q) for q in np.array(path).T]))
        self.joint_target = np.array(path[-1], copy=True)
        self.moving = True
        self.tcp_target = tcp_target
        if tcp_target is not None:
            self._target_in_base = self._sim.in_base(tcp_target[:3], tcp_target[3:])
        if blocking:
            self._sim.step(n + round(.22/dt))

    def move_joints(self, q, speed=1., blocking=True):
        q = np.asarray(q, dtype=float)
        start = self.get_joint_positions()
        lo, hi = self.limits.T
        if (q.shape != start.shape or not np.isfinite(q).all() or
                np.any(q < lo) or np.any(q > hi) or not 0 < speed < np.inf):
            raise ValueError("Invalid joint target or speed")
        self._execute([start, q], np.max(abs(q-start))/speed, blocking)

    def follow(self, points, times):
        points, times = self._check_path(points, times)
        dt = self._sim.model.opt.timestep
        now = np.arange(1, max(1, round(times[-1]/dt))+1)*dt
        start = self.get_joint_commands()
        # The first point may already be where the arm is.
        knots, path = (times, points) if times[0] == 0 else (np.r_[0, times], np.vstack((start, points)))
        self._path = iter(np.column_stack([np.interp(now, knots, q) for q in path.T]))
        self.joint_target, self.tcp_target, self.moving = points[-1].copy(), None, True

    def can_reach(self, position):
        """Whether a straight line leads there, without moving."""
        try:
            self._plan(position, None, .2)
        except ValueError:
            return False
        return True

    def move_tcp(self, position, quaternion=None, speed=.2, blocking=True):
        path, duration, target = self._plan(position, quaternion, speed)
        self._execute(path, duration, blocking, target)

    def _plan(self, position, quaternion, speed):
        """Joint angles along a straight line, how long it takes and where it ends."""
        import mink
        from qpsolvers import solve_qp

        sim = self._sim
        m = sim.model
        p0, q0 = self.get_tcp_pose()
        p = np.asarray(position, dtype=float)
        q = q0 if quaternion is None else np.asarray(quaternion, dtype=float)
        if (p.shape != (3,) or q.shape != (4,) or not np.isfinite(p).all()
                or not 0 < np.linalg.norm(q) < np.inf or not 0 < speed < np.inf):
            raise ValueError("Invalid pose or speed")
        r0 = mink.SO3(q0)
        rot = (r0.inverse() @ mink.SO3(q/np.linalg.norm(q))).log()
        distance = np.linalg.norm(p-p0)
        angle = np.linalg.norm(rot)
        cfg = mink.Configuration(m, sim.data.qpos)
        task = mink.FrameTask(sim.robot.tcp, "site", position_cost=1, orientation_cost=.25)
        arm_bodies = {m.joint(j).bodyid[0] for j in sim.robot.joints}
        for i, parent in enumerate(m.body_parentid):
            if parent in arm_bodies:
                arm_bodies.add(i)
        moving = [i for i, b in enumerate(m.geom_bodyid) if b in arm_bodies]
        ground = [n for n in ("table", "floor") if mj.mj_name2id(m, mj.mjtObj.mjOBJ_GEOM, n) >= 0]
        limits = [mink.ConfigurationLimit(m), mink.CollisionAvoidanceLimit(
            m, [(moving, ground)], minimum_distance_from_collisions=.004)]
        path = [self.get_joint_positions()]
        segments = max(1, int(np.ceil(max(distance/.012, angle/.08))))
        for t in np.linspace(0, 1, segments+1)[1:]:
            task.set_target(mink.SE3.from_rotation_and_translation(
                r0 @ mink.SO3.exp(t*rot), p0+t*(p-p0)))
            for _ in range(12):
                if np.linalg.norm(task.compute_error(cfg)) < .00015:
                    break
                # Eliminate stationary DOFs (including free particles) before the solve.
                qp = mink.build_ik(cfg, [task], .02, damping=1e-6, limits=limits)
                G = qp.G[:, self._v]
                active = G.any(axis=1)
                dq = solve_qp(qp.P[np.ix_(self._v, self._v)], qp.q[self._v],
                              G[active], qp.h[active], solver="daqp")
                if dq is None:
                    raise ValueError("No feasible IK step")
                delta = np.zeros(m.nv)
                delta[self._v] = dq
                cfg.integrate_inplace(delta, 1.)
            else:
                raise ValueError(f"Unreachable or obstructed TCP waypoint at {t:.2f}")
            path.append(cfg.q[self._q])
        return path, max(distance/speed, angle/1.5), np.r_[p, q/np.linalg.norm(q)]


class ServoGripper(interfaces.Gripper, interfaces.Driver):
    """Subclasses say how the motors of one gripper turn a width and a force into commands."""
    max_force = 40.  # N
    tolerance = .002

    def __init__(self, sim):
        self._sim = sim
        self.max_width = sim.robot.max_width
        self._ctrl = [sim.model.actuator(n).id for n in sim.robot.actuators]
        self.target = None

    @abstractmethod
    def _command(self, width, force):
        """Motor command and motor force limit."""

    def measure(self):
        # Tenfold, so that one threshold serves meters of opening and radians.
        return np.array([10*self.get_width()])

    def set_width(self, width, force=14):
        """Set a nonblocking aperture target with a nominal per-jaw force cap."""
        if not (0 <= width <= self.max_width and 0 < force < np.inf):
            raise ValueError("Invalid gripper width or force")
        sim = self._sim
        command, limit = self._command(width, force)
        sim.model.actuator_forcerange[self._ctrl] = [-limit, limit]
        sim.data.ctrl[self._ctrl] = command
        self.target = (float(width), float(force))

    def reached(self):
        return abs(self.get_width()-self.target[0]) < self.tolerance

    def stop(self):
        self.set_width(np.clip(self.get_width(), 0, self.max_width))

    def holds(self):
        """Whether the closing fingers both press on something."""
        sim, contact = self._sim, self._sim.data.contact
        touched = sim.model.geom_bodyid[contact.geom[contact.efc_address >= 0]]
        return (self.target[0] <= self.get_width()
                and all(sim.model.body(f).id in touched for f in sim.robot.gripper))

    def _drive(self, width, force):
        start = np.clip(self.get_width(), 0, self.max_width)
        for u in np.linspace(0, 1, 200):
            self.set_width(start + (width-start)*u*u*(3-2*u), force)
            self._sim._advance(1)
        self._sim.step(200)

    def open(self):
        self._drive(self.max_width, 20)

    def close(self, force=14):
        self._drive(0, force)
        return self.get_width() > .004


class SlidingFingers(ServoGripper):
    """Two fingers that slide apart."""
    motors = 1  # that share the force on the fingers

    def __init__(self, sim):
        super().__init__(sim)
        self._slides = [sim.model.jnt_qposadr[sim.model.body(name).jntadr[0]] for name in sim.robot.gripper]

    def get_width(self):
        return float(np.abs(self._sim.data.qpos[self._slides]).sum())

    def _command(self, width, force):
        return width/2, force*2/self.motors


class PandaHand(SlidingFingers):
    def _command(self, width, force):
        return 255*width/self.max_width, 2*force


class TiagoGripper(SlidingFingers):
    motors = 2


class LinkedFingers(ServoGripper):
    """Two fingers that swing on four-bar linkages. `apertures` are the empty-hand openings at 0, 10, ..., 100% of the
    driver command, measured at home after 800 steps per sample."""
    apertures = ()
    pad = 0.    # from a finger body to the face of its pad
    swing = 1.  # radians of the driver over the whole stroke

    def get_width(self):
        data, robot = self._sim.data, self._sim.robot
        a, b = (data.body(name) for name in robot.gripper)
        y = data.site(robot.tcp).xmat.reshape(3, 3)[:, 1]
        return max(0., abs(float((a.xpos-b.xpos) @ y))-2*self.pad)

    def _command(self, width, force):
        # The tendon averages the two driver angles. Scale the per-jaw
        # effort by the nominal motion of both pads per driver radian.
        return (np.interp(width, self.apertures[::-1], np.linspace(255, 0, 11)),
                force*self.max_width/self.swing)


class XArmGripper(LinkedFingers):
    apertures = (.088708, .081337, .073490, .065243, .056657, .047792,
                 .038713, .029485, .020175, .010849, .001637)
    pad, swing = .026003, .85


class Robotiq2F85(LinkedFingers):
    apertures = (.085152, .077863, .070144, .062043, .053612, .044903,
                 .035969, .026866, .017651, .008381, .001775)
    pad, swing = .0066, .8


class Wheels(interfaces.BaseDriver):
    """Planar velocity control of a wheeled base that turns on the spot, with ground-truth relative odometry."""
    max_linear, max_angular = .45, 1.5
    radius, near, laser = .31, .015, .22

    def __init__(self, sim):
        self._sim = sim
        self._ctrl = [sim.model.actuator(n).id for n in BASE_JOINTS]
        self._q = [sim.model.joint(n).qposadr[0] for n in BASE_JOINTS]
        self.stop()
        self.reset_odometry()

    def place(self, x, y, yaw=0., z=0.):
        d = self._sim.data
        d.qpos[self._q] = x, y, yaw
        if z:
            d.joint("base_z").qpos[0] = z
        mj.mj_forward(self._sim.model, d)
        self.reset_odometry()

    def set_velocity(self, linear, angular, sideways=0.):
        """Hold forward m/s and yaw rad/s until the next command. These wheels do not go sideways."""
        if not (abs(linear) <= self.max_linear and abs(angular) <= self.max_angular) or sideways:
            raise ValueError("Velocity exceeds the planar drive limits")
        self.velocity = linear, angular, 0.
        self.update()

    def update(self):
        linear, angular, _ = self.velocity
        yaw = self._sim.data.qpos[self._q[2]]
        self._sim.data.ctrl[self._ctrl] = linear*np.cos(yaw), linear*np.sin(yaw), angular

    def stop(self):
        """Brake."""
        self.set_velocity(0., 0.)

    def head_for(self, angle, distance):
        speed = min(self.max_linear, 2*distance) if abs(angle) < .25 else 0
        self.set_velocity(speed, np.clip(4*angle, -self.max_angular, self.max_angular))

    def settle(self, ahead, left, turn):
        if abs(turn) < .025:
            self.stop()
            return True
        self.set_velocity(0, np.clip(4*turn, -self.max_angular, self.max_angular))
        return False

    def reset_odometry(self):
        """Count from the present place."""
        self._origin = self._sim.data.qpos[self._q]

    def get_odometry(self):
        """Return (x, y, unwrapped yaw) in the frame at the last reset."""
        dx, dy, da = self._sim.data.qpos[self._q] - self._origin
        c, s = np.cos(self._origin[2]), np.sin(self._origin[2])
        return np.array([c*dx+s*dy, -s*dx+c*dy, da])


class Servos(interfaces.Joints, interfaces.Driver):
    """Joints that hold a position, each with an actuator of its own."""
    tolerance = .008
    names = ()

    def __init__(self, sim):
        self._sim = sim
        self.limits = np.array([sim.model.joint(n).range for n in self.names])
        self.target = self.get_positions()

    def get_positions(self):
        return [float(self._sim.data.joint(n).qpos[0]) for n in self.names]

    def set_positions(self, positions):
        """Start to move there, without waiting."""
        for name, position in zip(self.names, positions, strict=True):
            self._sim.data.actuator(name+"_position").ctrl[0] = position
        self.target = list(positions)

    def reached(self):
        return np.allclose(self.get_positions(), self.target, atol=self.tolerance)

    def measure(self):
        return np.array(self.get_positions())

    def stop(self):
        self.set_positions(self.get_positions())


class Head(Servos):
    names = ("head_1_joint", "head_2_joint")


class Torso(Servos):
    names = ("torso_lift_joint",)
