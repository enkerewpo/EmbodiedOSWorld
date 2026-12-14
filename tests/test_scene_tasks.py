"""Physical references and near misses for the three scene manifests."""
import pytest

from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.simulation import Simulation
from scripts.check_scenes import CONTROLS, EPISODES, run


@pytest.mark.parametrize("scene,control", [
    (scene, control) for scene, controls in CONTROLS.items() for control in controls
])
def test_scene_task(scene, control):
    cfg = load_episode(EPISODES / f"{scene}.json")
    with Simulation(cfg["robot"], **scene_options(cfg)) as sim:
        ticks = []
        result = run(sim, scene, control, sample=ticks.append)
        assert sim.on_step is None
    assert ticks == list(range(cfg["end_tick"] + 1))
    assert result["success"] == (control == "reference")
    assert result["witness"]
    event, = result["events"]
    assert event["timely"]
    if scene == "connected":
        if control == "reference":
            crossings = [rule["tick"] for rule in result["checks"]]
            assert len(crossings) == 4
            assert crossings == sorted(crossings)
            assert crossings[-1] < event["verified_tick"]
            assert event["predicates"]["(ontop block0 patio_table)"]
            assert event["predicates"]["(upright block0)"]
            assert 0 <= result["release"]["gap_m"] <= .03
            assert crossings[-1] < result["release"]["tick"] < result["clear_tick"]
            assert not result["recontact"]
            assert result["final_xyz"]["block0"][1] >= 3.4
            assert result["final_xyz"]["base_link"][1] <= 1
        if control == "floor_drop":
            assert not result["violations"]
            assert not event["predicates"]["(ontop block0 patio_table)"]
            assert result["final_xyz"]["block0"][2] < .03
        if control == "high_drop":
            assert result["release"]["gap_m"] > .03
            assert [k for k, ok in event["predicates"].items() if not ok] == [
                "gentle placement and retraction"
            ]
        if control == "no_return":
            assert not result["violations"]
            assert [atom for atom, ok in event["predicates"].items() if not ok] == [
                "(in_region base_link indoors)"
            ]
        if control == "wrong_object":
            assert [rule["require"] for rule in result["violations"]] == [
                ["grasped_in_region", "block0", "doorway"],
                ["grasped_in_region", "block0", "delivery"],
            ]
