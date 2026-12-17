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
from ..navigation import scan, waypoint
from ..robot import LONGEST_WAIT, Picture
from .depth import preview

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
    parts = [text for text, device in (("joint angles, limits, speeds, base-frame TCP pose", sim.arm),
                                       ("aperture", sim.gripper), ("odometry", sim.base),
                                       ("the satellite position", sim.gnss)) if device]
    add("state", f"Read {', '.join(parts)}.")
    camera = dict(type="string", enum=list(sim.cameras))
    add("capture", "Get RGB, axial depth PNG (uint16 mm, 0 missing), and a color depth preview "
        "with an inverse depth scale below (yellow near, blue far, meters). Use depth_point on this frame_tick. "
        "Optical axes right/down/forward.", camera=camera)
    add("depth_point", "Look up a pixel in the latest camera frame by frame_tick. Zero-based u right, "
        "v down from top left. Returns axial depth_m and xyz_m in the base frame at capture, "
        "both null if missing. Exclude the scale bar.", camera=camera,
        frame_tick=dict(type="integer", minimum=0, maximum=NEVER),
        u=dict(type="integer", minimum=0, maximum=Camera.width-1),
        v=dict(type="integer", minimum=0, maximum=Camera.height-1))
    if sim.arm:
        add("move_joints", "Start arm motion in state joint order.",
            position_rad=vector(len(sim.arm.names)), speed_rad_s=number(.01, sim.arm.max_speed))
        add("move_tcp", "Start moving the point between the fingertips in a straight line. Meters in the base frame, "
            "where x is ahead of the robot, y to its left and z up. wxyz is a unit quaternion, scalar first.",
            xyz_m=vector(3), wxyz=vector(4), speed_m_s=number(.01, 1))
    if sim.gripper:
        add("set_gripper", "Command jaw separation and force limit.",
            width_m=number(0, sim.gripper.max_width), force_n=number(.1, sim.gripper.max_force))
    if base := sim.base:
        add("move_base", "Move at a constant speed for a while, without looking. Positive is ahead, turning left and "
            "to the left. Ramps, steps and stairs need this, because the scan of navigate takes them for walls.",
            linear_m_s=number(-base.max_linear, base.max_linear),
            angular_rad_s=number(-base.max_angular, base.max_angular),
            sideways_m_s=number(-base.max_sideways, base.max_sideways), seconds=number(.1, LONGEST_WAIT/1000))
        add("navigate", "Navigate to a pose in start odometry around what a planar laser scan of 6 m sees. Blocked means that the goal "
            "or every way to it is taken, also by a ramp. Check status.",
            x_m=number(-100, 100), y_m=number(-100, 100), yaw_rad=number(-math.pi, math.pi))
    if sim.head:
        pan, tilt = (number(*limits) for limits in sim.head.limits)
        add("turn_head", "Set head pan and tilt.", pan_rad=pan, tilt_rad=tilt)
    if sim.torso:
        add("move_torso", "Set lift position.", height_m=number(*sim.torso.limits[0]))
    add("status", "Read latest motion state per device. A stalled device stands still before its goal, such as "
        "a gripper that holds something. Successful tools except wait advance time by 100 ms.")
    add("wait", "Wait for the latest action on device (arm for move_tcp or move_joints, base for navigate) to finish, an unread "
        "inbox message, or timeout_ms of simulation time, whichever comes first. Returns reason, "
        "elapsed_ms and final action status. Read messages with inbox and ack separately.",
        device=dict(type="string", enum=list(sim.devices)), timeout_ms=dict(type="integer", minimum=1, maximum=LONGEST_WAIT))
    add("stop", "Stop everything and hold still.")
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

    def __init__(self, sim):
        self.sim = sim
        sim.step(250)
        if sim.window:
            sim.window.zero = sim.data.time
        self.tools = catalog(sim)
        self.tick = 0
        self.pictures, self.jobs, self.transitions = {}, {}, []
        self._waypoint, self._rest = None, {}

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
        if self.sim.window:
            self.sim.window.say(action=f"{name} {json.dumps(args, ensure_ascii=False)}")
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
        result = {}
        if sim.arm:
            position, quaternion = sim.in_base(*sim.arm.get_tcp_pose())
            result.update(position_rad=sim.arm.get_joint_positions().tolist(),
                          velocity_rad_s=sim.arm.get_joint_velocities().tolist(),
                          limits_rad=sim.arm.limits.tolist(), xyz_m=position.tolist(), wxyz=quaternion.tolist())
        if sim.gripper:
            result.update(width_m=sim.gripper.get_width(), max_width_m=sim.gripper.max_width)
        if sim.base:
            result["odometry_xy_yaw"] = self.odometry().tolist()
        if sim.head:
            result["head_rad"] = sim.head.get_positions()
        if sim.torso:
            result["torso_m"] = sim.torso.get_positions()[0]
        if sim.gnss:
            result["gnss"] = sim.gnss.read()
        return result

    def odometry(self):
        return self.sim.base.get_odometry()

    def capture(self, camera):
        cam = self.sim.cameras[camera]
        rgb, depth = cam.render_rgbd()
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

    # Motions

    def move_joints(self, position_rad, speed_rad_s):
        self.sim.arm.move_joints(position_rad, speed_rad_s, blocking=False)
        return self._start("arm")

    def move_tcp(self, xyz_m, wxyz, speed_m_s):
        arm = self.sim.arm
        if abs(np.linalg.norm(wxyz)-1) > .001:
            raise ValueError("wxyz is not a unit quaternion")
        if np.linalg.norm(xyz_m) > arm.max_distance:
            raise ValueError("The target is farther away than the arm is long")
        arm.move_tcp(*self.sim.in_world(xyz_m, wxyz), speed_m_s, blocking=False)
        return self._start("arm")

    def set_gripper(self, width_m, force_n):
        self.sim.gripper.set_width(width_m, force_n)
        return self._start("gripper")

    def move_base(self, linear_m_s, angular_rad_s, sideways_m_s, seconds):
        self.sim.base.set_velocity(linear_m_s, angular_rad_s, sideways_m_s)
        return self._start("base", until=self.tick+round(1000*seconds))

    def navigate(self, x_m, y_m, yaw_rad):
        self._waypoint = None
        return self._start("base", goal=[x_m, y_m, yaw_rad])

    def turn_head(self, pan_rad, tilt_rad):
        self.sim.head.set_positions([pan_rad, tilt_rad])
        return self._start("head")

    def move_torso(self, height_m):
        self.sim.torso.set_positions([height_m])
        return self._start("torso")

    def _start(self, device, **target):
        self._finish(device, "superseded")
        self.jobs[device] = dict(status="running", started=self.tick, **target)
        self._rest[device] = (self.tick, np.array(self.sim.devices[device].measure()))
        if self.tick % 10 == 0:
            self.update(device)
        return "accepted"

    def _finish(self, device, status):
        job = self.jobs.get(device)
        if job and job["status"] == "running":
            job.update(status=status)
            self.transitions.append(dict(device=device, started=job["started"], tick=self.tick, status=status))

    def stop(self):
        for device in self.sim.devices.values():
            device.stop()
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
            driver = self.sim.devices[name]
            if name == "base":
                self._drive(driver, job)
            elif driver.reached():
                self._finish(name, "reached")
            elif self._stalled(name, driver):
                self._finish(name, "stalled")

    def _stalled(self, name, driver):
        """The plan has run out and nothing has moved for a while."""
        since, before = self._rest[name]
        now = driver.measure()
        if driver.moving or np.max(np.abs(now-before)) > .002:
            self._rest[name] = (self.tick, np.array(now))
            return False
        return self.tick-since >= STILL_TICKS

    def _drive(self, base, job):
        if base.fallen:
            status = "fallen"
        elif "until" in job:
            status = "reached" if self.tick >= job["until"] else None
        else:
            status = self._navigate(base, *job["goal"])
        if status:
            base.stop()
            self._finish("base", status)

    def _navigate(self, base, goal_x, goal_y, goal_yaw):
        """Follow a short path around what the laser sees, then turn to the goal's direction."""
        x, y, yaw = self.odometry()
        dx, dy = goal_x-x, goal_y-y
        distance = math.hypot(dx, dy)
        if distance <= base.near:
            c, s = math.cos(yaw), math.sin(yaw)
            return "reached" if base.settle(c*dx+s*dy, c*dy-s*dx, angle(goal_yaw-yaw)) else None
        if self._waypoint is None or self.tick % 200 == 0 or math.dist((x, y), self._waypoint) < .025:
            delta = waypoint(scan(self.sim, yaw), (dx, dy), base.radius)
            if delta is None:
                return "blocked"
            self._waypoint = x+delta[0], y+delta[1]
        base.head_for(angle(math.atan2(self._waypoint[1]-y, self._waypoint[0]-x)-yaw), distance)
        return None
