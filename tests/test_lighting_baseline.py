"""Frozen pre-UsdLux adapter values, captured without initializing a renderer.

USD stores colors/intensities as float32. Comparisons preserve raw pose vectors
and all adapter parameters, allowing only float32 attribute rounding.
"""
import json
from pathlib import Path
import numpy as np
import pytest
from embodiedosworld.rendering import filament, ibl, lighting
from lighting_capture import filament_records, cycles_records

BASELINE = json.loads(Path(__file__).with_name('fixtures').joinpath('lighting_legacy.json').read_text())


def compare(actual, expected):
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            compare(actual[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert len(actual) == len(expected)
        for a, b in zip(actual, expected): compare(a, b)
    elif isinstance(expected, (float, int)) and not isinstance(expected, bool):
        assert actual == pytest.approx(expected, rel=2e-7, abs=1e-8)
    else:
        assert actual == expected


@pytest.mark.parametrize('name', BASELINE)
@pytest.mark.parametrize('fast', [False, True])
def test_filament_all_constructor_values_match_frozen_legacy(name, fast):
    case = BASELINE[name]
    actual = filament_records(filament, lighting.description(case['config']), fast,
                              lighting.display_settings(case['config']))
    expected = json.loads(json.dumps(case['filament'][str(fast)]))
    compare(actual, expected)


@pytest.mark.parametrize('name', BASELINE)
def test_cycles_assignments_match_frozen_legacy(name):
    case = BASELINE[name]
    actual = cycles_records(lighting.apply_cycles, lighting.lights(lighting.description(case['config'])),
                            lighting.display_settings(case['config']))
    expected = json.loads(json.dumps(case['cycles']))
    compare(actual, expected)


@pytest.mark.parametrize('name', BASELINE)
def test_sky_values_match_frozen_legacy(name, monkeypatch):
    case = BASELINE[name]
    monkeypatch.setattr(ibl, '_radiance', lambda path: np.array([[[0.,1.,24.],[3.,6.,12.]]], dtype=np.float32))
    actual = ibl.sky(lighting.description(case['config']), lighting.display_settings(case['config']))
    np.testing.assert_allclose(actual, case['sky'], rtol=2e-7)


@pytest.mark.parametrize('name', BASELINE)
def test_ovrtx_standard_fields_match_frozen_legacy(name, tmp_path, monkeypatch):
    from pxr import Sdf, Usd
    case = BASELINE[name]
    layer = Sdf.Layer.CreateAnonymous('.usda')
    layer.ImportFromString('#usda 1.0\ndef Xform "World" {\n'+case['ovrtx']+'\n}')
    legacy = lighting.lights(Usd.Stage.Open(layer))
    import mujoco as mj
    from embodiedosworld.rendering import ovrtx_scene
    model = mj.MjModel.from_xml_string('<mujoco><worldbody><geom type="box" size=".1 .1 .1"/><camera name="external" pos="0 0 1"/></worldbody></mujoco>')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    monkeypatch.setattr(lighting, 'build_lighting', lambda *args, **kw: lighting.description(case['config']))
    monkeypatch.setattr(lighting, 'build_display_settings', lambda *args: lighting.display_settings(case['config']))
    monkeypatch.setattr(ibl, '_radiance', lambda path: np.zeros((2, 8, 3), dtype=np.float32))
    output = tmp_path/'scene.usda'
    ovrtx_scene.write_scene(output, model, data, 16, 16)
    current = lighting.lights(Usd.Stage.Open(str(output)))
    assert len(current) == len(legacy)
    for a, b in zip(current, legacy):
        assert a['type'] == b['type'] and a['path'] == b['path']
        compare(a['xformOp:transform'], b['xformOp:transform'])
        old_prim = layer.GetPrimAtPath(b['path'])
        for key, value in b.items():
            if not key.startswith('inputs:') or key not in old_prim.attributes: continue
            if key == 'inputs:intensity':
                compare(a[key]*2**a.get('inputs:exposure', 0.), value)
            elif key == 'inputs:shaping:ies:file':
                assert Path(a[key]).name == Path(value).name
            elif key == 'inputs:texture:file':
                assert Path(a[key]).name == 'Environment.hdr'
            else:
                compare(a[key], value)
