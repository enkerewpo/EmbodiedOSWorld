"""Lighting authoring and episode scheduling, without renderer downloads."""
import json
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.scenes import files
from embodiedosworld.episodes.episode import Checker, _check_events, due
from embodiedosworld.episodes.trial import Trial


def test_scene_light_optional_and_validated():
    original = dict(schema="scene.v1", ground="paving")
    assert "light" not in files.read(original)
    assert files.read(dict(original, light={"time": "18:00", "lamps": False}))["light"]["time"] == "18:00"
    for light in (None, [], {"time": "25:00"}, {"unknown": True}):
        with pytest.raises(ValueError, match="light"):
            files.read(dict(original, light=light))


def test_light_event_validation_and_independent_schedule():
    event = dict(seq=2, tick=20, op="light", light={"time": "20:00", "lamps": False})
    cfg = dict(events=[event], end_tick=100, robot="panda")
    assert _check_events(cfg) == ({2}, set())
    waiting = [dict(seq=1, tick=0, op="add", on="arm", after_ticks=50), event]
    assert due(waiting, 20, {}) == [event]
    event["light"] = {"time": "bad"}
    with pytest.raises(ValueError):
        _check_events(cfg)


def test_light_event_applied_and_recorded_without_task_ack():
    calls, records = [], []
    checker = Checker.__new__(Checker)
    checker.outcomes, checker.active = {}, {}
    trial = Trial.__new__(Trial)
    trial.tick, trial.faults, trial.revisions, trial.pending = 20, [], {}, {}
    trial.checker = checker
    trial.rec = SimpleNamespace(log=lambda *a, **k: records.append((a, k)))
    trial.hw = SimpleNamespace(sim=SimpleNamespace(light=SimpleNamespace(set=lambda **k: calls.append(k))))
    event = dict(seq=1, tick=20, op="light", light={"time": "20:00", "speed": 60})
    assert not trial.advance_schedule([event])
    assert calls == [{"time": "20:00", "speed": 60}]
    assert records[0][1]["effective"] == event
    assert not checker.outcomes[1]["ack_required"]
    assert not trial.revisions and not trial.pending


def test_check_override_invalid_json_object_is_reported(tmp_path):
    from embodiedosworld.author import check
    scene = tmp_path/"scene.json"
    scene.write_text(json.dumps(dict(schema="scene.v1", ground="paving")))
    result = check(scene, light=[])
    assert not result["ok"] and "JSON object" in result["problems"][0]


def test_runtime_light_is_opt_in_and_updates_in_place():
    from embodiedosworld.scenes.light import LightState, get
    model = mj.MjModel.from_xml_string('<mujoco><worldbody><light directional="true" dir="0 0 -1"/></worldbody></mujoco>')
    sim = SimpleNamespace(model=model, data=mj.MjData(model))
    original = model.light_diffuse.copy()
    controller = LightState(sim)
    assert controller.state is None
    assert get(model) is controller
    np.testing.assert_array_equal(model.light_diffuse, original)
    controller.set(time="12:00")
    day = model.light_diffuse.copy()
    controller.set(time="00:00")
    assert model.light_diffuse.sum() < day.sum()
    assert controller.revision == 2
    before = controller.state
    with pytest.raises(ValueError):
        controller.set(time="bad")
    assert controller.state == before and controller.revision == 2


