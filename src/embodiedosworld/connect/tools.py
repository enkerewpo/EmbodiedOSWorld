"""What an agent can do with a robot, however it asks: as a Python library, over MCP or in a shell.

Each tool is named after the Python method that does the same, so `robot.arm.move_tcp(…)` is the tool `move_tcp`.
"""
import base64
import io
import json
import math

import numpy as np
from PIL import Image

from ..camera import Camera
from ..episodes.hardware import Hardware, _pose_message, pb
from ..navigation import scan, waypoint
from ..robot import LONGEST_WAIT, Picture
from .depth import preview

HEAD = ("head_1_joint", "head_2_joint")
LIFT = ("torso_lift_joint",)
CALL_TICKS = 100
STILL_TICKS = 200
NEVER = 2**31-1


def number(low, high):
    return dict(type="number", minimum=float(low), maximum=float(high))


def vector(length):
    return dict(type="array", minItems=length, maxItems=length, items=number(-13, 13))


def catalog(sim):
    """The tools of one robot, as MCP lists them. Meters, radians, newtons and scalar-first quaternions."""
    tools = {}

    def add(name, description, **args):
        schema = dict(type="object", properties=args, required=list(args), additionalProperties=False)
        tools[name] = dict(name=name, description=description, inputSchema=schema)

    add("inbox", "Read the oldest unacknowledged user message, or null. Poll during work.")
    add("ack", "Acknowledge the message last read from inbox. Does not change motion.")
    add("state", "Read joint angles, limits, speeds, base-frame TCP pose, aperture and odometry"
        + (", and the satellite position." if sim.gnss else "."))
    camera = dict(type="string", enum=["external", "wrist"] + (["head"] if sim.base else []))
    add("capture", "Get RGB, axial depth PNG (uint16 mm, 0 missing), and a color depth preview "
        "with an inverse depth scale below (yellow near, blue far, meters). Use depth_point on this frame_tick. "
        "Optical axes right/down/forward.", camera=camera)
    add("depth_point", "Look up a pixel in the latest camera frame by frame_tick. Zero-based u right, "
        "v down from top left. Returns axial depth_m and xyz_m in the base frame at capture, "
        "both null if missing. Exclude the scale bar.", camera=camera,
        frame_tick=dict(type="integer", minimum=0, maximum=NEVER),
        u=dict(type="integer", minimum=0, maximum=Camera.width-1),
        v=dict(type="integer", minimum=0, maximum=Camera.height-1))
    add("move_joints", "Start arm motion in state joint order.",
        position_rad=vector(len(sim.robot.joints)), speed_rad_s=number(.01, 4))
    add("move_tcp", "Start moving the point between the fingertips in a straight line. Meters in the base frame, where "
        "x is ahead of the robot, y to its left and z up. wxyz is a unit quaternion, scalar first.",
        xyz_m=vector(3), wxyz=vector(4), speed_m_s=number(.01, 1))
    add("set_gripper", "Command jaw separation and force limit.",
        width_m=number(0, sim.gripper.max_width), force_n=number(.1, 40))
    if sim.base:
        add("navigate", "Navigate to a pose in start odometry using a rolling 6 m planar scan. Check status for blocked goals.",
            x_m=number(-100, 100), y_m=number(-100, 100), yaw_rad=number(-math.pi, math.pi))
        pan, tilt, lift = [number(*sim.model.joint(j).range) for j in HEAD+LIFT]
        add("turn_head", "Set head pan and tilt.", pan_rad=pan, tilt_rad=tilt)
        add("move_torso", "Set lift position.", height_m=lift)
    add("status", "Read latest motion state per device. A stalled device stands still before its goal, such as "
        "a gripper that holds something. Successful tools except wait advance time by 100 ms.")
    devices = ["arm", "gripper"] + (["base", "head", "torso"] if sim.base else [])
    add("wait", "Wait for the latest action on device (arm for move_tcp or move_joints, base for navigate) to finish, an unread "
        "inbox message, or timeout_ms of simulation time, whichever comes first. Returns reason, "
        "elapsed_ms and final action status. Read messages with inbox and ack separately.",
        device=dict(type="string", enum=devices), timeout_ms=dict(type="integer", minimum=1, maximum=LONGEST_WAIT))
    add("stop", "Stop base and hold measured positions for arm, gripper, head and lift.")
    return tools


