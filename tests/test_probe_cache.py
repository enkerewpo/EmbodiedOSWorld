"""CPU probe reuse keeps visibility geometric and illumination live."""
import mujoco as mj
import numpy as np

from embodiedosworld.rendering import ibl
from embodiedosworld.rendering.studio import Part


def test_probe_reuses_rays_and_rechecks_moved_geometry(monkeypatch):
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
      <geom type="box" pos="0 0 -.1" size="4 4 .1"/>
      <geom type="box" pos="2 0 1" size=".1 4 1"/>
    </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    draws = [Part(str(i), (), (.5, .5, .5, 1.), .5, geom=i) for i in range(2)]
    monkeypatch.setattr(ibl, "sky", lambda *args: np.ones((8, 16, 3)))
    monkeypatch.setattr(ibl, "lights", lambda stage: [])
    calls = []
    ray = mj.mj_ray
    monkeypatch.setattr(mj, "mj_ray", lambda *args: (calls.append(1), ray(*args))[1])
    cache = {}
    def probe():
        return ibl.surroundings(model, data, draws, {}, None, [0, 0, 1],
                                size=(8, 16), cache=cache)
    initial = probe()
    count = len(calls)
    assert count > 0
    np.testing.assert_array_equal(probe(), initial)
    assert len(calls) == count
    space = cache['space']
    model.geom_pos[1, 0] = -2
    mj.mj_forward(model, data)
    moved = probe()
    assert len(calls) > count and not np.array_equal(initial, moved)
    assert cache['space'] is space


def test_cached_probe_tracks_lamp_color_and_power(monkeypatch):
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
      <geom type="plane" size="4 4 .1"/>
    </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    draws = [Part('floor', (), (.5, .5, .5, 1.), .5, geom=0)]
    transform = np.eye(4)
    transform[3, 2] = 2.
    lamp = dict(path='/Lamp', type='DiskLight', **{'inputs:intensity': 2.,
                'inputs:color': [1., 1., 1.], 'xformOp:transform': transform.tolist()})
    monkeypatch.setattr(ibl, 'lights', lambda stage: [lamp])
    monkeypatch.setattr(ibl, 'sky', lambda *args: np.zeros((8, 16, 3)))
    cache = {}
    def probe():
        return ibl.surroundings(model, data, draws, {}, None, [0, 0, 1],
                                size=(8, 16), bounces=0, cache=cache)
    initial = probe()
    assert initial.max() > 0
    lamp['inputs:color'] = [.5, 1., .25]
    np.testing.assert_allclose(probe(), initial*[.5, 1., .25])
    lamp['inputs:intensity'] = 0.
    assert not probe().any()
    lamp['inputs:intensity'] = 2.
    np.testing.assert_allclose(probe(), initial*[.5, 1., .25])


def test_probe_sampling_preserves_legacy_quality(monkeypatch):
    model = mj.MjModel.from_xml_string('<mujoco><worldbody/></mujoco>')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    monkeypatch.setattr(ibl, 'lights', lambda stage: [])
    monkeypatch.setattr(ibl, 'sky', lambda *args: np.ones((8, 16, 3)))
    legacy = ibl.surroundings(model, data, [], {}, None, [0, 0, 1], display={})
    live = ibl.surroundings(model, data, [], {}, None, [0, 0, 1], display={'metering': True})
    assert legacy.shape == (64, 128, 3)
    assert live.shape == (16, 32, 3)
    assert np.all(legacy == 1.) and np.all(live == 1.)

