"""What changes when a person drives the robot: more pictures, no depth, and a camera that follows."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import json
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
    """A copy of the scene in which the outside camera flies behind a robot that moves around.

    `view` is how far a person has turned it around the robot and raised it, in degrees, and how far it is drawn back.
    """

    def __init__(self, sim):
        self.sim, self.data, self.heading = sim, copy(sim.data), None
        self.view = [0., 0., 1.]
        self.camera = sim.model.camera(sim.camera.name).id
        if sim.base:
            self.base = sim.model.body(sim.robot.base).id
            root = sim.model.body_rootid
            self.own = root[sim.model.geom_bodyid] == root[self.base]
            head = sim.cameras.get("head")
            self.height = sim.data.camera(head.name).xpos[2]-sim.data.xpos[self.base, 2] if head else .4

    def scene(self):
        """The scene as it is now, for a renderer."""
        mj.mj_copyData(self.data, self.sim.model, self.sim.data)
        if self.sim.base:
            self._follow(self.data)
        elif self.view != [0., 0., 1.]:
            self._orbit(self.data)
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
        turn, raised, back = self.view
        forward = data.xmat[self.base].reshape(3, 3)[:2, 0]
        forward = forward/np.linalg.norm(forward)
        self.heading = forward if self.heading is None else self.heading+.2*(forward-self.heading)
        angle = np.arctan2(self.heading[1], self.heading[0])+np.radians(turn)
        ahead = np.array([np.cos(angle), np.sin(angle), 0.])
        target = data.xpos[self.base]+[0, 0, .8*self.height]
        up = np.radians(np.clip(24.6+raised, -10, 85))
        away = np.array([0, 0, np.sin(up)])-np.cos(up)*ahead
        reach = 1.45*(1.+self.height)*back
        place = target+self._free(data, target, away, reach)*away
        self._look(data, place, target+.8*np.cos(up)*ahead)

    def _orbit(self, data):
        """A robot that stands still has a fixed camera. It turns around what is in the middle of its picture."""
        turn, raised, back = self.view
        place, forward = data.cam_xpos[self.camera].copy(), -data.cam_xmat[self.camera].reshape(3, 3)[:, 2]
        distance = mj.mj_ray(self.sim.model, data, place, forward, None, True, -1, np.zeros(1, np.int32))
        center = place+(distance if 0 < distance < 5 else 1.5)*forward
        away = place-center
        reach = np.linalg.norm(away)
        angle = np.arctan2(away[1], away[0])+np.radians(turn)
        up = np.radians(np.clip(np.degrees(np.arcsin(away[2]/reach))+raised, 2, 88))
        away = np.array([np.cos(up)*np.cos(angle), np.cos(up)*np.sin(angle), np.sin(up)])
        self._look(data, center+back*reach*away, center)

    def _look(self, data, place, at):
        look = (at-place)/np.linalg.norm(at-place)
        right = np.cross(look, [0, 0, 1])
        right /= np.linalg.norm(right)
        data.cam_xpos[self.camera] = place
        data.cam_xmat[self.camera] = np.column_stack((right, np.cross(right, look), -look)).ravel()


class Views:
    """The pictures for a person who drives. Each is drawn while the physics goes on, so it arrives one picture later."""

    def __init__(self, sim, cameras):
        self.sim, self.count = sim, 0
        self.artist = sim._renderer = _Artist(sim)
        self.chase, self.pending = Chase(sim), {}
        self.main, self.side = cameras[0].name, cameras[1].name if len(cameras) > 1 else None

    def listen(self, wishes):
        """Lines of JSON from the window. Which cameras to show and how the outside camera is turned."""
        for line in wishes:
            wish = json.loads(line)
            self.main, self.side = wish.get("main", self.main), wish.get("side", self.side)
            self.chase.view = wish.get("view", self.chase.view)

    def draw(self):
        """The large picture every time, the small one every third time."""
        ready = {name: picture.result() for name, picture in self.pending.items()}
        due = [self.main] if self.count % 3 or not self.side else [self.main, self.side]
        self.count += 1
        scene = self.chase.scene()
        self.pending = {name: self.artist.submit(scene, name) for name in due}
        if self.sim.liquid or not ready:
            ready = {name: picture.result() for name, picture in self.pending.items()}
        return ready
