"""Check the geometry and BDDL used by the kitchen demonstrations."""
from pathlib import Path
import runpy

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.simulation import Simulation

_PATH = Path(__file__).resolve().parents[1]
_SHOW = runpy.run_path(str(_PATH / "scripts" / "showcase.py"))


def test_rim_clipping():
    # A bent shank approaches the axis above the rim. The closest point in
    # the glass height interval lies on an edge, away from all vertices.
    edges = np.array([[0, 1, 2], [1, 2, 0]])
    x = np.array([.04, .00, .05])
    z = np.array([.04, .12, .04])
    assert _SHOW["_nearest"](x, z, edges, 0., .08) == pytest.approx(.02)
    assert _SHOW["_nearest"](x, z, edges, .16, .20) == np.inf


@pytest.mark.parametrize("robot", ("panda", "tiago"))
def test_glass_grasp(robot):
    if not (root() / "lightwheel").exists():
        pytest.skip("Run python -m embodiedosworld.downloads.fetch_kitchen --real for the showcase vessels")
    with Simulation(robot, kitchen="real") as sim:
        _SHOW["_camera"](sim, "pour", "external")
        sim.step(250)
        predicates = Predicates(sim)
        for task in ("pick", "stack"):
            goal = load_task(_PATH / "tasks" / f"showcase_{task}.bddl")
            assert all(goal.checks(predicates, initial=True).values())
            assert not goal(predicates)
        _, quat = sim.arm.get_tcp_pose()
        if sim.base:
            quat = _SHOW["_rotate"](quat, 2, 90)
        source = sim.data.body("glass").xpos.copy()
        clearance = _SHOW["_GlassClearance"](sim)
        gaps = []

        def check_pad():
            mj.mj_forward(sim.model, sim.data)
            gaps.append(clearance.measure())

        for z in (.16, .046):
            sim.arm.move_tcp(source + [0, 0, z], quat, speed=.32)
        sim.on_step = check_pad
        sim.gripper.close(18)
        sim.on_step = None
        assert predicates.test("grasped", "glass")
        assert min(gaps) > 0
        assert 0 <= clearance.measure() < .001
