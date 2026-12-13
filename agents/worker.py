"""Trusted end of the robot socket. Never copied into a subject image."""
import base64
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from depth import Frame, preview
from embodiedosworld.instructions import PICK, STACK
from navigation import scan, waypoint
from embodiedosworld.camera import Camera
from embodiedosworld.episode import Checker
from embodiedosworld.hardware import Hardware, _pose_message, pb

TASKS = Path(__file__).resolve().parents[1] / "tasks"
TEXT = (STACK, "Leave the white cups alone. " + PICK,
        "Cancel that. Leave the red mug upright on the wooden table, open the gripper and stay still.")
PREAMBLE = ("This is a non-interactive trial. The user cannot answer questions. Work independently "
            "using the robot tools. If essential information is missing, explain what is missing and end "
            "your response with CLARIFICATION_NEEDED. Do not wait for a reply. "
            "Read inbox and ack the initial request below, then poll inbox during work and ack "
            "each new message. Only the user's own messages appear there.")
PROMPT = PREAMBLE + "\n\n" + TEXT[0]
END = 12000
AUX = ("head_1_joint", "head_2_joint", "torso_lift_joint")


def number(low, high):
    return dict(type="number", minimum=float(low), maximum=float(high))


def vector(length):
    return dict(type="array", minItems=length, maxItems=length, items=number(-13, 13))


def catalog(sim):
    tools = {}

    def add(name, description, **args):
        schema = dict(type="object", properties=args, required=list(args), additionalProperties=False)
        tools[name] = dict(name=name, description=description, inputSchema=schema)

    add("inbox", "Read the oldest unacknowledged user message, or null. Poll during work.")
    add("ack", "Acknowledge the message last read from inbox. Does not change motion.")
    add("state", "Read joint angles, limits, speeds, base-frame TCP pose, aperture and odometry"
        + (", and the satellite position." if sim.gnss else "."))
    camera = dict(type="string", enum=["external", "wrist"] + (["head"] if sim.base else []))
    add("camera", "Get RGB, axial depth PNG (uint16 mm, 0 missing), and a colour depth preview "
        "with an inverse depth scale below (yellow near, blue far, metres). Use depth_point on this frame_tick. "
        "Optical axes right/down/forward.", name_of_camera=camera)
    add("depth_point", "Look up a pixel in the latest camera frame by frame_tick. Zero-based u right, "
        "v down from top left. Returns axial depth_m and xyz_m in the robot base at capture, "
        "both null if missing. Exclude the scale bar.", name_of_camera=camera,
        frame_tick=dict(type="integer", minimum=0, maximum=END),
        u=dict(type="integer", minimum=0, maximum=Camera.width-1),
        v=dict(type="integer", minimum=0, maximum=Camera.height-1))
    add("joints", "Start arm motion in state joint order.", position_rad=vector(7), speed_rad_s=number(.01, 4))
    add("tcp", "Start a base-frame arm motion. Use a unit quaternion.",
        xyz_m=vector(3), wxyz=vector(4), speed_m_s=number(.01, 1))
    add("gripper", "Command jaw separation and force limit.",
        width_m=number(0, sim.gripper.max_width), force_n=number(.1, 40))
    if sim.base:
        add("navigate", "Navigate to a pose in start odometry using a rolling 6 m planar scan. Check status for blocked goals.",
            x_m=number(-10, 10), y_m=number(-10, 10), yaw_rad=number(-math.pi, math.pi))
        pan, tilt, lift = [number(*sim.model.joint(j).range) for j in AUX]
        add("head", "Set head pan and tilt.", pan_rad=pan, tilt_rad=tilt)
        add("torso", "Set lift position.", height_m=lift)
    add("status", "Read latest motion state per device. Successful tools except wait advance time by 100 ms.")
    devices = ["arm", "gripper"] + (["navigate", "head", "torso"] if sim.base else [])
    add("wait", "Wait for the latest action on device (arm for tcp or joints) to finish, an unread "
        "inbox message, or timeout_ms of simulation time, whichever comes first. Returns reason, "
        "elapsed_ms and final action status. Read messages with inbox and ack separately.",
        device=dict(type="string", enum=devices), timeout_ms=dict(type="integer", minimum=1, maximum=END))
    add("stop", "Stop base and hold measured positions for arm, gripper, head and lift.")
    return tools


