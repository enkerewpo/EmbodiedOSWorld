"""Scene switches must preserve each episode's objects, timing and checks."""
from pathlib import Path
import runpy
import sys

import pytest

from embodiedosworld import cli, quickstart
from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.episodes.episode import load_episode, modeled_episode, scene_options, validate_episode
from embodiedosworld.scenes.compose import particle_counts
from embodiedosworld.simulation import Simulation
from embodiedosworld.connect.server import World

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name,legacy", [("changes", True), ("pour", False)])
def test_worker_preserves_task(name, legacy, tmp_path):
    path = ROOT / "episodes" / f"{name}.json"
    original = load_episode(path)
    assert World(path, tmp_path).cfg == original
    cfg = World(path, tmp_path, modeled=True).cfg
    expected = dict(original, kitchen="modeled")
    if legacy:
        expected["legacy_objects"] = True
    assert cfg == expected == modeled_episode(cfg)
    assert scene_options(cfg)["legacy_objects"] is legacy


@pytest.mark.parametrize("kitchen,legacy", [("modeled", False), ("real", True),
                                             (True, True), ("modeled", "false")])
def test_reject_incompatible_objects(kitchen, legacy):
    cfg = dict(load_episode(ROOT / "episodes/changes.json"), kitchen=kitchen,
               legacy_objects=legacy)
    with pytest.raises(ValueError):
        validate_episode(cfg)
    with pytest.raises(ValueError):
        Simulation(**scene_options(cfg))


@pytest.mark.skipif(not (root()/"textures/wood/wood_grain_1.png").exists(),
                    reason="needs modeled table texture")
def test_modeled_quickstart_station():
    cfg = modeled_episode(load_episode(ROOT / "episodes/changes.json"))
    with Simulation(**scene_options(cfg)) as sim:
        sim.step(cfg["settle_ticks"])
        assert sim.model.joint("freezer").range[1] > .4
        assert particle_counts(sim.data) == {"cup": 8, "mug": 0, "bowl": 0}
        assert sim.data.body("cup").xpos == pytest.approx(sim.robot.station, abs=.001)


@pytest.mark.parametrize("args,kitchen", [([], "modeled"), (["--kitchen", "legacy"], "legacy")])
def test_quickstart_assets(monkeypatch, args, kitchen):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["eosworld", "quickstart", *args])
    monkeypatch.setattr(quickstart, "preflight", lambda: None)
    calls = []
    monkeypatch.setattr(quickstart.subprocess, "run", lambda cmd, **kwargs: calls.append(cmd[1:]))

    def stand_in(*args, scene, window):
        calls.append(args)
        raise RuntimeError("enough")

    monkeypatch.setattr(quickstart, "trial", stand_in)
    cli.main()
    flags = ["--oak-only"] if kitchen == "modeled" else []
    assert calls == [["-m", "embodiedosworld.downloads.fetch_panda"], ["-m", "embodiedosworld.downloads.fetch_kitchen", *flags],
                     ("lockstep", kitchen)]


@pytest.mark.parametrize("args,kitchen", [([], "real"), (["--kitchen", "modeled"], "modeled")])
def test_showcase_selection(monkeypatch, args, kitchen, tmp_path):
    main = runpy.run_path(str(ROOT / "scripts/showcase.py"))["main"]
    monkeypatch.setattr(sys, "argv", ["showcase", "--robot", "panda", "--task", "pick",
                                     "--output", str(tmp_path), *args])

    class SceneSelected(Exception):
        pass

    def simulation(robot, **options):
        assert robot == "panda"
        assert options == {"kitchen": kitchen, "liquid": None}
        raise SceneSelected

    monkeypatch.setitem(main.__globals__, "Simulation", simulation)
    with pytest.raises(SceneSelected):
        main()


@pytest.mark.parametrize("kitchen", [False, "modeled", "real"])
def test_kitchen_classic_lighting(monkeypatch, kitchen):
    import mujoco as mj
    import numpy as np
    from embodiedosworld.scenes import compose, environments, kitchen as kitchens

    def furnish(spec, origin, *, modeled, **kwargs):
        spec.add_material(name="oak")
        if not modeled:
            spec.worldbody.add_light(type=mj.mjtLightType.mjLIGHT_DIRECTIONAL)

    monkeypatch.setattr(kitchens, "add_real", furnish)
    model, _ = compose.build(kitchen=kitchen)
    directional = model.light_type == mj.mjtLightType.mjLIGHT_DIRECTIONAL
    assert directional.sum() == (1 if kitchen else 0)
    if kitchen:
        assert model.light_cutoff[-1] == 180
        np.testing.assert_allclose(model.light_diffuse[-1], [.33]*3)
    if kitchen == "modeled":
        reference = mj.MjSpec()
        environments.daylight(reference)
        expected = reference.compile()
        np.testing.assert_allclose(model.light_dir[directional], expected.light_dir)
        np.testing.assert_allclose(model.light_diffuse[directional], expected.light_diffuse)
        np.testing.assert_allclose(model.vis.headlight.ambient, expected.vis.headlight.ambient)
        assert model.ntex == expected.ntex