@pytest.mark.parametrize("source_kind", ["dict", "filename", "path", "path_without_suffix"])
def test_simulation_scene_sources_preserve_light_and_gnss(tmp_path, monkeypatch, source_kind):
    from embodiedosworld import simulation
    from embodiedosworld.rendering.daylight import environment

    scene = dict(schema="scene.v1", ground="paving",
                 light={"time": "09:00", "date": "2026-12-21"},
                 gnss={"latitude": -33.9, "longitude": 151.2, "north": 35})
    path = tmp_path / ("scene" if source_kind == "path_without_suffix" else "scene.json")
    path.write_text(json.dumps(scene))
    source = scene if source_kind == "dict" else str(path) if source_kind == "filename" else path
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
        <body name="base"/><camera name="external"/>
        <light directional="true" dir="0 0 -1"/>
        </worldbody></mujoco>''')
    built = []

    def build(name, **options):
        built.append(options["scene"])
        return model, mj.MjData(model)

    monkeypatch.setattr(simulation, "build", build)
    monkeypatch.setitem(simulation.ROBOTS, "test", SimpleNamespace(base="base", devices={}))
    with simulation.Simulation("test", scene=source) as sim:
        assert built[0]["light"] == scene["light"]
        assert sim.light.state["time"] == 9.
        assert sim.light.gnss == scene["gnss"]
        np.testing.assert_allclose(sim.light.environment["sun"],
                                   environment(scene["light"], scene["gnss"])["sun"])
        assert sim.gnss.origin == (-33.9, 151.2, 0.)
        assert sim.gnss.north == np.radians(35)


def clock(config):
    from embodiedosworld.scenes.light import LightState
    model = mj.MjModel.from_xml_string('<mujoco><option timestep=".001"/><worldbody><light directional="true"/><body pos="0 0 1"><freejoint/><geom type="sphere" size=".1"/></body></worldbody></mujoco>')
    sim = SimpleNamespace(model=model, data=mj.MjData(model))
    return sim, LightState(sim, config)


@pytest.mark.parametrize('day,next_day', [('2026-12-31', '2027-01-01'), ('2028-02-28', '2028-02-29')])
def test_moving_clock_rollover_pause_and_replay(day, next_day):
    a, first = clock(dict(time='23:59', date=day, speed=60))
    b, replay = clock(dict(time='23:59', date=day, speed=60))
    for _ in range(1500):
        first.tick()
    for _ in range(3):
        for _ in range(500):
            replay.tick()
        replay.sync()
    assert first.state == replay.state
    assert first.state['date'] == next_day
    assert first.state['time'] == pytest.approx(30 / 3600)
    first.set(speed=0)
    paused = first.state
    for _ in range(1000):
        first.tick()
    assert first.state == paused
    first.set(speed=60)
    first.tick()
    assert first.state['time'] == pytest.approx(30.06 / 3600)


def test_smooth_sun_and_fixed_environment_steps():
    sim, control = clock(dict(time=12., speed=60))
    old = dict(control.environment)
    revision = control.environment_revision
    for _ in range(1000):
        control.tick()
    assert control.environment['sun'] != old['sun']
    assert control.environment['sun_power'] != old['sun_power']
    assert control.environment['sky_file'] == old['sky_file']
    assert control.environment_revision == revision
    for _ in range(4000):
        control.tick()
    assert control.environment_revision == revision + 1
    assert control.environment['sky_file'] != old['sky_file']
    assert control.state['phase'] == 'day'


@pytest.mark.parametrize('speed', [-1, True, float('inf'), '60'])
def test_invalid_clock_speed(speed):
    with pytest.raises(ValueError, match='speed'):
        clock({'speed': speed})


def test_moving_light_does_not_change_physics():
    a, moving = clock({'speed': 60})
    b, unchanged = clock(None)
    for _ in range(1000):
        mj.mj_step(a.model, a.data)
        moving.tick()
        mj.mj_step(b.model, b.data)
        unchanged.tick()
    np.testing.assert_array_equal(a.data.qpos, b.data.qpos)
    np.testing.assert_array_equal(a.data.qvel, b.data.qvel)


def test_automatic_lamps_stagger_by_stable_name(monkeypatch):
    from itertools import count
    from embodiedosworld.blocks.builder import Builder
    from embodiedosworld.scenes.light import LightState
    from embodiedosworld.rendering import daylight
    spec = mj.MjSpec()
    a = Builder(spec, spec.worldbody.add_body(name='street'), (0, 0, 0), count(), str, [], [], {})
    for i in range(12):
        a.box('lit_white', (i, 0, 1), (.2, .2, .01))
        a._lamp((i, 0, .994), (.2, .2), lumens=600)
    model = spec.compile()
    sim = SimpleNamespace(model=model, data=mj.MjData(model))
    original = daylight.environment
    def twilight(*args, **kwargs):
        return dict(original(*args, **kwargs), elevation=6.)
    monkeypatch.setattr(daylight, 'environment', twilight)
    first = LightState(sim, {'time': '18:00'})
    names = first.state['lamps_on']
    assert 0 < len(names) < len(first._lamps)
    second = LightState(sim, {'time': '18:00'})
    assert second.state['lamps_on'] == names
    second.set(lamps=True)
    assert len(second.state['lamps_on']) == len(second._lamps)
    second.set(lamps=False)
    assert second.state['lamps_on'] == []


def test_classic_stays_readable_at_night():
    from embodiedosworld.scenes.light import LightState
    spec = mj.MjSpec()
    spec.worldbody.add_light(type=mj.mjtLightType.mjLIGHT_DIRECTIONAL, dir=(0, 0, -1), diffuse=[.5, .5, .5])
    model = spec.compile()
    sim = SimpleNamespace(model=model, data=mj.MjData(model))
    light = LightState(sim, {'time': '12:00'})
    np.testing.assert_allclose(model.light_diffuse, .5)
    light.set(time='23:00')
    np.testing.assert_allclose(model.light_diffuse, .15)
    assert model.light_dir[0, 2] < 0
    light.set(time='12:00')
    np.testing.assert_allclose(model.light_diffuse, .5)
