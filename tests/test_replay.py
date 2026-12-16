"""Recorded lighting is evaluated at capture time and portable across machines."""
import gzip
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

import mujoco as mj
import numpy as np

from embodiedosworld.rendering.export import Exporter
from embodiedosworld.scenes.light import LightState


def test_replay_uses_captured_emitters_and_copies_sky(tmp_path, monkeypatch):
    from embodiedosworld.rendering import lighting
    from embodiedosworld.rendering.ovrtx_scene import light_transform

    builds = []
    build = lighting.build_lighting

    def counted(*args, **kwargs):
        builds.append(1)
        return build(*args, **kwargs)

    monkeypatch.setattr(lighting, "build_lighting", counted)
    model = mj.MjModel.from_xml_string('<mujoco><worldbody><geom size=".1"/></worldbody></mujoco>')
    data = mj.MjData(model)
    control = LightState(SimpleNamespace(model=model, data=data))
    export = Exporter(model, tmp_path)
    expected = []
    for tick, time in enumerate(("12:00", "23:59", "00:01")):
        control.set(time=time, speed=60)
        expected.append(dict(control.environment))
        export.record(data, tick)
    export.close()
    assert len(builds) == 1
    with gzip.open(tmp_path / "poses.jsonl.gz", "rt") as stream:
        rows = [json.loads(line) for line in stream]
    replay = runpy.run_path(str(Path(__file__).parents[1] / "scripts/replay.py"))
    # Random access and frame skipping must not integrate the speed a second time.
    for index in (2, 0, 1, 2):
        row, env = rows[index], expected[index]
        sources, settings = replay["_recorded_lighting"](row, tmp_path)
        sun = next(s for s in sources if s["type"] == "DistantLight")
        np.testing.assert_allclose(sun["inputs:intensity"], env["sun_power"] / np.pi, rtol=1e-6)
        np.testing.assert_allclose(sun["xformOp:transform"], light_transform((0., 0., 0.), env["sun"]))
        dome = next(s for s in sources if s["type"] == "DomeLight")
        copied = Path(dome["inputs:texture:file"])
        assert copied.parent == tmp_path / "lighting"
        assert copied.read_bytes() == Path(env["sky_file"]).read_bytes()
        assert settings["night"] == (env["elevation"] < 0)
        assert not Path(row["lighting"]["sources"][1]["inputs:texture:file"]).is_absolute()
    assert replay["_recorded_lighting"]({"tick": 0}, tmp_path) is None


def test_replay_resolves_resources_without_changing_recording(tmp_path):
    replay = runpy.run_path(str(Path(__file__).parents[1] / "scripts/replay.py"))
    row = {"lighting": {"sources": [{"inputs:shaping:ies:file": "lighting/lamp.ies"}],
                        "settings": {"exposure": 1}}}
    sources, settings = replay["_recorded_lighting"](row, tmp_path)
    assert sources[0]["inputs:shaping:ies:file"] == str(tmp_path / "lighting/lamp.ies")
    assert row["lighting"]["sources"][0]["inputs:shaping:ies:file"] == "lighting/lamp.ies"
    assert settings == {"exposure": 1}


def test_replay_preserves_advancing_clock_across_midnight(tmp_path):
    model = mj.MjModel.from_xml_string('''<mujoco>
      <custom><text name="eow:emission:pane" data='{"geom":"pane","color":[2,1,0.2],"diffuse":[0.3,0.2,0.1]}'/></custom>
      <worldbody><geom name="pane" size=".1"/></worldbody></mujoco>''')
    data = mj.MjData(model)
    control = LightState(SimpleNamespace(model=model, data=data))
    control.set(time="23:59", date="2026-06-21", speed=3600, lamps=True)
    export = Exporter(model, tmp_path)
    export.record(data, 0)
    stage, snapshot = export._light_stage, export._light_snapshot
    export.record(data, 1)
    assert export._light_snapshot is snapshot
    for _ in range(20):
        control.tick()
    export.record(data, 20)
    assert export._light_stage is stage
    control.set(lamps=False)
    export.record(data, 21)
    export.close()
    replay = runpy.run_path(str(Path(__file__).parents[1] / "scripts/replay.py"))
    rows = list(replay["frames"](tmp_path, 0, None, 1))
    assert rows[0]["light"]["date"] == "2026-06-21"
    assert rows[2]["light"]["date"] == "2026-06-22"
    assert rows[-1]["light"] == control.state
    assert list(replay["frames"](tmp_path, 2, 3, 1)) == [rows[2]]
    assert rows[2]["lighting"] != rows[0]["lighting"]
    assert rows[0]["lighting"]["surfaces"]["geom_0_pane"] == {
        "emission": [2., 1., .2], "diffuse": [.3, .2, .1]}
    assert rows[-1]["lighting"]["surfaces"]["geom_0_pane"]["emission"] == [0., 0., 0.]
