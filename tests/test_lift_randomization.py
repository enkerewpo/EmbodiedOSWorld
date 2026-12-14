"""Check domain independence, applied geometry, 30 Hz timing and failure history."""
import json
from pathlib import Path
import runpy

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.episodes.collection import sample_tick
from embodiedosworld.episodes.episode import LiftHistory
from embodiedosworld.scenes.randomization import FACTORS, sample
from embodiedosworld.simulation import Simulation


def test_fractional_sampling():
    ticks = np.array([sample_tick(i, 1000, 30) for i in range(79)])
    assert ticks[:5].tolist() == [0, 33, 67, 100, 133]
    assert ticks[-1] == 2600
    assert set(np.diff(ticks)) == {33, 34}
    assert np.max(abs(ticks - np.arange(79)*1000/30)) < .5
    for fps in (0, -1, True, 30.5, 1001):
        with pytest.raises(ValueError):
            sample_tick(0, 1000, fps)


def test_independent_domains():
    assert sample(0) is None
    for seed in range(50):
        all_on = sample(seed, ["all"])
        assert all_on == sample(seed, list(reversed(FACTORS)))
        assert set(FACTORS) == set(all_on["factors"])
        for name in FACTORS:
            solo = sample(seed, [name])
            assert all(all_on[k] == v for k, v in solo.items() if k != "factors")
        hard = sample(seed, ["all"], outer_mm=100)
        assert max(map(abs, all_on["offset_m"])) <= .08
        assert .08 < max(map(abs, hard["offset_m"])) <= .1
        for key in all_on.keys() - {"offset_m", "outer_mm"}:
            assert all_on[key] == hard[key]
    for invalid in (dict(outer_mm=80), dict(xy_mm=101), dict(camera_mm=-1)):
        with pytest.raises(ValueError):
            sample(42, ["all"], **invalid)
    with pytest.raises(ValueError):
        sample(42, ["yaw"], outer_mm=100)


@pytest.mark.parametrize("room", [dict(kitchen=True), dict(kitchen="modeled", legacy_objects=True)])
def test_geometry_and_calibration(room):
    domain = sample(17, ["all"])
    with Simulation(**room) as fixed, Simulation(
            **room, domain=domain, camera_width=128) as varied:
        cup = varied.data.body("cup")
        np.testing.assert_allclose(cup.xpos[:2], fixed.data.body("cup").xpos[:2]+domain["offset_m"])
        assert np.arctan2(cup.xmat[3], cup.xmat[0]) == pytest.approx(np.deg2rad(domain["yaw_deg"]))
        for name, present in domain["present"].items():
            assert (mj.mj_name2id(varied.model, mj.mjtObj.mjOBJ_BODY, name) >= 0) == present
        assert varied.model.geom("table").matid[0] >= 0
        np.testing.assert_allclose(varied.model.light_diffuse, fixed.model.light_diffuse *
                                   domain["intensity"] * np.array(domain["rgb_gain"]), rtol=1e-6)
        for name, offset in domain["cameras"].items():
            np.testing.assert_allclose(varied.model.camera(name).pos,
                                       fixed.model.camera(name).pos + offset["translation_m"])
            assert not np.allclose(varied.model.camera(name).quat, fixed.model.camera(name).quat)
        picture = varied.camera.capture()
        rgb, depth, K = picture.rgb, picture.depth, picture.K
        assert rgb.shape == (96, 128, 3) and depth.shape == (96, 128)
        assert K[0, 2] == 63.5 and K[1, 2] == 47.5


def test_lift_history():
    with Simulation(kitchen=True) as sim:
        history = LiftHistory(sim)
        assert history.report(False, False)["failure_category"] == "never grasped"
        event = {"predicates": {"(grasped cup)": True}, "held": 19}
        history.sample(11, event, sim)
        assert history.report(False, False)["failure_category"] == "dropped"
        assert history.report(False, True)["failure_category"] == "missed hold"
        assert history.max_hold == 19
        # Move one free distractor into a finger to exercise contact filtering.
        block = sim.model.body("block0")
        sim.data.joint(block.jntadr[0]).qpos[:3] = sim.data.body("left_finger").xipos
        mj.mj_forward(sim.model, sim.data)
        history.sample(12, event, sim)
        assert history.report(False, False)["failure_category"] == "collision"
        assert history.first_collision["tick"] == 12
        assert history.report(True, True)["failure_category"] is None


def test_failure_index(tmp_path):
    discover = runpy.run_path(str(Path(__file__).parents[1]/"scripts/view_data.py"))["discover"]
    for i, category in enumerate(("never grasped", "dropped", "missed hold", "collision", None)):
        folder = tmp_path / str(i)
        folder.mkdir()
        meta = dict(schema="recording.v1", task="lift_cup", robot="panda", seed=i, frames=78,
                    source="policy", success=i == 4, verdict={"failure_category": category})
        (folder/"episode.json").write_text(json.dumps(meta), encoding="utf-8")
    assert [r["failure_category"] for _, r in discover(tmp_path)] == [
        "never grasped", "dropped", "missed hold", "collision", ""]
