"""Drive a robot from Python. The same program runs in your own simulation and inside a trial.

This file needs only NumPy and interfaces.py, because a trial gives both to the agent without the simulator.
"""
import base64
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import socket
import sys

import numpy as np

from . import interfaces

# Sockets. On Windows the first is host:port, and the second a file that contains it.
TRIAL = os.environ.get("EOW_TRIAL", "/bridge/robot")
SHARED = Path.home()/".cache/embodiedosworld/robot"  # where `eosworld robot` answers
LONGEST_WAIT = 12000


class RobotError(RuntimeError):
    """The robot refused a command or did not get where it was sent."""


class NewMessage(Exception):
    """The user wrote while the robot was moving. The text is confirmed, and the robot keeps moving."""


@dataclass(frozen=True)
class Picture:
    """Color and depth from one moment, with the calibration that belongs to them.

    `T` is the pose of the camera in `frame`: "base" if a `Robot` took the picture, "world" if a `Simulation` did.
    """
    rgb: np.ndarray
    depth: np.ndarray  # meters along the optical axis, 0 where nothing was measured
    K: np.ndarray
    T: np.ndarray
    frame: str
    tick: int = 0

    def point(self, u, v):
        """Position in `frame` of the pixel in column u and row v, ready for `move_tcp`. None without depth."""
        z = self.depth[v, u]
        if not z:
            return None
        return self.T[:3, :3] @ np.linalg.solve(self.K, [u, v, 1])*z + self.T[:3, 3]

    def points(self):
        """Position of every pixel in `frame`, as an array of height x width x 3."""
        v, u = np.indices(self.depth.shape)
        rays = np.stack(((u-self.K[0, 2])/self.K[0, 0], (v-self.K[1, 2])/self.K[1, 1], np.ones(u.shape)), axis=-1)
        return rays*self.depth[..., None] @ self.T[:3, :3].T + self.T[:3, 3]


def in_trial():
    return os.path.exists(TRIAL) or sys.platform == "win32" and "EOW_TRIAL" in os.environ


def running():
    """The robot of the trial around us, or else the one that `eosworld robot` simulates. None if there is neither."""
    if in_trial():
        return TRIAL
    # A trial that has ended must not turn into another robot.
    return SHARED if "EOW_TRIAL" not in os.environ and SHARED.exists() else None


def request(method, params, place=None):
    """Ask a running robot, in the form that MCP defines."""
    place = place or running()
    if place is None:
        raise ConnectionError("No robot is running here")
    # Python has no Unix sockets on Windows.
    with socket.socket(socket.AF_INET if sys.platform == "win32" else socket.AF_UNIX) as robot:
        robot.settimeout(60)
        if sys.platform == "win32":
            host, _, port = (place.read_text() if isinstance(place, Path) else place).rpartition(":")
            robot.connect((host, int(port)))
        else:
            robot.connect(str(place))
        robot.sendall(json.dumps([method, params]).encode()+b"\n")
        answer = robot.makefile("rb").readline()
    if not answer:
        raise ConnectionError("The robot gave no answer")
    return json.loads(answer)


def _ask_running(name, args):
    reply = request("tools/call", dict(name=name, arguments=args))
    text, *images = reply["content"]
    value = json.loads(text["text"])
    if reply.get("isError"):
        raise RobotError(value)
    if name != "capture":
        return value
    from PIL import Image
    rgb, mm = (np.asarray(Image.open(io.BytesIO(base64.b64decode(image["data"])))) for image in images[:2])
    return Picture(rgb, mm/1000, np.array(value["K"]), np.array(value["T_base_camera"]),
                   value["frame"], value["frame_tick"])


def _simulate(name, options):
    from .connect.tools import RobotTools
    from .simulation import Simulation
    sim = Simulation(name, **options)
    tools = RobotTools(sim)

    def ask(tool, args):
        try:
            return tools.use(tool, args)
        except (ValueError, KeyError) as error:
            raise RobotError(str(error) or f"{tool} was refused") from None
    return sim, ask