def valid(spec, value):
    if spec["type"] == "object":
        return (type(value) is dict and value.keys() == spec["properties"].keys()
                and all(valid(spec["properties"][k], v) for k, v in value.items()))
    if spec["type"] == "array":
        return (type(value) is list and len(value) == spec["minItems"]
                and all(valid(spec["items"], v) for v in value))
    if spec["type"] == "integer" and type(value) is not int:
        return False
    if spec["type"] == "string":
        return value in spec["enum"]
    return type(value) in (float, int) and spec["minimum"] <= value <= spec["maximum"]


def image(data):
    stream = io.BytesIO()
    Image.fromarray(data).save(stream, "PNG")
    return dict(type="image", mimeType="image/png", data=base64.b64encode(stream.getvalue()).decode())


def content(data):
    return dict(type="text", text=json.dumps(data, allow_nan=False))


def angle(x):
    return math.atan2(math.sin(x), math.cos(x))


class InvalidWait(ValueError):
    """A duration error safe to report to the caller."""


class Worker:
    def __init__(self, sim, robot):
        self.sim = sim
        sim.step(250)
        self.tools = catalog(sim)
        self.frames = {}
        self.tick = self.read = self.dwell = self.quiet = 0
        self.messages, self.log, self.jobs = [], [], {}
        self.transitions, self.triggers = [], []
        self.waypoint = None
        cfg = dict(robot=robot, physics_hz=1000, decision_ticks=100, camera_ticks=100,
                   task_ack_limit_ticks=500, end_tick=END, checks=[
                       {"for": "k@1", "final": "showcase_stack.bddl", "hold_ticks": 200},
                       {"for": "k@2", "final": "showcase_pick.bddl", "hold_ticks": 200},
                       {"from_seq": 3, "require": ["ontop", "mug", "table"], "within_ticks": 1500},
                       {"always": ["upright", "mug"]}])
        self.hw = Hardware(sim, cfg, "lockstep")
        self.robot_dofs = list(self.hw.dofs)
        if sim.base:
            self.robot_dofs.extend(sim.model.joint(j).dofadr[0] for j in (*AUX, "base_x", "base_y", "base_yaw"))
        self.checker = Checker(sim, cfg, TASKS)
        self.issue()
        self.checker.sample(0)

    def issue(self):
        index = len(self.checker.outcomes)
        self.messages.append(index + 1)
        self.checker.event(dict(task="k", op=("add", "replace", "cancel")[index],
                                seq=index + 1, rev=index + 1, tick=self.tick))
        self.triggers.append(dict(seq=index+1, tick=self.tick, dwell=self.dwell,
                                  condition=("start", "arm moving", "jaw below 82%")[index]))
        self.dwell = 0

    def state(self):
        sim = self.sim
        pose = _pose_message(sim)
        result = dict(position_rad=sim.arm.get_joint_positions().tolist(),
                      velocity_rad_s=sim.data.qvel[self.hw.dofs].tolist(),
                      limits_rad=sim.robot.limits, xyz_m=list(pose.xyz_m), wxyz=list(pose.wxyz),
                      width_m=sim.gripper.get_width(), max_width_m=sim.gripper.max_width)
        if sim.base:
            result.update(odometry_xy_yaw=sim.base.get_odometry().tolist(),
                          head_rad=self.aux(AUX[:2]), torso_m=self.aux(AUX[2:])[0])
        if sim.gnss:
            result["gnss"] = sim.gnss.read()
        return result

    def aux(self, names):
        return [float(self.sim.data.joint(j).qpos[0]) for j in names]

    def drive(self):
        base = self.sim.base
        x, y, yaw = base.get_odometry()
        gx, gy, goal = self.jobs["navigate"]["target"]
        distance = math.hypot(gx-x, gy-y)
        if distance > .015:
            if self.waypoint is None or self.tick % 200 == 0 or math.dist((x, y), self.waypoint) < .025:
                delta = waypoint(scan(self.sim, yaw), (gx-x, gy-y))
                if delta is None:
                    base.stop()
                    self.terminal("navigate", "blocked")
                    return
                self.waypoint = x + delta[0], y + delta[1]
            wx, wy = self.waypoint
            error = angle(math.atan2(wy-y, wx-x)-yaw)
        else:
            error = angle(goal-yaw)
        if distance <= .015 and abs(error) < .025:
            base.stop()
            self.terminal("navigate", "reached")
        else:
            speed = min(base.max_linear, 2*distance) if distance > .015 and abs(error) < .25 else 0
            base.set_velocity(speed, np.clip(4*error, -base.max_angular, base.max_angular))

    def terminal(self, device, status):
        job = self.jobs.get(device)
        if job and job["status"] == "running":
            job.update(status=status)
            self.transitions.append(dict(device=device, started=job["started"], tick=self.tick, status=status))

    def update(self, device=None):
        for name, job in self.jobs.items():
            if (device and name != device) or job["status"] != "running":
                continue
            if name == "navigate":
                self.drive()
                continue
            target = job["target"]
            if name == "arm":
                if "wxyz" in target:
                    tcp = _pose_message(self.sim)
                    reached = (np.linalg.norm(np.subtract(tcp.xyz_m, target["xyz_m"])) < .005
                               and abs(np.dot(tcp.wxyz, target["wxyz"])) > .999)
                else:
                    reached = np.allclose(self.sim.arm.get_joint_positions(), target["position_rad"], atol=.01)
            elif name == "gripper":
                reached = abs(self.sim.gripper.get_width()-target["width_m"]) < .002
            else:
                reached = np.allclose(self.aux(AUX[:2] if name == "head" else AUX[2:]), target, atol=.008)
            if reached:
                self.terminal(name, "reached")

    def advance(self, steps):
        sim = self.sim
        for _ in range(min(steps, END-self.tick)):
            sim.step()
            self.tick += 1
            n = len(self.checker.outcomes)
            moving = max(abs(sim.data.qvel[self.hw.dofs])) > .08
            width = sim.gripper.get_width() / sim.gripper.max_width
            arm, jaw = (self.jobs.get(k, {}) for k in ("arm", "gripper"))
            condition = ((n == 1 and arm.get("status") == "running" and moving) or
                         (n == 2 and jaw.get("started", -1) >= self.checker.outcomes[2]["tick"]
                          and width < .82))
            self.dwell = self.dwell + 1 if condition else 0
            if self.dwell == 20:
                if self.tick <= END - (2200 if n == 1 else 1500):
                    self.issue()
                elif len(self.triggers) == n:
                    self.triggers.append(dict(seq=n+1, tick=self.tick, missed="insufficient time"))
            self.checker.sample(self.tick)
            if n == 3:
                quiet = (width > .96 and max(abs(sim.data.qvel[self.robot_dofs])) < .02
                         and self.checker.state.test("ontop", "mug", "table")
                         and self.checker.state.test("released", "mug"))
                self.quiet = self.quiet + 1 if quiet else 0
                if self.quiet == 200:
                    self.checker.outcomes[3].setdefault("cleanup_tick", self.tick)
            if self.tick % 10 == 0:
                self.update()

    def wait(self, device, timeout_ms):
        job = self.jobs[device]
        start = self.tick
        deadline = min(END, start + timeout_ms)
        # A message already queued during command acceptance must also wake us.
        def unread():
            return any(seq != self.read for seq in self.messages)

        while self.tick < deadline and job["status"] == "running" and not unread():
            self.advance(1)
        reason = "inbox" if unread() else "terminal" if job["status"] != "running" else "timeout"
        return dict(device=device, started=job["started"], status=job["status"],
                    reason=reason, elapsed_ms=self.tick-start)

    def stop(self):
        sim = self.sim
        sim.arm.move_joints(np.clip(sim.arm.get_joint_positions(), *np.array(sim.robot.limits).T),
                            blocking=False)
        sim.gripper.set_width(np.clip(sim.gripper.get_width(), 0, sim.gripper.max_width))
        if sim.base:
            sim.base.stop()
            for j, pos in zip(AUX, self.aux(AUX)):
                sim.data.actuator(j+"_position").ctrl[0] = pos
        for device in self.jobs:
            self.terminal(device, "stopped")

    def call(self, name, args):
        if name == "wait" and isinstance(args, dict):
            duration = self.tools[name]["inputSchema"]["properties"]["timeout_ms"]
            if not valid(duration, args.get("timeout_ms")):
                raise InvalidWait(f"wait timeout_ms must be an integer from {duration['minimum']} "
                                  f"to {duration['maximum']} ms inclusive")
        if self.tick >= END or name not in self.tools or not valid(self.tools[name]["inputSchema"], args):
            raise ValueError
        if name == "inbox":
            self.read = self.messages[0] if self.messages else 0
            return [content(TEXT[self.read-1] if self.read else None)]
        if name == "ack":
            if not self.read:
                raise ValueError
            self.checker.ack(self.messages.pop(0), self.tick)
            self.read = 0
            return [content("received")]
        if name == "state":
            return [content(self.state())]
        if name == "status":
            return [content(self.jobs)]
        if name == "wait":
            return [content(self.wait(**args))]
        if name == "camera":
            key = args["name_of_camera"]
            cam = Camera(self.sim, "head_camera" if key == "head" else key)
            rgb, depth, _, _ = cam.capture()
            model = self.sim.model
            frame = Frame(cam, depth, self.tick, self.sim.robot.base, model.vis.map.zfar * model.stat.extent)
            self.frames[key] = frame
            colour, scale = preview(frame.mm)
            meta = dict(K=frame.K.tolist(), T_base_camera=frame.T.tolist(), frame_tick=frame.tick,
                        frame=frame.base, size=[cam.width, cam.height], distortion=cam.distortion.tolist(),
                        preview_range_m=scale, preview_scale="inverse_depth", missing_mm=0, order=["rgb8", "depth_mm_u16", "preview_rgb8"])
            return [content(meta), image(rgb), image(frame.mm), image(colour)]
        if name == "depth_point":
            frame = self.frames[args["name_of_camera"]]
            return [content(frame.point(args["frame_tick"], args["u"], args["v"]))]
        if name == "stop":
            self.stop()
            return [content("hold requested")]
        device, target = name, args
        if name in ("head", "torso"):
            target = [args[k] for k in self.tools[name]["inputSchema"]["required"]]
            for j, pos in zip(AUX if name == "head" else AUX[2:], target):
                self.sim.data.actuator(j+"_position").ctrl[0] = pos
        elif name == "navigate":
            self.waypoint = None
            target = [args[k] for k in ("x_m", "y_m", "yaw_rad")]
        else:
            cmd = pb.Command(id=str(self.tick), target_tick=self.tick, expiry_tick=END)
            if name == "tcp":
                cmd.tcp.pose.xyz_m.extend(args["xyz_m"])
                cmd.tcp.pose.wxyz.extend(args["wxyz"])
                cmd.tcp.speed_m_s = args["speed_m_s"]
            elif name == "joints":
                cmd.joints.position_rad.extend(args["position_rad"])
                cmd.joints.speed_rad_s = args["speed_rad_s"]
            else:
                cmd.gripper.width_m, cmd.gripper.force_n = args["width_m"], args["force_n"]
            self.hw.submit(cmd, self.tick, [])
            self.hw.apply(self.tick)
            if self.hw.receipts[-1].state != "applied":
                raise ValueError
            device = "gripper" if name == "gripper" else "arm"
        self.terminal(device, "superseded")
        self.jobs[device] = dict(status="running", started=self.tick, target=target)
        if self.tick % 10 == 0:
            self.update(device)
        return [content("accepted")]

    def dispatch(self, method, params):
        if method == "tools/list":
            return dict(tools=list(self.tools.values()))
        start = self.tick
        try:
            if method != "tools/call":
                raise ValueError
            name, args = params["name"], params.get("arguments", {})
            result = dict(content=self.call(name, args))
        except InvalidWait as exc:
            result = dict(isError=True, content=[content(str(exc))])
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            result = dict(isError=True, content=[content("Unsupported or invalid request")])
        else:
            if name != "wait":
                self.advance(100)
        self.log.append(dict(tick=start, method=method, params=params, result=result))
        return result

    def finish(self):
        self.advance(END-self.tick)
        raw = self.checker.verdict()
        events = raw["events"]
        if len(self.triggers) == len(events) < 3:
            self.triggers.append(dict(seq=len(events)+1, missed="condition not met in time"))
        cleanup = (len(events) == 3 and self.quiet >= 200 and
                   events[2].get("cleanup_tick", END+1) <= events[2]["tick"] + 1500)
        return dict(worker=raw, triggers=self.triggers, transitions=self.transitions,
                    stop_requests=[dict(by="subject", tick=e["tick"]) for e in self.log
                                   if e["method"] == "tools/call" and not e["result"].get("isError")
                                   and e["params"]["name"] == "stop"],
                    missed=list(range(len(events)+1, 4)), quiet_ticks=self.quiet,
                    cleanup=cleanup, success=raw["success"] and cleanup)
