"""World-frame control. Quaternions are scalar first."""
import mujoco as mj
import numpy as np

from .camera import Camera
from .robots import ROBOTS
from .scene import build


class Simulation:
    def __init__(self, name="panda", **options):
        self.robot = ROBOTS[name]
        self.model, self.data = build(name, **options)
        self._renderer = None
        self._motion = iter(())
        self.arm = Arm(self)
        self.gripper = Gripper(self)
        self.camera = Camera(self, "external")
        self.wrist = Camera(self, "wrist")

    def _advance(self, steps):
        for _ in range(steps):
            q = next(self._motion, None)
            if q is not None:
                self.data.ctrl[self.arm._ctrl] = q
            mj.mj_step(self.model, self.data)

    def step(self, steps=1):
        self._advance(steps)
        mj.mj_forward(self.model, self.data)

    def close(self):
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Gripper:
    def __init__(self, sim):
        self._sim = sim
        self._ctrl = [sim.model.actuator(n).id for n in sim.robot.gripper]

    def get_width(self):
        return float(sum(self._sim.data.joint(n).qpos[0] for n in self._sim.robot.gripper))

    def _drive(self, width, force):
        if not np.isfinite(force) or force <= 0:
            raise ValueError("Force must be positive")
        sim = self._sim
        sim.model.actuator_forcerange[self._ctrl] = [-force, force]
        start = self.get_width()
        for u in np.linspace(0, 1, 200):
            sim.data.ctrl[self._ctrl] = (start + (width-start)*u*u*(3-2*u))/2
            sim._advance(1)
        sim.step(100)

    def open(self):
        self._drive(.09, 20)

    def close(self, force=14):
        """Limit closing effort in newtons per jaw."""
        self._drive(0, force)


class Arm:
    def __init__(self, sim):
        self._sim = sim
        self._q = [sim.model.joint(n).qposadr[0] for n in sim.robot.joints]
        self._ctrl = [sim.model.actuator(n).id for n in sim.robot.joints]

    def get_joint_positions(self):
        return self._sim.data.qpos[self._q]

    def get_tcp_pose(self):
        site = self._sim.data.site(self._sim.robot.tcp)
        quat = np.empty(4)
        mj.mju_mat2Quat(quat, site.xmat)
        return site.xpos.copy(), quat

    def _execute(self, path, duration, blocking):
        sim = self._sim
        dt = sim.model.opt.timestep
        n = max(1, int(np.ceil(1.5*duration/dt)))
        u = np.linspace(0, 1, n+1)[1:]
        t = u*u*(3-2*u)
        knots = np.linspace(0, 1, len(path))
        sim._motion = iter(np.column_stack([np.interp(t, knots, q) for q in np.array(path).T]))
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

    def move_tcp(self, position, quaternion, speed=.2, blocking=True):
        """Plan Cartesian waypoints with mink, then track through position servos."""
        import mink
        from qpsolvers import solve_qp

        sim = self._sim
        m = sim.model
        p0, q0 = self.get_tcp_pose()
        p = np.asarray(position, dtype=float)
        q = np.asarray(quaternion, dtype=float)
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
        arm_bodies.update(m.body(j).id for j in (*sim.robot.gripper, "palm"))
        moving = [i for i, b in enumerate(m.geom_bodyid) if b in arm_bodies]
        limits = [mink.ConfigurationLimit(m), mink.CollisionAvoidanceLimit(
            m, [(moving, ["table", "floor"])], minimum_distance_from_collisions=.004)]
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
        self._execute(path, max(distance/speed, angle/1.5), blocking)
