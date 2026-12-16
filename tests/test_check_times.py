"""Authoring multiple light previews without rebuilding or downloading assets."""
import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from embodiedosworld.author import scene
from embodiedosworld import cli


def test_times_cli(monkeypatch, capsys, tmp_path):
    from embodiedosworld import author
    calls = []
    monkeypatch.setattr(author, "check", lambda *args: calls.append(args) or {"ok": True})
    assert cli.main(["check", str(tmp_path/"scene.json"), "--times", "08:00,22:00",
                     "--light", '{"sky":"cloudy"}', "--output", str(tmp_path)]) == 0
    assert calls[0][-2:] == ({"sky": "cloudy"}, "08:00,22:00")
    assert '"ok": true' in capsys.readouterr().out


@pytest.mark.parametrize("times", ["", "25:00", "08:00,", "08:00,08:00", []])
def test_invalid_times_fail_before_build(monkeypatch, times, tmp_path):
    monkeypatch.setattr(scene, "_simulation", lambda *a: pytest.fail("built invalid preview"))
    path = tmp_path/"scene.json"
    path.write_text(json.dumps({"schema": "scene.v1", "ground": "paving"}))
    result = scene.check(path, times=times)
    assert not result["ok"] and result["problems"]


def test_times_build_once(monkeypatch, tmp_path):
    builds, settings, captures = [], [], []
    class Light:
        state = None
        def set(self, **changes):
            settings.append(changes)
            self.state = {"sky": "cloudy", **changes}
    sim = SimpleNamespace(light=Light(), base=True)
    def build(config, robot):
        builds.append(config)
        return nullcontext(sim)
    monkeypatch.setattr(scene, "_simulation", build)
    monkeypatch.setattr(scene.files, "instances", lambda *a: {})
    monkeypatch.setattr(scene, "overlaps", lambda *a: [])
    monkeypatch.setattr(scene, "_settle", lambda *a: [])
    monkeypatch.setattr(scene, "blocked", lambda *a: [])
    monkeypatch.setattr(scene, "routes", lambda *a: ([], [], []))
    def photos(sim, config, output):
        captures.append(output)
        return [str(output/"observer.png")]
    monkeypatch.setattr(scene, "_photos", photos)
    original = {"schema": "scene.v1", "ground": "paving", "light": {"lamps": False}}
    path = tmp_path/"scene.json"
    path.write_text(json.dumps(original))
    result = scene.check(path, light={"sky": "cloudy"}, times="08:00,22:00", output=tmp_path)
    assert result["ok"]
    assert len(builds) == 1 and builds[0]["light"] == {"lamps": False, "sky": "cloudy", "time": "08:00", "speed": 0}
    assert original["light"] == {"lamps": False}
    assert settings == [{"time": "08:00", "speed": 0}, {"time": "22:00", "speed": 0}]
    assert captures == [tmp_path/"08-00", tmp_path/"22-00"]
    assert len(result["times"]) == len(result["pictures"]) == 2


def test_assets_lists_all_light_settings(monkeypatch):
    from embodiedosworld import author
    from embodiedosworld.rendering.daylight import DEFAULTS
    monkeypatch.setattr(author, "catalog", lambda: {})
    light = author.assets()["light"]
    assert set(DEFAULTS) | {"lamps"} <= light.keys()
    assert light["defaults"] == DEFAULTS
    assert light["defaults"]["speed"] == 0
