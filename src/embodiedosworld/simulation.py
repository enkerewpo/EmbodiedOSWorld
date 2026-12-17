"""The whole world behind a robot: physics, blocks, cameras and true positions, for tests and training.

Positions are meters in the world frame and quaternions are scalar first. docs/coordinates.md says where zero is.
"""
from os import PathLike

import mujoco as mj
import numpy as np

from .scenes import files
from .blocks import Running
from .camera import Camera
from .gnss import Receiver
from .robots import ROBOTS, load
from .scenes.compose import _liquid_options, build

DEVICES = ("arm", "gripper", "base", "head", "torso")


class Simulation:
    """A scene with one robot in it, which you step yourself.

    `arm`, `gripper`, `base`, `head` and `torso` are the devices of the robot, or None. `cameras` holds its cameras by
    name. `model` and `data` are those of MuJoCo. `blocks["office"]` is a block of the scene, with its `state`.
    Options are `scene`, a file or a built-in name, `start`, where a robot that moves around begins, as x, y, yaw and
    height of the floor, `kitchen`, `liquid` and `camera_width`.
    """

    def __init__(self, name="panda", *, start=None, liquid=None, camera_width=None, **options):
        params = _liquid_options(liquid, options.get("particles"))
        scene = options.get("scene")
        if isinstance(scene, PathLike) or isinstance(scene, str) and scene.endswith(".json"):
            scene = options["scene"] = files.read(scene)
        site = scene.get("gnss") if isinstance(scene, dict) else None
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
        from .scenes.light import LightState
        self.light = LightState(self, scene.get("light") if isinstance(scene, dict) else None,
                                site)
        self.devices = {kind: load(self.robot.devices[kind])(self) for kind in DEVICES if kind in self.robot.devices}
        self.arm, self.gripper, self.base, self.head, self.torso = map(self.devices.get, DEVICES)
        if start is not None:
            if self.base is None:
                raise ValueError(f"{name} does not move around, so it cannot start elsewhere")
            self.base.place(*start)
        self.cameras = {name: Camera(self, inside) for name, inside in (
            ("external", "external"), ("wrist", "wrist"), ("head", "head_camera"))
            if mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_CAMERA, inside) >= 0}
        self.camera, self.wrist = self.cameras["external"], self.cameras.get("wrist")
        self.gnss = Receiver(self, **site) if site else None
        self.on_step = None
        self.before_step = None
        self.window = None
        self.liquid = None
        if params is not None:
            from .liquid import Liquid
            self.liquid = Liquid(self.model, self.data, **params)

    def _advance(self, steps):
        for _ in range(steps):
            for device in self.devices.values():
                device.update()
            if self.before_step is not None:
                self.before_step()
            self.blocks.step()
            if self.liquid is None:
                mj.mj_step(self.model, self.data)
            else:
                self.liquid.step()
            self.light.tick()
            if self.gnss is not None:
                self.gnss.step()
            if self.on_step is not None:
                self.on_step()
            if self.window is not None:
                self.window.update()

    def step(self, steps=1):
        """Let this many milliseconds pass."""
        self._advance(steps)
        self.light.sync()
        mj.mj_forward(self.model, self.data)

    def in_base(self, position, quaternion):
        """A pose in the world as the robot sees it, in its base frame."""
        base, inverse, turned = self.data.body(self.robot.base), np.empty(4), np.empty(4)
        mj.mju_negQuat(inverse, base.xquat)
        mj.mju_mulQuat(turned, inverse, np.asarray(quaternion, float))
        return base.xmat.reshape(3, 3).T @ (position-base.xpos), turned*(1 if turned[0] >= 0 else -1)

    def in_world(self, position, quaternion):
        """A pose in the base frame of the robot in the world."""
        base, turned = self.data.body(self.robot.base), np.empty(4)
        mj.mju_mulQuat(turned, base.xquat, np.asarray(quaternion, float))
        return base.xpos+base.xmat.reshape(3, 3) @ position, turned

    def open_window(self):
        """Show the robot at work in a window. This changes nothing that the robot sees or does."""
        from .window import Window
        self.window = Window(self)

    def close(self):
        if self.window is not None:
            self.window.close()
            self.window = None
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