def valid(schema, value):
    kind = schema["type"]
    if kind == "object":
        return (type(value) is dict and value.keys() == schema["properties"].keys()
                and all(valid(schema["properties"][k], v) for k, v in value.items()))
    if kind == "array":
        return (type(value) is list and len(value) == schema["minItems"]
                and all(valid(schema["items"], v) for v in value))
    if kind == "string":
        return value in schema["enum"]
    if kind == "integer" and type(value) is not int:
        return False
    return type(value) in (float, int) and schema["minimum"] <= value <= schema["maximum"]


def angle(x):
    return math.atan2(math.sin(x), math.cos(x))


def _text(data):
    return dict(type="text", text=json.dumps(data, allow_nan=False))


def _image(data):
    stream = io.BytesIO()
    Image.fromarray(data).save(stream, "PNG")
    return dict(type="image", mimeType="image/png", data=base64.b64encode(stream.getvalue()).decode())


def encode(value):
    """The result of a tool as MCP content."""
    if not isinstance(value, Picture):
        return [_text(value)]
    mm = np.rint(value.depth*1000).astype("uint16")
    color, scale = preview(mm)
    meta = dict(K=value.K.tolist(), T_base_camera=value.T.tolist(), frame_tick=value.tick,
                frame=value.frame, size=list(mm.shape[::-1]), distortion=[0.]*5, preview_range_m=scale,
                preview_scale="inverse_depth", missing_mm=0, order=["rgb8", "depth_mm_u16", "preview_rgb8"])
    return [_text(meta), _image(value.rgb), _image(mm), _image(color)]


