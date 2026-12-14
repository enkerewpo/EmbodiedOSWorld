"""Every episode for agents can be solved with the tools that an agent has."""
import math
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

EPISODES = ROOT / "episodes" / "agents"
AHEAD = (.5, .5, .5, .5)


class Solver:
    """Knows where things are, but acts only through the tools."""

    def __init__(self, robot):
        self.robot, self.sim = robot, robot.sim

    def use(self, name, **args):
        return self.robot.use(name, args)

    def go(self, device, name, limit=12, **args):
        assert self.use(name, **args) in ("accepted", "hold requested")
        while (done := self.use("wait", device=device, timeout_ms=12000))["status"] == "running":
            limit -= 12
            assert limit > 0, f"{name} did not end"
            self.read()
        return done["status"]

    def tcp(self, xyz, wxyz, speed=.3):
        return self.go("arm", "move_tcp", 36, xyz_m=[float(v) for v in xyz], wxyz=list(wxyz), speed_m_s=speed)

    def grip(self, width, force=20.):
        return self.go("gripper", "set_gripper", width_m=width, force_n=force)

    def at(self, body):
        return self.sim.in_base(self.sim.data.body(files.engine_name(body)).xpos, np.array([1., 0, 0, 0]))[0]

    def drive(self, meters, speed=.3):
        self.go("base", "move_base", 60, linear_m_s=math.copysign(speed, meters), angular_rad_s=0, sideways_m_s=0,
                seconds=abs(meters)/speed)

    def visit(self, x, y, yaw):
        assert self.go("base", "navigate", 120, x_m=float(x), y_m=float(y), yaw_rad=yaw) == "reached"

    def read(self):
        if self.use("inbox"):
            self.use("ack")


def tidy(s):
    down = s.use("state")["wxyz"]
    basket = s.at("basket.n.01_1")
    for name, side in (("block.n.01_2", .04), ("block.n.01_1", -.04)):
        block, goal = s.at(name), basket + [side, 0, 0]
        s.grip(.08)
        s.tcp(block + [0, 0, .15], down)
        s.tcp(block, down)
        s.grip(0.)
        s.read()
        for spot in (block + [0, 0, .25], goal + [0, 0, .25], goal + [0, 0, .12]):
            s.tcp(spot, down)
        s.grip(.08)
        s.tcp(goal + [0, 0, .25], down)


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
    x, y, z = s.sim.data.body("line:stop").xpos
    s.use("set_gripper", width_m=0, force_n=20)
    s.visit(x+.3, y-.87, math.pi/2)
    button = s.at("line:stop")
    s.tcp(button - [.10, 0, 0], AHEAD, .5)
    s.tcp(button + [.03, 0, 0], AHEAD, .2)


def visit(s):
    s.visit(-6.4, 8.4, 0)
    s.drive(3)
    s.drive(2.9)
    s.visit(1, 8.4, math.pi/2)
    s.drive(3.6)
    s.visit(7, 12.5, 0)


SOLUTIONS = dict(tidy=tidy, drawer=drawer, conveyor=conveyor, visit=visit)


@pytest.mark.parametrize("path", sorted(EPISODES.glob("*.json")), ids=lambda p: p.stem)
def test_solvable(path):
    episode = load_episode(path)
    with Simulation(episode["robot"], **scene_options(episode)) as sim:
        robot = worker.EpisodeWorker(sim, episode, path.parent)
        solver = Solver(robot)
        solver.read()
        SOLUTIONS[path.stem.split(".")[0]](solver)
        print(path.stem, robot.tick/1000, "s")
        result = robot.finish()
    assert result["success"], result["worker"]
