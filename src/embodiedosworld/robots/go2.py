"""Unitree Go2 walking on its own legs, over curbs and stairs.

The gait in go2_gait.npz was trained for this project with reinforcement learning on stairs of many sizes. It knows the
height of the ground around the robot, so it places its feet on the steps instead of feeling for them.
"""
from pathlib import Path

import mujoco as mj
import numpy as np

from .. import interfaces
from ..downloads import robot_file

# The values the gait was trained with. Every leg has a hip, a thigh and a calf joint.
JOINTS = [f"{leg}_{part}" for leg in ("FL", "FR", "RL", "RR") for part in ("hip", "thigh", "calf")]
STAND = np.array([.1, .8, -1.5, -.1, .8, -1.5, .1, 1., -1.5, -.1, 1., -1.5])
HEIGHT = .34  # of the trunk when it stands
SCALE, DAMPING, PERIOD = .25, 1., 20
STRIDES = 2  # per second
# Where it looks at the ground, in meters ahead of and beside the middle of the robot.
GROUND = np.array([(x, y) for x in np.linspace(-.45, .75, 16) for y in np.linspace(-.25, .25, 5)])
# The scene is in the first geom groups. The robot is in groups 2 and 3 and does not see itself.
SCENE = np.array([1, 1, 0, 0, 0, 0], np.uint8)


def wrap(angle):
    return (angle+np.pi) % (2*np.pi)-np.pi


def spec():
    """The model of the robot alone, with torque motors in its legs and a camera in its head."""
    spec = mj.MjSpec.from_file(str(robot_file("unitree_go2/go2.xml")))
    for leg in ("FL", "FR", "RL", "RR"):
        # With the soft contact of the original model the feet sink 13 mm into the ground.
        spec.geom(leg).solref, spec.geom(leg).solimp = [.005, 1], [.9, .95, .001, .5, 2]
    spec.body("base").add_camera(name="head_camera", pos=[.34, 0, .06], fovy=70, quat=[.5, .5, -.5, -.5])
    return spec


class Legs(interfaces.BaseDriver):
    """A trained gait that follows a velocity. Only the twelve joint torques move the robot."""
    max_linear, max_sideways, max_angular = .8, .25, 1.
    radius, near, laser, stands = .33, .4, .1, HEIGHT
    sees, level = SCENE, True
    cruise = .6  # m/s
    gait, stiffness = "go2_gait.npz", 35.

    def __init__(self, sim):
        self._sim, m = sim, sim.model
        self._body = m.body(sim.robot.base).id
        free = m.body_jntadr[self._body]
        self._free, self._freev = m.jnt_qposadr[free], m.jnt_dofadr[free]
        self._q = [m.joint(n+"_joint").qposadr[0] for n in JOINTS]
        self._v = [m.joint(n+"_joint").dofadr[0] for n in JOINTS]
        self._ctrl = [m.actuator(n).id for n in JOINTS]
        with np.load(Path(__file__).with_name(self.gait)) as gait:
            self._mean, self._spread = gait["mean"], gait["scale"]
            self._layers = [(gait[f"w{i}"], gait[f"b{i}"]) for i in range(4)]
        self._action, self._stride, self._tick = np.zeros(12), 0., 0
        self._turning, self._calm = False, 0
        self.unseen = -1  # a body that does not count as ground, such as one that the robot carries
        self.place(0., 0.)

    @property
    def position(self):
        """Middle of the trunk in the world."""
        return self._sim.data.qpos[self._free:self._free+3]

    @property
    def yaw(self):
        """Heading in the world."""
        w, x, y, z = self._sim.data.qpos[self._free+3:self._free+7]
        return np.arctan2(2*(w*z+x*y), 1-2*(y*y+z*z))

    def place(self, x, y, yaw=0., z=0.):
        q = self._sim.data.qpos
        q[self._free:self._free+7] = x, y, HEIGHT+z, np.cos(yaw/2), 0, 0, np.sin(yaw/2)
        q[self._q] = STAND
        mj.mj_forward(self._sim.model, self._sim.data)
        self.reset_odometry()

    def reset_odometry(self):
        """Count from the present place."""
        self._origin = *self.position[:2], self.yaw

    def get_odometry(self):
        x, y, yaw = self._origin
        dx, dy = self.position[:2]-[x, y]
        c, s = np.cos(yaw), np.sin(yaw)
        return np.array([c*dx+s*dy, -s*dx+c*dy, wrap(self.yaw-yaw)])

    def set_velocity(self, linear, angular, sideways=0.):
        if not (abs(linear) <= self.max_linear and abs(angular) <= self.max_angular
                and abs(sideways) <= self.max_sideways):
            raise ValueError("Velocity exceeds what the gait was trained for")
        self.velocity = linear, angular, sideways

    def stop(self):
        self.set_velocity(0., 0.)

    def head_for(self, angle, distance):
        self._turning = abs(angle) > (.1 if self._turning else .4)
        self._calm = 0
        self.set_velocity(0 if self._turning else self.cruise, np.clip(2*angle, -1, 1))

    def settle(self, ahead, left, turn, close=.04):
        """Walk the last bit in any direction. Once it stands there, it may sway a little more."""
        gap, slack = np.hypot(ahead, left), 1.5 if self._calm else 1
        if gap < slack*close and abs(turn) < slack*.05:
            self._calm += 1
            self.stop()
            return self._calm > 20
        self._calm = 0
        speed = np.clip([1.5*ahead, 1.5*left], [-.35, -.25], [.5, .25])
        if gap > close:  # The gait hardly moves at very small speeds.
            speed *= max(1, .12/np.linalg.norm(speed))
        self.set_velocity(speed[0], np.clip(2*turn, -.8, .8), speed[1])
        return False

    def feel(self):
        """What the gait knows besides its legs and the ground."""
        return ()

    def ground(self):
        """How far the ground lies below the robot at the points in GROUND, read from the simulator, not a sensor."""
        sim, c, s = self._sim, np.cos(self.yaw), np.sin(self.yaw)
        points = GROUND @ np.array([[c, s], [-s, c]])+self.position[:2]
        above, hit = .45, np.zeros(1, np.int32)
        ray = [mj.mj_ray(sim.model, sim.data, np.array([x, y, self.position[2]+above]), np.array([0., 0., -1.]),
                         SCENE, 1, self.unseen, hit) for x, y in points]
        return np.array([z-above if z >= 0 else 9. for z in ray])

    def _think(self):
        """Run the gait for the next 20 ms."""
        d, (forward, turn, left) = self._sim.data, self.velocity
        down = np.zeros(3)
        mj.mju_rotVecQuat(down, np.array([0., 0., -1.]), d.qpos[self._free+3:self._free+7]*[1, -1, -1, -1])
        moving = abs(forward)+abs(left)+abs(turn) > .05
        clock = 2*np.pi*self._stride
        x = np.concatenate((.25*d.qvel[self._freev+3:self._freev+6], down, [forward, left, turn],
                            d.qpos[self._q]-STAND, .05*d.qvel[self._v], self._action,
                            [moving*np.sin(clock), moving*np.cos(clock)], self.feel(),
                            3*np.clip(self.ground()-.3, -1, 1)))
        x = np.clip((x-self._mean)/self._spread, -8, 8)
        for i, (weight, bias) in enumerate(self._layers):
            if i:
                x = np.where(x > 0, x, np.expm1(np.minimum(x, 0)))
            x = weight @ x+bias
        self._action, self._stride = np.clip(x, -8, 8), (self._stride+STRIDES*PERIOD/1000) % 1

    def update(self):
        m, d = self._sim.model, self._sim.data
        if self._tick % PERIOD == 0:
            self.fallen = self.fallen or self._tick > 0 and d.xmat[self._body, 8] < .3
            self._think()
        self._tick += 1
        low, high = m.actuator_ctrlrange[self._ctrl].T
        torque = self.stiffness*(STAND+SCALE*self._action-d.qpos[self._q])-DAMPING*d.qvel[self._v]
        d.ctrl[self._ctrl] = 0 if self.fallen else np.clip(torque, low, high)


