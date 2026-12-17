"""A room switch must keep the scored task and use only the robot assets."""
import json
from pathlib import Path
import sys

import pytest

from embodiedosworld import SCENES, cli, quickstart
from embodiedosworld.episodes.episode import Checker, load_episode, scene_options, validate_episode
from embodiedosworld.episodes.record import settle
from embodiedosworld.scenes.compose import particle_counts
from embodiedosworld.simulation import Simulation
from embodiedosworld.connect.server import World


ROOT = Path(__file__).resolve().parents[1]
CHANGES = ROOT / "episodes/changes.json"


@pytest.mark.parametrize("scene", SCENES)
def test_quickstart_scene(monkeypatch, scene):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["eosworld", "quickstart", "--scene", scene])
    monkeypatch.setattr(quickstart, "preflight", lambda: None)
    calls = []

    def stand_in(clock, kitchen, *, scene, window):
        calls.append((clock, scene))
        raise RuntimeError("enough")

    monkeypatch.setattr(quickstart.subprocess, "run", lambda cmd, **kw: calls.append(cmd[1:]))
    monkeypatch.setattr(quickstart, "trial", stand_in)
    cli.main()
    assert calls == [["-m", "embodiedosworld.downloads.fetch_panda"], ("lockstep", scene)]


def test_conflicting_switches(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "argv", ["eosworld", "quickstart", "--scene", "patio", "--kitchen", "modeled"])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    with pytest.raises(ValueError, match="either"):
        World(CHANGES, tmp_path, modeled=True, scene="patio")
    with pytest.raises(ValueError, match="kitchen-specific"):
        World(ROOT / "episodes/pour.json", tmp_path, scene="patio")


@pytest.mark.parametrize("changes", [{"scene": "unknown"}, {"scene": None},
                                     {"kitchen": True}, {"legacy_objects": True},
                                     {"instance": "apartment-01/test"}])
def test_invalid_manifest(changes):
    cfg = load_episode(CHANGES, scene="connected")
    with pytest.raises(ValueError):
        validate_episode(dict(cfg, **changes))


@pytest.mark.parametrize("scene", SCENES)
def test_worker_manifest(scene, tmp_path):
    cfg = dict(load_episode(CHANGES), robot="tiago", instance=f"{scene}-01/test", scene=scene)
    path = tmp_path / "instance.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    world = World(path, tmp_path / "trial")
    assert world.cfg == cfg
    assert scene_options(world.cfg) == dict(scene=scene, particles=8, liquid=None)


def test_manifest_scene_preserves_task_location(tmp_path):
    path = ROOT / "episodes/scenes/connected.json"
    world = World(path, tmp_path)
    assert world.cfg["robot"] == "tiago"
    assert scene_options(world.cfg)["scene"] == "connected"
    with pytest.raises(ValueError, match="instance"):
        World(path, tmp_path, scene="patio")


@pytest.mark.parametrize("scene", SCENES)
def test_scored_start(scene, tmp_path):
    cfg = World(CHANGES, tmp_path, scene=scene).cfg
    assert cfg == dict(load_episode(CHANGES), scene=scene, instance=f"{scene}-01/start-001")
    with Simulation(cfg["robot"], **scene_options(cfg)) as sim:
        settle(sim, cfg)
        checker = Checker(sim, cfg, CHANGES.parent)
        assert particle_counts(sim.data) == {"cup": 8, "mug": 0, "bowl": 0}
        assert sim.model.camera("observer").id >= 0
        for event in cfg["events"]:
            checker.event(event)
            checker.ack(event["seq"], event["tick"])
            checker.sample(event["tick"])
        assert not checker.violations
