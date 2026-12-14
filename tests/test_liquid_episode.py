"""Check the episode path independently of the scripted demonstrations."""
import json
from pathlib import Path
import subprocess
import sys

import imageio_ffmpeg
import pytest

from embodiedosworld.episodes.episode import load_episode
from embodiedosworld.predicates import Predicates
from embodiedosworld.simulation import Simulation
from embodiedosworld.connect.server import World, serve

_ROOT = Path(__file__).parents[1]


def test_pbf_config(tmp_path):
    cfg = load_episode(_ROOT/"episodes/pour.json")
    assert cfg["kitchen"] == "real"
    path = tmp_path/"bad.json"
    for value in ({"particles": -1}, {"volume_ml": 0}, {"backend": "typo"}, {"unknown": 1}):
        path.write_text(json.dumps(dict(cfg, liquid=value)), encoding="utf-8")
        with pytest.raises(ValueError, match="liquid"):
            load_episode(path)
    with pytest.raises(ValueError, match="mutually exclusive"):
        Simulation(particles=4, liquid=True)


def test_liquid_predicates_follow_water():
    with Simulation(liquid=dict(particles=128, volume_ml=40., backend="cpu")) as sim:
        state = Predicates(sim)
        assert not state.drops
        assert state.test("filled", "cup", "water")
        assert state.test("volume_at_least", "cup", 40)
        assert not state.test("volume_at_least", "bowl", 1)
        assert not state.test("spilled", "water")
        # Move the source, leaving the particles at their original coordinates.
        joint = sim.model.body("cup").jntadr[0]
        sim.data.joint(joint).qpos[0] -= .12
        sim.step(180)
        assert state.test("spilled", "water")
        assert not state.test("filled", "cup")
        assert state.volume_ml("spilled") > 0
        assert sum(sim.liquid.volumes().values()) == pytest.approx(40.)


def test_recorded_liquid_stream(tmp_path):
    cfg = load_episode(_ROOT/"episodes/changes.json")
    cfg.pop("particles")
    cfg.update(liquid=dict(particles=128, volume_ml=40., backend="cpu"),
               settle_ticks=60, end_tick=40, events=[],
               checks=[{"always": ["volume_at_least", "cup", 39]}],
               camera_ticks=20, video_ticks=20)
    episode = tmp_path/"liquid.json"
    episode.write_text(json.dumps(cfg), encoding="utf-8")
    output = tmp_path/"trial"
    # Resolve the wheel executable directly, even on hosts with /usr/bin/ffmpeg.
    assert Path(imageio_ffmpeg.get_ffmpeg_exe()).exists()
    world = World(episode, output)
    server, port = serve(world, "127.0.0.1:0")
    try:
        subprocess.run([sys.executable, str(_ROOT/"scripts/client.py"), "--noop",
                        "--address", f"127.0.0.1:{port}"], check=True, timeout=120)
    finally:
        server.stop(5).wait()
    assert world.done.wait(5) and world.error is None
    result = json.loads((output/"result.json").read_text(encoding="utf-8"))
    assert result["success"] and result["volumes_ml"]["cup"] == 40.
    assert "liquid/000000020.npz" in result["sha256"]
    assert json.loads((output/"volumes.json").read_text(encoding="utf-8"))["tick"] == [0, 20, 40]
    assert imageio_ffmpeg.count_frames_and_secs(str(output/"observer.mp4"))[0] == 2
