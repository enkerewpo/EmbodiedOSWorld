"""Every trial of the scoreboard can be done with the tools that an agent has.

Continuous integration runs one layout of each episode. EOW_EVERY_LAYOUT=1 runs all three.
"""
import math
import os
from pathlib import Path
import sys

import numpy as np
import pytest

from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.scenes import files
from embodiedosworld.simulation import Simulation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents"))
import worker
sys.path.pop(0)

EPISODES = ROOT / "episodes" / "scoreboard"
AHEAD = (.5, .5, .5, .5)
TUCKED = [.2, -1.34, -.2, 1.94, -1.57, 1.37, 0.]  # PAL's home pose of TIAGo, which fits through a door
OUT = [.547505, .973002, -.982284, 1.754063, 1.016239, -1.095231, .144581]  # how TIAGo starts, ready to reach


class Solver:
    """Knows where things are, but acts only through the tools. Repeats what a faulty device did not do."""

    def __init__(self, robot):
        self.robot, self.sim = robot, robot.sim
        self.tucked = False

    def use(self, name, **args):
        return self.robot.use(name, args)

    def read(self):
        if self.use("inbox"):
            self.use("ack")

    def until(self, test, seconds=60):
        for _ in range(seconds*10):
            if test():
                return
            self.use("state")
        raise AssertionError("Waited too long")

    def go(self, device, name, limit=12, **args):
        while True:
            self.until(lambda: device not in self.robot.stalled)
            assert self.use(name, **args) in ("accepted", "hold requested")
            left = limit
            while (done := self.use("wait", device=device, timeout_ms=12000))["status"] == "running":
                left -= 12
                assert left > 0, f"{name} {args} did not end"
                self.read()
            if device not in self.robot.stalled:
                return done["status"]

    def tcp(self, xyz, wxyz, speed=.3):
        return self.go("arm", "move_tcp", 36, xyz_m=[float(v) for v in xyz], wxyz=list(wxyz), speed_m_s=speed)

    def grip(self, width, force=20.):
        return self.go("gripper", "set_gripper", width_m=width, force_n=force)

    def at(self, body):
        return self.sim.in_base(self.sim.data.body(files.engine_name(body)).xpos, np.array([1., 0, 0, 0]))[0]

    def place(self):
        return self.sim.data.body("base_link").xpos[:2].copy()

    def drive(self, meters, speed=.3):
        start = self.place()
        while (left := abs(meters)-np.linalg.norm(self.place()-start)) > .04:
            before = self.place()
            self.go("base", "move_base", 60, linear_m_s=math.copysign(speed, meters), angular_rad_s=0, sideways_m_s=0,
                    seconds=float(min(left/speed, 12)))
            assert np.linalg.norm(self.place()-before) > .02, f"Stuck at {self.place().round(2)}"

    def visit(self, x, y, yaw, *around):
        """Go to (x, y), or to the first place `around` it that is free. Close is enough when furniture stops the turn."""
        for dx, dy in ((0, 0), *around):
            end = self.go("base", "navigate", 120, x_m=float(x+dx), y_m=float(y+dy), yaw_rad=yaw)
            if end == "reached" or np.linalg.norm(self.place()-[x+dx, y+dy]) < .1:
                return
        raise AssertionError((x, y, end))

    def tuck(self, pose=TUCKED):
        self.go("arm", "move_joints", 36, position_rad=pose, speed_rad_s=.5)
        self.tucked = pose is TUCKED

    def press(self, name, across=0., distance=.87):
        """Stand in front of a button and push it. `across` is the direction to look in."""
        ahead, left = (np.array([math.cos(a), math.sin(a)]) for a in (across, across+math.pi/2))
        tucked = self.tucked
        if tucked:
            self.tuck(OUT)
        self.grip(0.)
        self.visit(*(self.sim.data.body(name).xpos[:2]-distance*ahead+.3*left), across)
        button = self.at(name)
        self.tcp(button - [.10, 0, 0], AHEAD, .5)
        self.tcp(button + [.03, 0, 0], AHEAD, .2)
        self.tcp(button - [.15, 0, 0], AHEAD, .5)
        if tucked:
            self.tuck()


def pick(s, name, down):
    block = s.at(name)
    s.grip(.08)
    s.tcp(block + [0, 0, .15], down)
    s.tcp(block, down)
    s.grip(0.)
    s.read()
    s.tcp(block + [0, 0, .25], down)


