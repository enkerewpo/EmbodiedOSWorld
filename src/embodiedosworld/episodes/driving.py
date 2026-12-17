"""What changes when a person drives the robot: more pictures, no depth, and a camera that follows."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from types import SimpleNamespace

import mujoco as mj
import numpy as np

from ..camera import _Renderer


def settings(cfg):
    """30 pictures and as many commands per second. Poses are stored once per picture instead of every millisecond."""
    ticks = round(cfg["physics_hz"]/30)
    return dict(cfg, camera_ticks=ticks, decision_ticks=ticks, pose_ticks=ticks)


class _Artist:
    """The renderer on a thread of its own, because only the thread that creates it may use it."""

    def __init__(self, sim):
        self._thread = ThreadPoolExecutor(max_workers=1)
        self._renderer = self._thread.submit(_Renderer, sim.model, sim.data).result()

    def __getattr__(self, name):
        return getattr(self._renderer, name)

    def submit(self, sim, name):
        return self._thread.submit(lambda: self._renderer.render(sim, name, False).tobytes())

    def render(self, sim, name, depth):
        return self._thread.submit(lambda: self._renderer.render(sim, name, depth)).result()

    def close(self):
        self._thread.submit(self._renderer.close).result()
        self._thread.shutdown()


class Chase:
    """A copy of the scene in which the outside camera flies behind a robot that moves around."""

    def __init__(self, sim):
        self.sim, self.data, self.heading = sim, copy(sim.data), None
        if sim.base:
            self.base = sim.model.body(sim.robot.base).id
            self.camera = sim.model.camera(sim.camera.name).id
            root = sim.model.body_rootid
            self.own = root[sim.model.geom_bodyid] == root[self.base]
            head = sim.cameras.get("head")
            self.height = sim.data.camera(head.name).xpos[2]-sim.data.xpos[self.base, 2] if head else .4

    def scene(self):
        """The scene as it is now, for a renderer."""
        mj.mj_copyData(self.data, self.sim.model, self.sim.data)
        if self.sim.base:
            self._follow(self.data)
        return SimpleNamespace(data=self.data, liquid=self.sim.liquid)

    def _free(self, data, start, direction, reach):
        """How far the camera can go back before something other than the robot is in the way."""
        hit, gone = np.zeros(1, np.int32), 0.
        while gone < reach:
            step = mj.mj_ray(self.sim.model, data, start+gone*direction, direction, None, True, -1, hit)
            if step < 0:
                return reach
            gone += step
            if not self.own[hit[0]]:
                return min(reach, max(.3, gone-.15))
            gone += .02
        return reach

    def _follow(self, data):
        forward = data.xmat[self.base].reshape(3, 3)[:2, 0]
        forward = np.array([*forward/np.linalg.norm(forward), 0.])
        self.heading = forward if self.heading is None else self.heading+.2*(forward-self.heading)
        ahead = self.heading/np.linalg.norm(self.heading)
        target = data.xpos[self.base]+[0, 0, .8*self.height]
        back = -2.4*ahead+[0, 0, 1.1]
        reach = (1.+self.height)*.55*np.linalg.norm(back)
        back /= np.linalg.norm(back)
        place = target+self._free(data, target, back, reach)*back
        look = target+.8*ahead-place
        look /= np.linalg.norm(look)
        right = np.cross(look, [0, 0, 1])
        right /= np.linalg.norm(right)
        data.cam_xpos[self.camera] = place
        data.cam_xmat[self.camera] = np.column_stack((right, np.cross(right, look), -look)).ravel()


class Views:
    """The pictures for a person who drives. Each is drawn while the physics goes on, so it arrives one picture later."""

    def __init__(self, sim, cameras):
        self.sim, self.cameras, self.count = sim, cameras, 0
        self.artist = sim._renderer = _Artist(sim)
        self.chase, self.pending = Chase(sim), {}

    def draw(self):
        """The outside picture every time, the others in turn, every fifth time."""
        ready = {name: picture.result() for name, picture in self.pending.items()}
        due = [self.cameras[0].name]
        if len(self.cameras) > 1 and self.count % 5 == 0:
            due.append(self.cameras[1+self.count//5 % (len(self.cameras)-1)].name)
        self.count += 1
        scene = self.chase.scene()
        self.pending = {name: self.artist.submit(scene, name) for name in due}
        if self.sim.liquid or not ready:
            ready = {name: picture.result() for name, picture in self.pending.items()}
        return ready
