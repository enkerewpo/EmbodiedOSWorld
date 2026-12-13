"""Unitree Go2 walking on its own legs in any scene file, over curbs and stairs.

The gait is a published policy, not ours: robot_lab's blind rough-terrain controller for the Go2, as released in
https://github.com/fan-ziqi/rl_sar (Apache-2.0). It is downloaded once and checked.
"""
import os
from pathlib import Path
import zipfile

import mujoco as mj
import numpy as np

from . import blocks, scene_files

ASSETS = Path(os.getenv("EMBODIEDOSWORLD_ASSETS", Path(__file__).parents[2]/"third_party/menagerie"))
POLICY = dict(
    path="policy.pt", license="Apache-2.0", author="fan-ziqi/rl_sar",
    sha256="9f14cb95e74ac9e5e30954da0fc0c33eaa41e337852ebed19fcee869279ade0b",
    url="https://raw.githubusercontent.com/fan-ziqi/rl_sar/376d42c9b128f963ab08579762d5a216a976ce39/policy/go2/robot_lab/policy.pt")

# The values the policy was trained with. Every leg has a hip, a thigh and a calf joint.
JOINTS = [f"{leg}_{part}" for leg in ("FR", "FL", "RR", "RL") for part in ("hip", "thigh", "calf")]
STAND = np.array([0, .8, -1.5]*4)
SCALE = np.array([.125, .25, .25]*4)
STIFFNESS, DAMPING, PERIOD = 20., .5, 20
LAYERS = ((512, 45), (256, 512), (128, 256), (12, 128))


def wrap(angle):
    return (angle+np.pi) % (2*np.pi)-np.pi


def _layers():
    """Weights and biases of the four layers. TorchScript stores them as plain float32 arrays in a zip file."""
    with zipfile.ZipFile(blocks.fetch(POLICY)) as archive:
        raw = [np.frombuffer(archive.read(f"policy/data/{i}"), "<f4").astype(float) for i in range(8)]
    return [(raw[2*i].reshape(shape), raw[2*i+1]) for i, shape in enumerate(LAYERS)]


class Go2:
    """A scene with a Go2 in it. Only the twelve joint torques move the robot."""

    def __init__(self, scene, x=0., y=0., yaw=0.):
        path = ASSETS/"unitree_go2/go2.xml"
        if not path.exists():
            raise FileNotFoundError("Unitree Go2 missing. Run scripts/fetch_assets.py")
        spec = mj.MjSpec.from_file(str(path))
        spec.option.timestep = .001
        spec.option.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
        spec.option.impratio = 10
        spec.visual.global_.offwidth, spec.visual.global_.offheight = 1280, 720
        for leg in ("FL", "FR", "RL", "RR"):
            # With the soft contact of the original model the feet sink 13 mm into the ground.
            spec.geom(leg).solref, spec.geom(leg).solimp = [.005, 1], [.9, .95, .001, .5, 2]
        spec.body("base").add_camera(name="front", pos=[.34, 0, .06], fovy=70, quat=[.5, .5, -.5, -.5])
        spec.worldbody.add_geom(name="floor", type=mj.mjtGeom.mjGEOM_PLANE, size=[0, 0, .1])
        made = scene_files.build(spec, scene, 0., np.zeros(3))
        self.model = m = spec.compile()
        self.data = d = mj.MjData(m)
        self.blocks = blocks.Running(made, m, d)
        self.q = [m.joint(n+"_joint").qposadr[0] for n in JOINTS]
        self.v = [m.joint(n+"_joint").dofadr[0] for n in JOINTS]
        self.u = [m.actuator(n).id for n in JOINTS]
        d.qpos[:7] = x, y, .34, np.cos(yaw/2), 0, 0, np.sin(yaw/2)
        d.qpos[self.q] = STAND
        mj.mj_forward(m, d)
        self.layers, self.action = _layers(), np.zeros(12)
        self.on_step = self._renderer = None

    @property
    def yaw(self):
        w, x, y, z = self.data.qpos[3:7]
        return np.arctan2(2*(w*z+x*y), 1-2*(y*y+z*z))

    def picture(self, width=640, height=480):
        """What the camera in the head sees, as an RGB image."""
        if self._renderer is None or (self._renderer.width, self._renderer.height) != (width, height):
            self._renderer = mj.Renderer(self.model, height, width)
        self._renderer.update_scene(self.data, "front")
        return self._renderer.render()

    def step(self, forward=0., left=0., turn=0.):
        """Walk for 20 ms at a speed in m/s and rad/s. The robot feels its way, it does not see the steps."""
        m, d = self.model, self.data
        down = np.zeros(3)
        mj.mju_rotVecQuat(down, np.array([0., 0., -1.]), d.qpos[3:7]*[1, -1, -1, -1])
        x = np.concatenate((.25*d.qvel[3:6], down, [forward, left, turn],
                            d.qpos[self.q]-STAND, .05*d.qvel[self.v], self.action))
        for i, (weight, bias) in enumerate(self.layers):
            if i:
                x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
            x = weight @ x+bias
        self.action = x
        target = STAND+SCALE*x
        low, high = m.actuator_ctrlrange[self.u].T
        for _ in range(PERIOD):
            d.ctrl[self.u] = np.clip(STIFFNESS*(target-d.qpos[self.q])-DAMPING*d.qvel[self.v], low, high)
            self.blocks.step()
            mj.mj_step(m, d)
            if self.on_step is not None:
                self.on_step()
        if d.xmat[1, 8] < .3:
            raise RuntimeError(f"The robot fell over at {d.qpos[:3].round(2)}")

    def face(self, yaw):
        for _ in range(500):
            if abs(error := wrap(yaw-self.yaw)) < .1:
                return
            self.step(turn=np.clip(2*error, -1, 1))
        raise RuntimeError("The robot cannot turn here")

    def walk(self, x, y, speed=1.):
        """Turn toward a point, then walk there in a straight line. Below 1 m/s the gait may stall on stairs."""
        way = np.array([x, y])-self.data.qpos[:2]
        self.face(np.arctan2(way[1], way[0]))
        along, nearest, waited = way/np.linalg.norm(way), np.inf, 0
        while waited < 750:  # 15 s. The gait feels for a high step several times before it takes it.
            ahead = np.array([x, y])-self.data.qpos[:2]
            left = ahead @ along
            if left < .05:
                return
            nearest, waited = (left, 0) if left < nearest-.05 else (nearest, waited+1)
            # Steer back to the line between the two points.
            aside = along[0]*ahead[1]-along[1]*ahead[0]
            heading = np.arctan2(along[1], along[0])+np.clip(1.5*aside, -.4, .4)
            self.step(speed, turn=np.clip(1.5*wrap(heading-self.yaw), -1, 1))
        raise RuntimeError(f"The robot is stuck at {self.data.qpos[:2].round(2)}")