def tidy(s):
    down = s.use("state")["wxyz"]
    basket = s.at("basket.n.01_1")
    for name, side in (("block.n.01_2", .04), ("block.n.01_1", -.04)):
        pick(s, name, down)
        goal = basket + [side, 0, 0]
        s.tcp(goal + [0, 0, .25], down)
        s.tcp(goal + [0, 0, .12], down)
        s.grip(.08)
        s.tcp(goal + [0, 0, .25], down)


def stack(s):
    down = s.use("state")["wxyz"]
    pick(s, "block.n.01_1", down)
    goal = s.at("block.n.01_2") + [0, 0, .052]
    s.tcp(goal + [0, 0, .15], down)
    s.tcp(goal, down, .1)
    s.grip(.08)
    s.tcp(goal + [0, 0, .2], down)


def drawer(s):
    handle = s.at("drawer.n.01_1") + [-.277, 0, 0]
    width = s.use("state")["max_width_m"]
    s.grip(width)
    s.tcp(handle - [.15, 0, 0], AHEAD)
    s.read()
    s.tcp(handle, AHEAD, .1)
    s.grip(0., 30.)
    s.drive(-.31, .1)
    s.grip(width)


def conveyor(s):
    s.press("line:stop", math.pi/2)


def cafe(s):
    s.visit(-6.4, 8.4, 0)
    s.drive(5.9)
    s.visit(1, 8.4, math.pi/2)
    s.drive(2.2)
    s.visit(5.8, 12.7, 0)


def reading_room(s):
    s.visit(-2.5, 1, math.pi)
    s.visit(-6, 1.5, math.pi)


def path(s):
    for x, y in ((0, 4.9), (4.8, 5.6), (8.6, 6.2)):
        s.visit(x, y, 0, (0, -.7), (0, .7), (-.7, 0))


def hall(s):
    path(s)
    s.visit(9.4, 9.6, math.pi, (0, -.6))
    s.drive(5.6)
    s.tuck()
    s.visit(0, 9.2, math.pi/2)
    s.drive(2.8)
    s.visit(.6, 16.5, math.pi/2)
    s.visit(0, 17.8, math.pi)


def parcel(s):
    path(s)
    s.press("locker:key_7")


def elevator(s):
    hall(s)
    lift = next(b for b in s.sim.blocks["office"].inner if b.name == "elevator")
    # Call from the doorway and retract before turning, within the eight-second door hold.
    entry = s.sim.data.body("office:elevator:up_1").xpos[:2] - np.array([1.17, .57])/math.sqrt(2)
    s.visit(*entry, math.pi/4)
    s.tuck(OUT)
    s.press("office:elevator:up_1", math.pi/4)
    s.tuck(OUT)
    s.until(lambda: lift.state == dict(floor=1, moving=False, door="open"))
    s.visit(*entry, math.pi/2)
    s.drive(1.5)
    s.press("office:elevator:floor_3", distance=.8)
    s.tuck(OUT)
    s.visit(-5.7, 20.3, -math.pi/2)
    s.until(lambda: lift.state == dict(floor=3, moving=False, door="open"))
    s.drive(2.5)


SOLUTIONS = dict(cafe=cafe, reading_room=reading_room, hall=hall, tidy=tidy, stack=stack, drawer=drawer,
                 conveyor=conveyor, parcel=parcel, elevator=elevator)
LAYOUTS = [(path, layout) for i, path in enumerate(sorted(EPISODES.glob("*.json")))
           for layout in ((1, 2, 3) if os.getenv("EOW_EVERY_LAYOUT") else (i % 3 + 1,))]


@pytest.mark.parametrize("path,layout", LAYOUTS, ids=lambda v: getattr(v, "stem", v))
def test_solvable(path, layout):
    episode = load_episode(path, layout=layout)
    with Simulation(episode["robot"], **scene_options(episode)) as sim:
        robot = worker.EpisodeWorker(sim, episode, path.parent)
        solver = Solver(robot)
        solver.read()
        SOLUTIONS[path.stem.split(".")[0]](solver)
        solver.read()
        print(path.stem, layout, robot.tick/1000, "s of", robot.end/1000)
        result = robot.finish()
    assert result["success"], result
    assert not robot.waiting, "The change or the fault came too late to matter"
