"""The whole world behind a robot: physics, blocks, cameras and true positions, for tests and training.

Positions are meters in the world frame and quaternions are scalar first. docs/coordinates.md says where zero is.
"""
import mujoco as mj
import numpy as np

from .scenes import files
from .blocks import Running
from .camera import Camera
from .gnss import Receiver
from .robots import ROBOTS
from .scenes.compose import _liquid_options, build
from .robots.grippers import BASE_JOINTS


class Simulation:
    """A scene with one robot in it, which you step yourself.

    `model` and `data` are those of MuJoCo. `blocks["office"]` is a block of the scene, with its `state`.
    Options are `scene`, a file or a built-in name, `kitchen`, `liquid` and `camera_width`.
    """

    def __init__(self, name="panda", *, liquid=None, camera_width=None, **options):
        params = _liquid_options(liquid, options.get("particles"))
        if str(options.get("scene")).endswith(".json"):
            options["scene"] = files.read(options["scene"])
        if camera_width is not None and (type(camera_width) is not int or
                                         not 8 <= camera_width <= 640 or camera_width % 8):
            raise ValueError("camera_width must be a multiple of 8 in [8, 640]")
        self.camera_width = camera_width
        self.domain = options.get("domain")
        self.robot = ROBOTS[name]
        blocks = []
        self.model, self.data = build(name, blocks=blocks, **options)
        self.blocks = Running(blocks, self.model, self.data)
        self._renderer = None
        self._motion = iter(())
        self.arm = Arm(self)
        self.base = Base(self) if self.robot.hand == "tiago" else None
        self.gripper = Gripper(self)
        self.camera = Camera(self, "external")
        self.wrist = Camera(self, "wrist")
        site = options["scene"].get("gnss") if isinstance(options.get("scene"), dict) else None
        self.gnss = Receiver(self, **site) if site else None
        self.on_step = None
        self.before_step = None
        self.liquid = None
        if params is not None:
            from .liquid import Liquid
            self.liquid = Liquid(self.model, self.data, **params)

    def _advance(self, steps):
        for _ in range(steps):
            q = next(self._motion, None)
            self.arm.moving = q is not None
            if self.arm.moving:
                self.data.ctrl[self.arm._ctrl] = q
            if self.base is not None:
                self.base._update()
            if self.before_step is not None:
                self.before_step()
            self.blocks.step()
            if self.liquid is None:
                mj.mj_step(self.model, self.data)
            else:
                self.liquid.step()
            if self.gnss is not None:
                self.gnss.step()
            if self.on_step is not None:
                self.on_step()

    def step(self, steps=1):
        """Let this many milliseconds pass."""
        self._advance(steps)
        mj.mj_forward(self.model, self.data)

    def close(self):
        if self.liquid is not None:
            self.liquid.close()
            self.liquid = None
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Base:
    """TIAGo planar velocity control and ground-truth relative odometry."""
    max_linear = .45
    max_angular = 1.5

    def __init__(self, sim):
        self._sim = sim
        self._ctrl = [sim.model.actuator(n).id for n in BASE_JOINTS]
        self._q = [sim.model.joint(n).qposadr[0] for n in BASE_JOINTS]
        self.stop()
        self.reset_odometry()

    def set_velocity(self, linear, angular):
        """Hold forward m/s and yaw rad/s until the next command."""
        if not (abs(linear) <= self.max_linear and abs(angular) <= self.max_angular):
            raise ValueError("Velocity exceeds the planar drive limits")
        self._linear, self._angular = linear, angular
        self._update()

    def _update(self):
        yaw = self._sim.data.qpos[self._q[2]]
        self._sim.data.ctrl[self._ctrl] = (self._linear*np.cos(yaw),
                                          self._linear*np.sin(yaw), self._angular)

    def stop(self):
        """Brake."""
        self.set_velocity(0., 0.)

    def reset_odometry(self):
        """Count from the present place."""
        self._origin = self._sim.data.qpos[self._q]

    def get_odometry(self):
        """Return (x, y, unwrapped yaw) in the frame at the last reset."""
        dx, dy, da = self._sim.data.qpos[self._q] - self._origin
        c, s = np.cos(self._origin[2]), np.sin(self._origin[2])
        return np.array([c*dx+s*dy, -s*dx+c*dy, da])


# Empty-hand apertures at 0, 10, ..., 100% driver command, measured at
# home after 800 steps per sample. The four-bar linkages are nonlinear.
_APERTURES = {
    "xarm": (.088708, .081337, .073490, .065243, .056657, .047792,
             .038713, .029485, .020175, .010849, .001637),
    "2f85": (.085152, .077863, .070144, .062043, .053612, .044903,
             .035969, .026866, .017651, .008381, .001775),
}
_DRIVER_CTRL = np.linspace(255, 0, 11)