class RobotTools:
    """One method per tool. Motions run on while the caller does something else."""
    end = NEVER

    def __init__(self, sim, robot, **episode):
        self.sim = sim
        sim.step(250)
        self.tools = catalog(sim)
        self.tick = 0
        self.pictures, self.jobs, self.transitions = {}, {}, []
        self._waypoint, self._rest = None, {}
        self.config = dict(robot=robot, physics_hz=1000, decision_ticks=CALL_TICKS, camera_ticks=CALL_TICKS,
                           task_ack_limit_ticks=0, end_tick=self.end)
        self.hw = Hardware(sim, dict(self.config, **episode), "lockstep")

    def answer(self, method, params):
        """Answer `tools/list` or `tools/call` of MCP. A refused call says why."""
        if method == "tools/list":
            return dict(tools=list(self.tools.values()))
        try:
            return dict(content=encode(self.use(params["name"], params.get("arguments", {}))))
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
            return dict(isError=True, content=[_text(str(error) if type(error) is ValueError else "Invalid request")])

    def use(self, name, args):
        """Call a tool. Looking and commanding take time, as on a real robot."""
        result = self.call(name, args)
        if name != "wait":
            self.advance(CALL_TICKS)
        return result

    def call(self, name, args):
        if self.tick >= self.end:
            raise ValueError("The time is up")
        if name not in self.tools:
            raise ValueError(f"This robot has no tool named {name}")
        schema = self.tools[name]["inputSchema"]
        if not valid(schema, args):
            raise ValueError(f"{name} does not accept {args}. Its arguments are {json.dumps(schema['properties'])}")
        return getattr(self, name)(**args)

    def advance(self, ticks):
        for _ in range(min(ticks, self.end-self.tick)):
            self.sim.step()
            self.tick += 1
            self.observe()
            if self.tick % 10 == 0:
                self.update()

    def observe(self):
        """Runs after every tick. A trial watches its rules here."""

    # Messages. Only a trial has a user who writes them.

    def unread(self):
        return False

    def inbox(self):
        return None

    def ack(self):
        raise ValueError("There is no message to confirm")

    # Sensors

    def state(self):
        sim = self.sim
        pose = _pose_message(sim)
        result = dict(position_rad=sim.arm.get_joint_positions().tolist(),
                      velocity_rad_s=sim.data.qvel[self.hw.dofs].tolist(),
                      limits_rad=sim.robot.limits, xyz_m=list(pose.xyz_m), wxyz=list(pose.wxyz),
                      width_m=sim.gripper.get_width(), max_width_m=sim.gripper.max_width)
        if sim.base:
            result.update(odometry_xy_yaw=sim.base.get_odometry().tolist(),
                          head_rad=self._positions(HEAD), torso_m=self._positions(LIFT)[0])
        if sim.gnss:
            result["gnss"] = sim.gnss.read()
        return result

    def capture(self, camera):
        cam = Camera(self.sim, "head_camera" if camera == "head" else camera)
        rgb, depth = cam.render(), cam.render(depth=True)
        model = self.sim.model
        far = model.vis.map.zfar*model.stat.extent
        seen = np.isfinite(depth) & (depth > 0) & (depth < far*(1-1e-5)) & (depth <= 65.535)
        # Whole millimeters, like a real depth camera.
        picture = Picture(rgb, np.rint(np.where(seen, depth, 0)*1000)/1000, cam.K.copy(),
                          cam.T_base_camera, "base", self.tick)
        self.pictures[camera] = picture
        return picture

    def depth_point(self, camera, frame_tick, u, v):
        picture = self.pictures.get(camera)
        if picture is None or frame_tick != picture.tick:
            raise ValueError("A newer picture has replaced that frame")
        xyz = picture.point(u, v)
        return dict(frame_tick=frame_tick, u=u, v=v, frame=picture.frame,
                    depth_m=None if xyz is None else float(picture.depth[v, u]),
                    xyz_m=None if xyz is None else xyz.tolist())

    def _positions(self, joints):
        return [float(self.sim.data.joint(j).qpos[0]) for j in joints]

    # Motions

    def move_joints(self, **target):
        return self._command("arm", target, "joints")

    def move_tcp(self, **target):
        return self._command("arm", target, "tcp")

    def set_gripper(self, **target):
        return self._command("gripper", target, "gripper")

    def navigate(self, x_m, y_m, yaw_rad):
        self._waypoint = None
        return self._start("base", [x_m, y_m, yaw_rad])

    def turn_head(self, pan_rad, tilt_rad):
        self._servo(HEAD, [pan_rad, tilt_rad])
        return self._start("head", [pan_rad, tilt_rad])

    def move_torso(self, height_m):
        self._servo(LIFT, [height_m])
        return self._start("torso", [height_m])

    def _servo(self, joints, positions):
        for joint, position in zip(joints, positions, strict=True):
            self.sim.data.actuator(joint+"_position").ctrl[0] = position

    def _command(self, device, target, kind):
        # A refused command takes no time, so the tick alone would not tell two commands apart.
        command = pb.Command(id=str(len(self.hw.seen)), target_tick=self.tick, expiry_tick=self.end)
        if kind == "tcp":
            command.tcp.pose.xyz_m.extend(target["xyz_m"])
            command.tcp.pose.wxyz.extend(target["wxyz"])
            command.tcp.speed_m_s = target["speed_m_s"]
        else:
            message = getattr(command, kind)
            for field, value in target.items():
                if isinstance(value, list):
                    getattr(message, field).extend(value)
                else:
                    setattr(message, field, value)
        self.hw.submit(command, self.tick, [])
        self.hw.apply(self.tick)
        if self.hw.receipts[-1].state != "applied":
            raise ValueError(f"The {device} cannot do that: {self.hw.receipts[-1].reason}")
        return self._start(device, target)

    def _start(self, device, target):
        self._finish(device, "superseded")
        self.jobs[device] = dict(status="running", started=self.tick, target=target)
        self._rest[device] = (self.tick, self._measure(device))
        if self.tick % 10 == 0:
            self.update(device)
        return "accepted"

    def _finish(self, device, status):
        job = self.jobs.get(device)
        if job and job["status"] == "running":
            job.update(status=status)
            self.transitions.append(dict(device=device, started=job["started"], tick=self.tick, status=status))

    def stop(self):
        sim = self.sim
        sim.arm.move_joints(np.clip(sim.arm.get_joint_positions(), *np.array(sim.robot.limits).T),
                            blocking=False)
        sim.gripper.set_width(np.clip(sim.gripper.get_width(), 0, sim.gripper.max_width))
        if sim.base:
            sim.base.stop()
            self._servo(HEAD+LIFT, self._positions(HEAD+LIFT))
        for device in self.jobs:
            self._finish(device, "stopped")
        return "hold requested"

    # Progress

    def status(self):
        return self.jobs

    def wait(self, device, timeout_ms):
        if device not in self.jobs:
            raise ValueError(f"Nothing was asked of the {device} yet")
        job = self.jobs[device]
        start = self.tick
        deadline = min(self.end, start+timeout_ms)
        # A message already queued during command acceptance must also wake us.
        while self.tick < deadline and job["status"] == "running" and not self.unread():
            self.advance(1)
        reason = "inbox" if self.unread() else "terminal" if job["status"] != "running" else "timeout"
        return dict(device=device, started=job["started"], status=job["status"],
                    reason=reason, elapsed_ms=self.tick-start)

    def update(self, device=None):
        for name, job in self.jobs.items():
            if (device and name != device) or job["status"] != "running":
                continue
            if name == "base":
                self._drive(*job["target"])
            elif self._reached(name, job["target"]):
                self._finish(name, "reached")
            elif self._stalled(name):
                self._finish(name, "stalled")

    def _measure(self, device):
        sim = self.sim
        if device == "arm":
            return sim.arm.get_joint_positions()
        if device == "gripper":
            # Tenfold, so that one threshold serves meters of opening and radians.
            return np.array([10*sim.gripper.get_width()])
        return np.array(self._positions(HEAD if device == "head" else LIFT)) if self.sim.base else None

    def _reached(self, device, target):
        if device == "gripper":
            return abs(self.sim.gripper.get_width()-target["width_m"]) < .002
        if device == "arm" and "wxyz" in target:
            tcp = _pose_message(self.sim)
            return (np.linalg.norm(np.subtract(tcp.xyz_m, target["xyz_m"])) < .005
                    and abs(np.dot(tcp.wxyz, target["wxyz"])) > .999)
        if device == "arm":
            return np.allclose(self._measure("arm"), target["position_rad"], atol=.01)
        return np.allclose(self._measure(device), target, atol=.008)

    def _stalled(self, device):
        """The plan has run out and nothing has moved for a while."""
        since, before = self._rest[device]
        now = self._measure(device)
        if (device == "arm" and self.sim.arm.moving) or np.max(np.abs(now-before)) > .002:
            self._rest[device] = (self.tick, now)
            return False
        return self.tick-since >= STILL_TICKS

    def _drive(self, goal_x, goal_y, goal_yaw):
        """Follow a short path around what the laser sees, then turn to the goal's direction."""
        base = self.sim.base
        x, y, yaw = base.get_odometry()
        distance = math.hypot(goal_x-x, goal_y-y)
        if distance > .015:
            if self._waypoint is None or self.tick % 200 == 0 or math.dist((x, y), self._waypoint) < .025:
                delta = waypoint(scan(self.sim, yaw), (goal_x-x, goal_y-y))
                if delta is None:
                    base.stop()
                    self._finish("base", "blocked")
                    return
                self._waypoint = x+delta[0], y+delta[1]
            error = angle(math.atan2(self._waypoint[1]-y, self._waypoint[0]-x)-yaw)
        else:
            error = angle(goal_yaw-yaw)
        if distance <= .015 and abs(error) < .025:
            base.stop()
            self._finish("base", "reached")
        else:
            speed = min(base.max_linear, 2*distance) if distance > .015 and abs(error) < .25 else 0
            base.set_velocity(speed, np.clip(4*error, -base.max_angular, base.max_angular))
