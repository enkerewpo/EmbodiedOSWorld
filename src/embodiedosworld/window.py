"""A window that shows a robot at work. It runs in a process of its own, so it stays alive while the robot waits."""
import json
import math
import os
import pickle
import subprocess
import sys
from threading import Thread
import time

from . import console


class Window:
    """The side of the simulation. Closing the window lets the robot go on without it."""

    def __init__(self, sim):
        from .episodes.driving import Chase
        self.sim, self.chase = sim, Chase(sim)
        names = list(sim.cameras)
        self.main, self.side = names[0], names[1] if len(names) > 1 else None
        self.zero = 0.  # when the episode began, after the objects came to rest
        self.count, self.due, self.paused, self.stale, self.ended = 0, 0., False, False, False
        self.process = subprocess.Popen([sys.executable, "-m", "embodiedosworld.window"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE)
        Thread(target=self._listen, args=(self.process.stdout,), daemon=True).start()
        console.built = lambda percent: self._send(waiting="Preparing the first picture", part=percent/100)
        self._send(cameras=names)

    def _listen(self, wishes):
        for line in wishes:
            wish = json.loads(line)
            self.paused = wish.get("pause", self.paused)
            self.main, self.side = wish.get("main", self.main), wish.get("side", self.side)
            self.chase.view = wish.get("view", self.chase.view)
            self.stale = True
        self.paused = False  # nobody is left who could end the pause

    def _send(self, **message):
        if self.process is None:
            return
        try:
            pickle.dump(message, self.process.stdin)
            self.process.stdin.flush()
        except OSError:
            self._leave()

    def say(self, **news):
        """`task`, what the user wants, `action`, what the robot was told, or `result`."""
        self.ended = self.ended or "result" in news
        self._send(**news)

    def update(self):
        """Runs after every step. Waits here while the person has paused the robot."""
        if self.process is not None and time.monotonic() >= self.due:
            self._draw()
        while self.paused:
            self.idle()
            time.sleep(.01)

    def idle(self):
        """Follow the person's view while the robot stands still."""
        if self.stale and self.process is not None and self.count:
            self.stale = False
            self._draw()

    def _draw(self):
        """Drawing takes at most half of the time, and 30 pictures per second are enough."""
        start = time.monotonic()
        scene = self.chase.scene()
        # The large picture matters most. The other one follows every third time.
        names = [self.main] if self.count % 3 or not self.side else [self.main, self.side]
        self.count += 1
        renderer = self.sim.camera._renderer()
        pictures = {}
        for name in names:
            rgb = renderer.render(scene, self.sim.cameras[name].name, False)
            pictures[name] = rgb.tobytes(), rgb.shape[1], rgb.shape[0]
        self._send(pictures=pictures, state=state(self.sim, self.zero))
        end = time.monotonic()
        # The first picture takes long, because it prepares the scene.
        self.due = max(start+1/30, end+min(end-start, .2))

    def _leave(self):
        process, self.process, console.built = self.process, None, None
        try:
            process.stdin.close()
        except OSError:
            pass
        return process

    def close(self):
        """The window stays for a while, so that the person can look at the end."""
        if not self.ended:
            self._send(result="")
        if self.process is not None:
            self._leave()


def state(sim, zero):
    """The numbers that the panel shows."""
    numbers = dict(time=float(sim.data.time-zero))
    if sim.arm:
        numbers.update(joints=[float(q) for q in sim.arm.get_joint_positions()],
                       hand=[float(x) for x in sim.in_base(*sim.arm.get_tcp_pose())[0]])
    if sim.gripper:
        numbers["gripper"] = float(sim.gripper.get_width())
    if sim.base:
        numbers["base"] = [float(v) for v in base_velocity(sim)]
    return numbers


def describe(command):
    """A command of world.proto in words."""
    kind = command.WhichOneof("target")
    target = getattr(command, kind) if kind else None
    if kind == "tcp":
        return "Move the hand to {:.2f}, {:.2f}, {:.2f} m".format(*target.pose.xyz_m)
    if kind == "gripper":
        return f"Set the gripper to {1000*target.width_m:.0f} mm"
    if kind == "base":
        return f"Drive at {target.linear_m_s:.2f} m/s, turn at {math.degrees(target.angular_rad_s):.0f} °/s"
    return {"joints": "Move the arm", "trajectory": "Move the arm along a path", "head": "Turn the head",
            "torso": "Move the torso"}.get(kind, "An empty command")


def base_velocity(sim):
    """Forward in m/s and turning in rad/s."""
    import mujoco as mj
    import numpy as np
    motion = np.empty(6)
    mj.mj_objectVelocity(sim.model, sim.data, mj.mjtObj.mjOBJ_XBODY, sim.model.body(sim.robot.base).id, motion, 1)
    return motion[3], motion[2]


def main():
    from .panel import Panel

    def control(**wish):
        try:
            print(json.dumps(wish), flush=True)
        except OSError:
            pass

    panel = Panel(control)

    def read():
        try:
            while True:
                panel.receive(**pickle.load(sys.stdin.buffer))
        except (EOFError, pickle.UnpicklingError):
            if panel.result is None and not panel.news:
                panel.close()

    Thread(target=read, daemon=True).start()
    panel.run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    os._exit(0)  # the reader may still wait for the simulation