class Robot:
    """`Robot("panda")` starts a simulation of your own. `Robot()` takes the robot that already runs: the one of the
    trial around you, or the one of `eosworld robot`.

    It has the same devices and methods for every robot, see docs/hardware.md, and a device that the robot lacks is
    None. Further options, such as `scene="my-scene.json"`, go to `Simulation`. Positions are meters in the base frame
    of the robot, see docs/coordinates.md, and quaternions are scalar first. Every call takes 100 ms of simulated time.
    """

    def __init__(self, name=None, **options):
        if not name and not running():
            raise RobotError("No robot is running here. Name one to simulate it, such as Robot('panda')")
        self.simulation, self._ask = _simulate(name, options) if name else (None, _ask_running)
        state = self.state()
        self.arm = Arm(self, state["wxyz"]) if "wxyz" in state else None
        self.gripper = Gripper(self, state["max_width_m"]) if "max_width_m" in state else None
        self.base = Base(self) if "odometry_xy_yaw" in state else None
        self.camera = Camera(self, "external")
        self.wrist = Camera(self, "wrist") if self.arm else None
        self.head = Head(self, "head") if self.base else None
        self.torso = Torso(self, "torso") if "torso_m" in state else None

    def call(self, name, **args):
        """Use one of the robot's tools by its name."""
        return self._ask(name, args)

    def state(self):
        """Joint angles, gripper pose and opening, and where there are such devices, odometry and satellites."""
        return self.call("state")

    def read(self):
        """Read and confirm the user's next message, or return None."""
        text = self.call("inbox")
        if text is not None:
            self.call("ack")
        return text

    def stop(self):
        """Hold still."""
        self.call("stop")

    def close(self):
        if self.simulation:
            self.simulation.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Device:
    def __init__(self, robot, name):
        self._robot, self._name = robot, name

    def wait(self):
        """Wait for the last motion. Returns `reached`, `stalled`, `blocked`, `fallen`, `stopped` or `superseded`."""
        while True:
            result = self._robot.call("wait", device=self._name, timeout_ms=LONGEST_WAIT)
            if result["reason"] == "inbox":
                raise NewMessage(self._robot.read())
            if result["reason"] == "terminal":
                return result["status"]

    def _move(self, blocking, tool, **args):
        self._robot.call(tool, **args)
        if blocking and (status := self.wait()) != "reached":
            raise RobotError(f"The {self._name} did not reach its goal, it is {status}")


class Arm(Device, interfaces.Arm):
    def __init__(self, robot, wxyz):
        super().__init__(robot, "arm")
        self._wxyz = wxyz

    def get_joint_positions(self):
        """Radians, from the base to the hand."""
        return np.array(self._robot.state()["position_rad"])

    def get_tcp_pose(self):
        """Position and quaternion of the point between the fingertips."""
        state = self._robot.state()
        return np.array(state["xyz_m"]), np.array(state["wxyz"])

    def move_joints(self, q, speed=1., blocking=True):
        """Move every joint to an angle in radians. `speed` is that of the fastest joint."""
        self._wxyz = None
        self._move(blocking, "move_joints", position_rad=[float(x) for x in q], speed_rad_s=speed)

    def move_tcp(self, position, quaternion=None, speed=.2, blocking=True):
        """Move the fingertips in a straight line. Without a quaternion the hand keeps its direction."""
        if quaternion is None:
            quaternion = self._wxyz if self._wxyz is not None else self._robot.state()["wxyz"]
        self._wxyz = [float(x) for x in quaternion]
        self._move(blocking, "move_tcp", xyz_m=[float(x) for x in position], wxyz=self._wxyz, speed_m_s=speed)


class Gripper(Device, interfaces.Gripper):
    def __init__(self, robot, max_width):
        super().__init__(robot, "gripper")
        self.max_width = max_width

    def get_width(self):
        """Opening between the fingers in meters."""
        return self._robot.state()["width_m"]

    def set_width(self, width, force=14):
        """Start to open or close, without waiting."""
        self._robot.call("set_gripper", width_m=width, force_n=force)

    def open(self):
        """Open all the way and wait."""
        self.set_width(self.max_width)
        self.wait()

    def close(self, force=14):
        """Close the fingers. True if something keeps them apart."""
        self.set_width(0, force)
        return self.wait() == "stalled"


class Camera(interfaces.Camera):
    def __init__(self, robot, name):
        self._robot, self.name = robot, name

    def capture(self):
        """A `Picture` in the base frame."""
        return self._robot.call("capture", camera=self.name)


class Base(Device, interfaces.Base):
    def __init__(self, robot):
        super().__init__(robot, "base")

    def get_odometry(self):
        """(x, y, yaw) since the start."""
        return np.array(self._robot.state()["odometry_xy_yaw"])

    def move(self, linear=0., angular=0., sideways=0., seconds=1., blocking=True):
        """Move at a speed in m/s and rad/s for a while, without looking. This also takes ramps, and legs climb stairs."""
        self._move(blocking, "move_base", linear_m_s=float(linear), angular_rad_s=float(angular),
                   sideways_m_s=float(sideways), seconds=float(seconds))

    def navigate(self, x, y, yaw=0., blocking=True):
        """Go to a pose in odometry and around what the laser sees on the way."""
        self._move(blocking, "navigate", x_m=x, y_m=y, yaw_rad=yaw)


class Head(Device, Camera):
    """A camera in the head. If the head has joints, they turn it."""

    def __init__(self, robot, name):
        Device.__init__(self, robot, name)
        Camera.__init__(self, robot, name)

    def turn(self, pan, tilt, blocking=True):
        """Look to the left and up with positive angles, in radians."""
        self._move(blocking, "turn_head", pan_rad=pan, tilt_rad=tilt)


class Torso(Device, interfaces.Joints):
    def get_positions(self):
        return [self._robot.state()["torso_m"]]

    def move(self, height, blocking=True):
        """Raise or lower the body, in meters."""
        self._move(blocking, "move_torso", height_m=height)
