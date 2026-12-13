"""Unitree Go2 walking on its own legs in any scene file, over curbs and stairs.

The gait in go2_gait.npz was trained for this project with reinforcement learning on stairs of many sizes. It knows the
height of the ground around the robot, so it places its feet on the steps instead of feeling for them.
"""
import os
from pathlib import Path

import mujoco as mj
import numpy as np

from .. import blocks
from ..scenes import files

ASSETS = Path(os.getenv("EMBODIEDOSWORLD_ASSETS", Path(__file__).parents[3]/"third_party/menagerie"))

# The values the gait was trained with. Every leg has a hip, a thigh and a calf joint.
JOINTS = [f"{leg}_{part}" for leg in ("FL", "FR", "RL", "RR") for part in ("hip", "thigh", "calf")]
STAND = np.array([.1, .8, -1.5, -.1, .8, -1.5, .1, 1., -1.5, -.1, 1., -1.5])
SCALE, DAMPING, PERIOD = .25, 1., 20
STRIDES = 2  # per second
# Where it looks at the ground, in meters ahead of and beside the middle of the robot.
GROUND = np.array([(x, y) for x in np.linspace(-.45, .75, 16) for y in np.linspace(-.25, .25, 5)])
# The scene is in the first geom groups. The robot is in groups 2 and 3 and does not see itself.
SCENE = np.array([1, 1, 0, 0, 0, 0], np.uint8)


def wrap(angle):
    return (angle+np.pi) % (2*np.pi)-np.pi


class Go2:
    """A scene with a Go2 in it. Only the twelve joint torques move the robot."""
    gait, stiffness = "go2_gait.npz", 35.

    def __init__(self, scene, x=0., y=0., yaw=0.):
        spec = self.robot()
        spec.option.timestep = .001
        spec.option.integrator = mj.mjtIntegrator.mjINT_IMPLICITFAST
        spec.option.impratio = 10
        spec.visual.global_.offwidth, spec.visual.global_.offheight = 1280, 720
        for leg in ("FL", "FR", "RL", "RR"):
            # With the soft contact of the original model the feet sink 13 mm into the ground.
            spec.geom(leg).solref, spec.geom(leg).solimp = [.005, 1], [.9, .95, .001, .5, 2]
        spec.body("base").add_camera(name="front", pos=[.34, 0, .06], fovy=70, quat=[.5, .5, -.5, -.5])
        spec.worldbody.add_geom(name="floor", type=mj.mjtGeom.mjGEOM_PLANE, size=[0, 0, .1])
        made = files.build(spec, scene, 0., np.zeros(3))
        self.model = m = spec.compile()
        self.data = d = mj.MjData(m)
        self.blocks = blocks.Running(made, m, d)
        self.q = [m.joint(n+"_joint").qposadr[0] for n in JOINTS]
        self.v = [m.joint(n+"_joint").dofadr[0] for n in JOINTS]
        self.u = [m.actuator(n).id for n in JOINTS]
        d.qpos[:7] = x, y, .34, np.cos(yaw/2), 0, 0, np.sin(yaw/2)
        d.qpos[self.q] = STAND
        mj.mj_forward(m, d)
        with np.load(Path(__file__).with_name(self.gait)) as gait:
            self.mean, self.spread = gait["mean"], gait["scale"]
            self.layers = [(gait[f"w{i}"], gait[f"b{i}"]) for i in range(4)]
        self.action, self.stride = np.zeros(12), 0.
        self.unseen = -1  # a body that does not count as ground, such as one in the gripper
        self.on_step = self._renderer = None

    def robot(self):
        path = ASSETS/"unitree_go2/go2.xml"
        if not path.exists():
            raise FileNotFoundError("Unitree Go2 missing. Run scripts/fetch_assets.py")
        return mj.MjSpec.from_file(str(path))

    def feel(self):
        """What the gait knows besides its legs and the ground."""
        return ()

    def actuate(self):
        """Runs every millisecond, to drive what is on the robot besides its legs."""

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

    def ground(self):
        """How far the ground lies below the robot at the points in GROUND, read from the simulator, not a sensor."""
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        points = GROUND @ np.array([[c, s], [-s, c]])+self.data.qpos[:2]
        above, hit = .45, np.zeros(1, np.int32)
        ray = [mj.mj_ray(self.model, self.data, np.array([x, y, self.data.qpos[2]+above]), np.array([0., 0., -1.]),
                         SCENE, 1, self.unseen, hit) for x, y in points]
        return np.array([z-above if z >= 0 else 9. for z in ray])

    def step(self, forward=0., left=0., turn=0.):
        """Walk for 20 ms at a speed in m/s and rad/s. The gait was trained up to 0.8 m/s forward."""
        m, d = self.model, self.data
        down = np.zeros(3)
        mj.mju_rotVecQuat(down, np.array([0., 0., -1.]), d.qpos[3:7]*[1, -1, -1, -1])
        moving = abs(forward)+abs(left)+abs(turn) > .05
        clock = 2*np.pi*self.stride
        x = np.concatenate((.25*d.qvel[3:6], down, [forward, left, turn],
                            d.qpos[self.q]-STAND, .05*d.qvel[self.v], self.action,
                            [moving*np.sin(clock), moving*np.cos(clock)], self.feel(), 3*np.clip(self.ground()-.3, -1, 1)))
        x = np.clip((x-self.mean)/self.spread, -8, 8)
        for i, (weight, bias) in enumerate(self.layers):
            if i:
                x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
            x = weight @ x+bias
        self.action, self.stride = np.clip(x, -8, 8), (self.stride+STRIDES*PERIOD/1000) % 1
        target = STAND+SCALE*self.action
        low, high = m.actuator_ctrlrange[self.u].T
        for _ in range(PERIOD):
            d.ctrl[self.u] = np.clip(self.stiffness*(target-d.qpos[self.q])-DAMPING*d.qvel[self.v], low, high)
            self.actuate()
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

    def walk(self, x, y, speed=.6):
        """Turn toward a point, then walk there in a straight line."""
        way = np.array([x, y])-self.data.qpos[:2]
        self.face(np.arctan2(way[1], way[0]))
        along, nearest, waited = way/np.linalg.norm(way), np.inf, 0
        while waited < 750:  # 15 s without getting closer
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