class Walker:
    """Walks a simulated robot to places in the world, for demonstrations that know where everything is."""

    def __init__(self, sim):
        self.sim, self.base = sim, sim.base
        self.model, self.data, self.blocks = sim.model, sim.data, sim.blocks

    def step(self, forward=0., left=0., turn=0.):
        """Walk for 20 ms."""
        self.base.set_velocity(forward, turn, left)
        self.sim.step(PERIOD)
        if self.base.fallen:
            raise RuntimeError(f"The robot fell over at {self.base.position.round(2)}")

    def wait(self, seconds=1., until=None):
        """Stand still, at most until something happens."""
        for _ in range(round(seconds*1000/PERIOD)):
            self.step()
            if until is not None and until():
                return True
        return until is None

    def face(self, yaw):
        """Turn on the spot until it looks along `yaw`, in radians from +x."""
        for _ in range(500):
            if abs(error := wrap(yaw-self.base.yaw)) < .1:
                return
            self.step(turn=np.clip(2*error, -1, 1))
        raise RuntimeError("The robot cannot turn here")

    def walk(self, x, y, speed=.6):
        """Turn toward a point, then walk there in a straight line."""
        way = np.array([x, y])-self.base.position[:2]
        self.face(np.arctan2(way[1], way[0]))
        along, nearest, waited = way/np.linalg.norm(way), np.inf, 0
        while waited < 750:  # 15 s without getting closer
            ahead = np.array([x, y])-self.base.position[:2]
            left = ahead @ along
            if left < .05:
                return
            nearest, waited = (left, 0) if left < nearest-.05 else (nearest, waited+1)
            # Steer back to the line between the two points.
            aside = along[0]*ahead[1]-along[1]*ahead[0]
            heading = np.arctan2(along[1], along[0])+np.clip(1.5*aside, -.4, .4)
            self.step(speed, turn=np.clip(1.5*wrap(heading-self.base.yaw), -1, 1))
        raise RuntimeError(f"The robot is stuck at {self.base.position[:2].round(2)}")

    def go(self, x, y, yaw, close=.02):
        """Short way to a place in any direction."""
        for _ in range(1000):
            c, s = np.cos(self.base.yaw), np.sin(self.base.yaw)
            ahead = np.array([[c, s], [-s, c]]) @ ([x, y]-self.base.position[:2])
            there = self.base.settle(*ahead, wrap(yaw-self.base.yaw), close)
            forward, turn, left = self.base.velocity
            self.step(forward, left, turn)
            if there:
                return
        raise RuntimeError(f"The robot cannot get to ({x:.2f}, {y:.2f})")
