"""CPU checks of the shared stage, including live device changes."""
from types import SimpleNamespace

import mujoco as mj
import numpy as np

from embodiedosworld.rendering.lighting import build_lighting, lights
from embodiedosworld.rendering.usd_scene import Scene
from embodiedosworld.scenes.light import LightState
from test_block_lights import builder


def test_absent_light_preserves_stage_exactly():
    model = mj.MjModel.from_xml_string('<mujoco><worldbody/></mujoco>')
    data = mj.MjData(model)
    original = build_lighting(model, data, environment_image='fixed.hdr')
    before = original.GetRootLayer().ExportToString()
    control = LightState(SimpleNamespace(model=model, data=data))
    assert control.state is None
    updated = build_lighting(model, data, environment_image='fixed.hdr')
    after = updated.GetRootLayer().ExportToString()
    assert before == after


def test_lamp_switch_changes_stage_and_follows_glass():
    a = builder().turned((.3, .4, .5), 90)
    switch = a.light('lamp', (0, 0, 1), (.2, .3), lumens=600, kelvin=3000)
    model = a.spec.compile()
    data = mj.MjData(model)
    switch.bind(model, data)
    mj.mj_forward(model, data)
    LightState(SimpleNamespace(model=model, data=data), {'time': '21:30', 'lamps': False})
    stage = Scene(model, data, environment=False, draws=[], images={})
    for on in (False, True, False):
        switch.on = on
        switch.update()
        mj.mj_forward(model, data)
        stage.update(data)
        lamp = next(x for x in lights(stage.stage) if 'BlockLamp' in x['path'])
        assert (lamp['inputs:intensity'] > 0) is on
        np.testing.assert_allclose(-np.array(lamp['xformOp:transform'])[2,:3], [1,0,0], atol=1e-12)
    assert model.nlight == 0


def test_noon_night_update_retains_geometry_and_physics():
    model = mj.MjModel.from_xml_string('<mujoco><worldbody><geom type="box" size=".1 .1 .1"/></worldbody></mujoco>')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    control = LightState(SimpleNamespace(model=model, data=data), {'time': '12:00'})
    stage = Scene(model, data, environment=False, draws=[], images={})
    noon = lights(stage.stage)
    pose, geom = data.qpos.copy(), model.geom_rgba.copy()
    control.set(time='00:00')
    stage.update(data)
    night = lights(stage.stage)
    assert noon[0]['inputs:intensity'] > night[0]['inputs:intensity'] == 0
    assert noon[-1]['inputs:texture:file'] != night[-1]['inputs:texture:file']
    np.testing.assert_array_equal(data.qpos, pose)
    np.testing.assert_array_equal(model.geom_rgba, geom)


def test_room_site_uses_same_lamp_path_after_live_opt_in():
    from test_lighting import _model_for
    model, data = _model_for('connected')
    control = LightState(SimpleNamespace(model=model, data=data))
    retained = Scene(model, data, environment=False, draws=[], images={})
    control.set(time='21:30', lamps=True)
    retained.update(data)
    sources = lights(retained.stage)
    finite = [s for s in sources if s['type'] not in ('DistantLight', 'DomeLight')]
    assert len(finite) == 1 and finite[0]['path'] == '/World/BlockLamp_0'
    np.testing.assert_allclose(np.asarray(finite[0]['xformOp:transform'])[3,:3], [1.2,2.3,2.4])
    control.set(lamps=False)
    retained.update(data)
    assert next(s for s in lights(retained.stage) if 'BlockLamp' in s['path'])['inputs:intensity'] == 0
