"""Public device boundary. Only robot telemetry crosses the wire."""
from hashlib import sha256

import mujoco as mj
import numpy as np

from . import world_pb2 as pb
from .camera import _pose

PROTOCOL = "embodiedosworld.v1"


def _calibration(cam):
    fixed = cam.name == "external"
    transform = cam.T_world_camera if fixed else cam.T_base_camera
    return pb.Calibration(name=cam.name, width=cam.width, height=cam.height,
                          k=cam.K.ravel(), frame="world" if fixed else "base",
                          transform=transform.ravel())


def _pose_message(sim):
    site = sim.data.site(sim.robot.tcp)
    transform = np.linalg.inv(_pose(sim.data.body(sim.robot.base))) @ _pose(site)
    quat = np.empty(4)
    mj.mju_mat2Quat(quat, transform[:3, :3].flatten())
    return pb.Pose(xyz_m=transform[:3, 3], wxyz=quat)


class Hardware:
    def __init__(self, sim, cfg, clock):
        self.sim = sim
        self.capture = None
        self.cameras = (sim.camera, sim.wrist)
        self.pending, self.seen, self.expiry, self.receipts = [], {}, {}, []
        robot = sim.robot
        self.dofs = [sim.model.joint(j).dofadr[0] for j in robot.joints]
        profile = pb.RobotProfile(
            robot=cfg["robot"], base_frame=robot.base, tcp_frame=robot.tcp,
            joints=[pb.Joint(name=j, lower_rad=max(lo, -4*np.pi), upper_rad=min(hi, 4*np.pi))
                    for j, (lo, hi) in zip(robot.joints, robot.limits)],
            cameras=[_calibration(c) for c in self.cameras],
            max_width_m=sim.gripper.max_width, max_force_n=40,
            max_linear_m_s=sim.base.max_linear if sim.base else 0,
            max_angular_rad_s=sim.base.max_angular if sim.base else 0,
            physics_hz=cfg["physics_hz"], decision_ticks=cfg["decision_ticks"],
            camera_ticks=cfg["camera_ticks"], max_joint_speed_rad_s=4,
            max_tcp_speed_m_s=1, min_joint_speed_rad_s=.01, min_tcp_speed_m_s=.01,
            max_tcp_distance_m=2.5)
        digest = sha256(profile.SerializeToString(deterministic=True)).hexdigest()
        self.hello = pb.Hello(protocol=PROTOCOL, profile=profile, profile_sha256=digest,
                              clock=clock, end_tick=cfg["end_tick"],
                              task_ack_limit_ticks=cfg["task_ack_limit_ticks"])

    def sensors(self, tick, faults):
        sim = self.sim
        frame = pb.SensorFrame(capture_tick=tick, delivery_tick=tick,
                               position_rad=sim.arm.get_joint_positions(),
                               velocity_rad_s=sim.data.qvel[self.dofs],
                               tcp=_pose_message(sim), width_m=sim.gripper.get_width())
        if sim.base:
            x, y, yaw = sim.base.get_odometry()
            frame.odometry.CopyFrom(pb.Odometry(x_m=x, y_m=y, yaw_rad=yaw))
        if tick % self.hello.profile.camera_ticks == 0:
            missing = {e["device"] for e in faults}
            if self.capture and tick:
                names = [c.name for c in self.cameras if c.name not in missing]
                self.capture.start(sim.data, names)
            for cam in self.cameras:
                valid = cam.name not in missing
                image = frame.images.add(calibration=_calibration(cam), valid=valid)
                if valid and not self.capture:
                    rgb, depth, _, _ = cam.capture()
                    image.rgb8 = rgb.tobytes()
                    image.depth_f32_le = depth.astype("<f4", copy=False).tobytes()
        return frame

    def _receipt(self, cmd, tick, state, reason=""):
        receipt = pb.Receipt(id=cmd.id, tick=tick, state=state, reason=reason)
        self.receipts.append(receipt)
        self.seen[cmd.id] = receipt

    def submit(self, cmd, tick, faults):
        if cmd.id in self.seen:
            self.receipts.append(self.seen[cmd.id])
            return
        kind = cmd.WhichOneof("target")
        due = cmd.target_tick
        if not cmd.id or not kind or due >= cmd.expiry_tick or due >= self.hello.end_tick:
            return self._receipt(cmd, tick, "rejected", "invalid command or window")
        if due < tick:
            return self._receipt(cmd, tick, "expired", "missed target tick")
        if kind == "base":
            due += max((e["delay_ticks"] for e in faults if e["device"] == "base"), default=0)
        self.pending.append((due, cmd))
        self._receipt(cmd, tick, "accepted")

    def apply(self, tick):
        for device, end in list(self.expiry.items()):
            if tick >= end:
                if device == "base":
                    self.sim.base.stop()
                elif device == "arm":
                    arm = self.sim.arm
                    lo, hi = np.array(self.sim.robot.limits).T
                    arm.move_joints(np.clip(arm.get_joint_positions(), lo, hi), blocking=False)
                del self.expiry[device]
        queued, self.pending = self.pending, []
        for due, cmd in queued:
            if tick >= min(cmd.expiry_tick, self.hello.end_tick):
                self._receipt(cmd, tick, "expired")
            elif tick < due:
                self.pending.append((due, cmd))
            else:
                try:
                    self._execute(cmd)
                except ValueError:
                    self._receipt(cmd, tick, "rejected", "unsupported or infeasible target")
                else:
                    self._receipt(cmd, tick, "applied")

    def _execute(self, cmd):
        sim = self.sim
        kind = cmd.WhichOneof("target")
        target = getattr(cmd, kind)
        profile = self.hello.profile
        if kind == "base":
            if not sim.base:
                raise ValueError
            sim.base.set_velocity(target.linear_m_s, target.angular_rad_s)
            self.expiry["base"] = cmd.expiry_tick
        elif kind == "gripper":
            if not 0 < target.force_n <= profile.max_force_n:
                raise ValueError
            sim.gripper.set_width(target.width_m, target.force_n)
        elif kind == "joints":
            if (not profile.min_joint_speed_rad_s <= target.speed_rad_s <= profile.max_joint_speed_rad_s
                    or len(target.position_rad) != len(profile.joints)
                    or any(not j.lower_rad <= q <= j.upper_rad
                           for j, q in zip(profile.joints, target.position_rad))):
                raise ValueError
            sim.arm.move_joints(target.position_rad, target.speed_rad_s, blocking=False)
            self.expiry["arm"] = cmd.expiry_tick
        else:
            pose = target.pose
            if (len(pose.xyz_m) != 3 or len(pose.wxyz) != 4
                    or not profile.min_tcp_speed_m_s <= target.speed_m_s <= profile.max_tcp_speed_m_s
                    or not np.linalg.norm(pose.xyz_m) <= profile.max_tcp_distance_m
                    or not abs(np.linalg.norm(pose.wxyz)-1) < .001):
                raise ValueError
            base = sim.data.body(sim.robot.base)
            xyz = base.xpos + base.xmat.reshape(3, 3) @ pose.xyz_m
            quat = np.empty(4)
            mj.mju_mulQuat(quat, base.xquat, np.asarray(pose.wxyz))
            sim.arm.move_tcp(xyz, quat, target.speed_m_s, blocking=False)
            self.expiry["arm"] = cmd.expiry_tick