class Gripper:
    def __init__(self, sim):
        self._sim = sim
        self._ctrl = [sim.model.actuator(n).id for n in sim.robot.actuators]
        if sim.robot.hand not in _APERTURES:
            self._slides = [sim.model.jnt_qposadr[sim.model.body(name).jntadr[0]]
                            for name in sim.robot.gripper]
        self.max_width = sim.robot.max_width
        self.target = None

    def get_width(self):
        """Measured opening between the inner pad faces, in meters."""
        sim = self._sim
        if sim.robot.hand in _APERTURES:
            a, b = (sim.data.body(name) for name in sim.robot.gripper)
            y = sim.data.site(sim.robot.tcp).xmat.reshape(3, 3)[:, 1]
            offset = .0066 if sim.robot.hand == "2f85" else .026003
            return max(0., abs(float((a.xpos-b.xpos) @ y))-2*offset)
        return float(np.abs(sim.data.qpos[self._slides]).sum())

    def set_width(self, width, force=14):
        """Set a nonblocking aperture target with a nominal per-jaw force cap."""
        if not (0 <= width <= self.max_width and 0 < force < np.inf):
            raise ValueError("Invalid gripper width or force")
        sim = self._sim
        hand = sim.robot.hand
        if hand in _APERTURES:
            # The tendon averages the two driver angles. Scale the per-jaw
            # effort by the nominal motion of both pads per driver radian.
            limit = force*self.max_width/(.8 if hand == "2f85" else .85)
            ctrl = np.interp(width, _APERTURES[hand][::-1], _DRIVER_CTRL)
        else:
            limit = force if hand == "tiago" else 2*force
            ctrl = 255*width/self.max_width if hand == "panda" else width/2
        sim.model.actuator_forcerange[self._ctrl] = [-limit, limit]
        sim.data.ctrl[self._ctrl] = ctrl
        self.target = (float(width), float(force))

    def _drive(self, width, force):
        start = np.clip(self.get_width(), 0, self.max_width)
        for u in np.linspace(0, 1, 200):
            self.set_width(start + (width-start)*u*u*(3-2*u), force)
            self._sim._advance(1)
        self._sim.step(200)

    def open(self):
        """Open all the way and wait."""
        self._drive(self.max_width, 20)

    def close(self, force=14):
        """Close and wait. True if something keeps the fingers apart."""
        self._drive(0, force)
        return self.get_width() > .004


class Arm:
    def __init__(self, sim):
        self._sim = sim
        self._q = [sim.model.joint(n).qposadr[0] for n in sim.robot.joints]
        self._ctrl = [sim.model.actuator(n).id for n in sim.robot.joints]
        self.joint_target = sim.data.ctrl[self._ctrl].copy()
        self.tcp_target = None
        self.moving = False

    def get_joint_positions(self):
        """Radians, from the base to the hand."""
        return self._sim.data.qpos[self._q]

    def get_tcp_pose(self):
        """Position and quaternion of the point between the fingertips."""
        site = self._sim.data.site(self._sim.robot.tcp)
        quat = np.empty(4)
        mj.mju_mat2Quat(quat, site.xmat)
        return site.xpos.copy(), quat

    def _execute(self, path, duration, blocking, tcp_target=None):
        sim = self._sim
        dt = sim.model.opt.timestep
        n = max(1, int(np.ceil(1.5*duration/dt)))
        u = np.linspace(0, 1, n+1)[1:]
        t = u*u*(3-2*u)
        knots = np.linspace(0, 1, len(path))
        sim._motion = iter(np.column_stack([np.interp(t, knots, q) for q in np.array(path).T]))
        self.joint_target = np.array(path[-1], copy=True)
        self.moving = True
        self.tcp_target = tcp_target
        if blocking:
            sim.step(n + round(.22/dt))

    def move_joints(self, q, speed=1., blocking=True):
        """Command a joint trajectory with peak speed in rad/s."""
        q = np.asarray(q, dtype=float)
        start = self.get_joint_positions()
        lo, hi = np.array(self._sim.robot.limits).T
        if (q.shape != start.shape or not np.isfinite(q).all() or
                np.any(q < lo) or np.any(q > hi) or not 0 < speed < np.inf):
            raise ValueError("Invalid joint target or speed")
        self._execute([start, q], np.max(abs(q-start))/speed, blocking)

    def move_tcp(self, position, quaternion=None, speed=.2, blocking=True):
        """Move the fingertips in a straight line. Without a quaternion the hand keeps its direction."""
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
        dofs = [m.joint(j).dofadr[0] for j in sim.robot.joints]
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
                G = qp.G[:, dofs]
                active = G.any(axis=1)
                dq = solve_qp(qp.P[np.ix_(dofs, dofs)], qp.q[dofs],
                              G[active], qp.h[active], solver="daqp")
                if dq is None:
                    raise ValueError("No feasible IK step")
                delta = np.zeros(m.nv)
                delta[dofs] = dq
                cfg.integrate_inplace(delta, 1.)
            else:
                raise ValueError(f"Unreachable or obstructed TCP waypoint at {t:.2f}")
            path.append(cfg.q[self._q])
        self._execute(path, max(distance/speed, angle/1.5), blocking,
                      np.r_[p, q/np.linalg.norm(q)])
