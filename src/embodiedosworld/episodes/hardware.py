"""Between the messages of world.proto and the devices of the robot. Only robot telemetry crosses the wire."""
from hashlib import sha256

import mujoco as mj
import numpy as np

from ..camera import Camera
from .. import sensors
from ..connect import world_pb2 as pb
from ..urdf import describe
from .faults import FAULTS

PROTOCOL = "embodiedosworld.v1"
DEVICES = dict(joints="arm", tcp="arm", trajectory="arm", gripper="gripper", base="base", head="head", torso="torso")
SWEEP_TICKS = 100  # between two scans of a lidar


def _calibration(cam):
    fixed = cam.name == "external"
    transform = cam.T_world_camera if fixed else cam.T_base_camera
    return pb.Calibration(name=cam.name, width=cam.width, height=cam.height,
                          k=cam.K.ravel(), frame="world" if fixed else "base",
                          transform=transform.ravel())


def _pose_message(sim):
    position, quaternion = sim.in_base(*sim.arm.get_tcp_pose())
    return pb.Pose(xyz_m=position, wxyz=quaternion)


class Hardware:
    def __init__(self, sim, cfg, clock, every_camera=False):
        self.sim = sim
        self.capture = self.views = None
        self.cameras = (list(sim.cameras.values()) if every_camera else
                        [c for c in (sim.camera, sim.wrist or sim.cameras.get("head")) if c])
        self.pending, self.seen, self.expiry, self.receipts = [], {}, {}, []
        self.pictures = {}
        self.begun = {}  # the tick of the first command for each device
        self.slip = np.zeros(3)
        robot = sim.robot
        profile = pb.RobotProfile(
            robot=cfg["robot"], base_frame=robot.base, tcp_frame=robot.tcp,
            joints=[pb.Joint(name=j, lower_rad=max(lo, -4*np.pi), upper_rad=min(hi, 4*np.pi))
                    for j, (lo, hi) in zip(robot.joints, robot.limits)],
            cameras=[_calibration(c) for c in self.cameras],
            max_width_m=sim.gripper.max_width if sim.gripper else 0,
            max_force_n=sim.gripper.max_force if sim.gripper else 0,
            max_linear_m_s=sim.base.max_linear if sim.base else 0,
            max_angular_rad_s=sim.base.max_angular if sim.base else 0,
            physics_hz=cfg["physics_hz"], decision_ticks=cfg["decision_ticks"],
            camera_ticks=cfg["camera_ticks"], max_joint_speed_rad_s=sim.arm.max_speed if sim.arm else 0,
            max_tcp_speed_m_s=1, min_joint_speed_rad_s=.01, min_tcp_speed_m_s=.01,
            max_tcp_distance_m=sim.arm.max_distance if sim.arm else 0)
        digest = sha256(profile.SerializeToString(deterministic=True)).hexdigest()
        self.hello = pb.Hello(protocol=PROTOCOL, profile=profile, profile_sha256=digest,
                              clock=clock, end_tick=cfg["end_tick"],
                              task_ack_limit_ticks=cfg["task_ack_limit_ticks"])
        self.hello.urdf, names, self.hello.srdf = describe(sim)
        self.hello.urdf_joints.extend(names)
        if sim.base:
            self.hello.base_height_m = sim.base.stands
        joints = [sim.model.joint(n) for n in names]
        self._q, self._v = [j.qposadr[0] for j in joints], [j.dofadr[0] for j in joints]
        self._start_z = sim.data.body(robot.base).xpos[2]
        self.extra, self._sweep = {}, 0
        self._lidar = cfg.get("lidar", "16-ring")

    def send(self, names):
        """Add sensors that the client asked for."""
        sim = self.sim
        kinds = dict(joints=lambda: True, imu=lambda: sensors.Imu(sim))
        if sim.base:
            lidar = sensors.Lidar(sim, self._lidar)
            kinds.update(scan=lambda: lidar, points=lambda: lidar)
        cameras = {c.name: c for c in sim.cameras.values()}
        for name in names:
            if name in cameras:
                if cameras[name] not in self.cameras:
                    if self.capture:
                        raise ValueError("In real time, only the default cameras are available")
                    self.cameras.append(cameras[name])
            elif name in kinds:
                self.extra[name] = kinds[name]()
            else:
                raise ValueError(f"This robot has no sensor named {name}")

    def _base(self):
        """Pose and velocity of the base. Drift moves only the position."""
        sim, body = self.sim, self.sim.model.body(self.sim.robot.base).id
        x, y, yaw = self.odometry()
        r, motion = sim.data.xmat[body].reshape(3, 3), np.empty(6)
        mj.mj_objectVelocity(sim.model, sim.data, mj.mjtObj.mjOBJ_XBODY, body, motion, 1)
        return pb.Odometry(x_m=x, y_m=y, yaw_rad=yaw, z_m=sim.data.xpos[body, 2]-self._start_z,
                           roll_rad=np.arctan2(r[2, 1], r[2, 2]), pitch_rad=-np.arcsin(np.clip(r[2, 0], -1, 1)),
                           linear_m_s=motion[3], lateral_m_s=motion[4], angular_rad_s=motion[2])

    def _add_extra(self, frame, tick):
        sim, extra = self.sim, self.extra
        if "joints" in extra:
            frame.joint_position.extend(sim.data.qpos[self._q])
            frame.joint_velocity.extend(sim.data.qvel[self._v])
        if "imu" in extra:
            quaternion, turning, force = extra["imu"].read()
            frame.imu.CopyFrom(pb.Imu(wxyz=quaternion, angular_rad_s=turning, linear_m_s2=force))
        if tick < self._sweep:
            return
        self._sweep = tick-tick % SWEEP_TICKS+SWEEP_TICKS
        if lidar := extra.get("scan"):
            low, high = sensors.SCAN_RANGE
            frame.scan.CopyFrom(pb.Scan(
                xyz_m=lidar.mount, leveled=lidar.level, angle_min_rad=-np.pi, angle_step_rad=2*np.pi/sensors.SCAN_BEAMS,
                range_min_m=low, range_max_m=high, range_m=lidar.scan()))
        if lidar := extra.get("points"):
            frame.points.CopyFrom(pb.Points(xyz_m=lidar.mount, xyz_f32_le=lidar.cloud().astype("<f4").tobytes()))

    def odometry(self):
        return self.sim.base.get_odometry() + self.slip

    def replaced(self, faults):
        """What each faulty camera sends in place of a new picture."""
        return {e["device"]: picture(self.pictures.get(e["device"])) for e in faults
                if (picture := FAULTS[e["mode"]].picture)}

    def sensors(self, tick, faults):
        sim = self.sim
        frame = pb.SensorFrame(capture_tick=tick, delivery_tick=tick)
        if sim.arm:
            frame.position_rad.extend(sim.arm.get_joint_positions())
            frame.velocity_rad_s.extend(sim.arm.get_joint_velocities())
            frame.tcp.CopyFrom(_pose_message(sim))
        if sim.gripper:
            frame.width_m = sim.gripper.get_width()
        if sim.base:
            frame.odometry.CopyFrom(self._base())
        if sim.gnss:
            seen = sim.gnss.read()
            frame.gnss.CopyFrom(pb.Gnss(
                fix=seen["fix"], satellites=seen["satellites"], latitude_deg=seen.get("latitude", 0),
                longitude_deg=seen.get("longitude", 0), altitude_m=seen.get("altitude_m", 0),
                accuracy_m=seen.get("accuracy_m", 0)))
        self._add_extra(frame, tick)
        if self.views and tick % self.hello.profile.camera_ticks == 0:
            for name, rgb in self.views.draw().items():
                frame.images.add(calibration=pb.Calibration(name=name), valid=True, rgb8=rgb)
        elif tick % self.hello.profile.camera_ticks == 0:
            replaced = self.replaced(faults)
            if self.capture and tick:
                names = [c.name for c in self.cameras if c.name not in replaced]
                self.capture.start(sim.data, names)
            if not self.capture:
                live = (cam for cam in self.cameras if cam.name not in replaced)
                images = Camera.render_group(live)
            for cam in self.cameras:
                last = replaced.get(cam.name)
                valid = cam.name not in replaced or last is not None
                image = frame.images.add(calibration=_calibration(cam), valid=valid)
                if last is not None:
                    image.rgb8, image.depth_f32_le = last.rgb8, last.depth_f32_le
                elif valid and not self.capture:
                    rgb, depth = images[cam.name]
                    image.rgb8 = rgb.tobytes()
                    image.depth_f32_le = depth.astype("<f4", copy=False).tobytes()
                    self.pictures[cam.name] = image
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
        due += max((delay(e) for e in faults if e["device"] == DEVICES[kind]
                    and (delay := FAULTS[e["mode"]].delay)), default=0)
        self.pending.append((due, cmd))
        self._receipt(cmd, tick, "accepted")

    def _stop(self, device):
        # A closed grip is already still, and a new target would release the object.
        if device != "gripper" or not self.sim.gripper.holds():
            self.sim.devices[device].stop()

    def stall(self, device):
        """End the motion in progress and refuse commands that start in this tick."""
        self.stalled.add(device)
        if device in self.expiry:
            self._stop(device)
            del self.expiry[device]

    def apply(self, tick, faults=()):
        self.stalled = set()
        for e in faults:
            if FAULTS[e["mode"]].tick:
                FAULTS[e["mode"]].tick(self, e)
        for device, end in list(self.expiry.items()):
            if tick >= end:
                self._stop(device)
                del self.expiry[device]
        queued, self.pending = self.pending, []
        for due, cmd in queued:
            if tick >= min(cmd.expiry_tick, self.hello.end_tick):
                self._receipt(cmd, tick, "expired")
            elif tick < due:
                self.pending.append((due, cmd))
            elif DEVICES[cmd.WhichOneof("target")] in self.stalled:
                self._receipt(cmd, tick, "rejected", "device fault")
            else:
                try:
                    self._execute(cmd)
                except ValueError:
                    self._receipt(cmd, tick, "rejected", "unsupported or infeasible target")
                else:
                    self.begun.setdefault(DEVICES[cmd.WhichOneof("target")], tick)
                    self._receipt(cmd, tick, "applied")

    def _execute(self, cmd):
        sim = self.sim
        kind = cmd.WhichOneof("target")
        target = getattr(cmd, kind)
        profile = self.hello.profile
        if DEVICES[kind] not in sim.devices:
            raise ValueError
        if kind == "base":
            sim.base.set_velocity(target.linear_m_s, target.angular_rad_s, target.lateral_m_s)
            self.expiry["base"] = cmd.expiry_tick
        elif kind == "gripper":
            if not 0 < target.force_n <= profile.max_force_n:
                raise ValueError
            sim.gripper.set_width(target.width_m, target.force_n)
            self.expiry["gripper"] = np.inf
        elif kind in ("head", "torso"):
            device, (low, high) = sim.devices[kind], sim.devices[kind].limits.T
            q = np.array(target.position)
            if q.shape != low.shape or not (q >= low).all() or not (q <= high).all():
                raise ValueError
            device.set_positions(q.tolist())
        elif kind == "trajectory":
            n = len(profile.joints)
            if len(target.position_rad) != n*len(target.time_s):
                raise ValueError
            sim.arm.follow(np.reshape(target.position_rad, (-1, n)), target.time_s)
            self.expiry["arm"] = cmd.expiry_tick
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
            sim.arm.move_tcp(*sim.in_world(np.array(pose.xyz_m), pose.wxyz), target.speed_m_s, blocking=False)
            self.expiry["arm"] = cmd.expiry_tick
