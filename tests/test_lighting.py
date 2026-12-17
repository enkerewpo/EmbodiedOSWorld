"""Physical lighting shared by the ray tracers and Filament."""
import math
from pathlib import Path

import mujoco as mj
import pytest

def _model_for(kind):
    asset = '<asset><material name="planks"/></asset>' if kind in ('room', 'apartment', 'connected', 'patio') else ''
    marker = '<geom name="fixture:wall" type="box" size=".1 .1 .1"/>' if kind == 'kitchen' else ''
    sites = f'<site name="scene:{kind}"/>' if kind in ('apartment', 'connected', 'patio') else ''
    if kind == 'connected':
        sites += ('<site name="skylight" pos="2.8 .4 2.2" euler="20 30 40"/>'
                  '<site name="lamp:custom" pos="1.2 2.3 2.4"/>')
    model = mj.MjModel.from_xml_string(
        f'<mujoco>{asset}<worldbody><geom name="floor" type="plane" size="5 5 .1" '
        f'pos="0 0 -.72"/>{marker}{sites}</worldbody></mujoco>')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


@pytest.mark.parametrize("name,alpha,casts", [
    ("world/fixture:lime:1", 1., True),
    ("world/fixture:horizon:1", 1., False),
    ("world/fixture:pane:1", 1., False),
    ("glass/cup", .14, False),
    ("world/table", .5, True),
])
def test_shared_shadow_visibility_retains_geometry(name, alpha, casts):
    from embodiedosworld.rendering.studio import Part

    mesh = (object(), object(), object(), object())
    part = Part(name, mesh, (1., 1., 1., alpha), .5)
    assert part.cast_shadow == casts
    assert part.mesh is mesh and part.color[3] == alpha




@pytest.mark.parametrize("kind", ["open", "room"])
def test_missing_daylight_asset_uses_bundled_environment(kind, tmp_path, monkeypatch, caplog):
    from embodiedosworld.blocks import store
    from embodiedosworld.rendering import lighting, studio

    monkeypatch.setattr(studio, "PARK", tmp_path/"missing.hdr")
    def unavailable(*args):
        raise ValueError("offline test")
    monkeypatch.setattr(store, "fetch", unavailable)
    model, data = _model_for(kind)
    rig = lighting.build_lighting(model, data)
    assert next(x for x in lighting.lights(rig) if x["type"] == "DomeLight")["inputs:texture:file"] .endswith("brown_photostudio_02_1k.hdr")
    assert "offline test" in caplog.text


@pytest.mark.parametrize("kind,expected", [("open", -1.), ("room", 0.), ("kitchen", .05), ("apartment", 1.65), ("connected", 1.65), ("patio", 0.)])
def test_display_settings_preserve_accepted_exposures(kind, expected):
    from embodiedosworld.rendering.lighting import build_display_settings
    model, _ = _model_for(kind)
    settings = build_display_settings(model)
    assert settings['exposure'] == expected
    assert settings['transform'] == 'AgX' and settings['environment_clamp'] == 12.


def test_workbench_uses_patio_usdlux_without_lamps():
    from embodiedosworld.rendering.lighting import build_lighting, lights
    a, da = _model_for('open')
    b, db = _model_for('patio')
    open_lights = lights(build_lighting(a, da, environment_image='park.hdr'))
    patio_lights = lights(build_lighting(b, db, environment_image='park.hdr'))
    assert open_lights == patio_lights
    assert [source['type'] for source in open_lights] == ['DistantLight', 'DomeLight']
    assert open_lights[0]['inputs:intensity'] * math.pi == pytest.approx(4.)
    assert math.radians(open_lights[0]['inputs:angle']) == pytest.approx(.012)


@pytest.mark.parametrize('power,strength', [(11., .32), (22., .16), (0., .32)])
def test_ies_standard_exposure_preserves_cycles_d65(power, strength):
    from embodiedosworld.rendering.ibl import intensity
    from embodiedosworld.rendering import lighting
    source = {'inputs:intensity': power / 177.83, 'inputs:exposure': math.log2(strength),
              'inputs:shaping:ies:file': str(Path(lighting.__file__).with_name('opal.ies'))}
    assert intensity(source, 1.) == pytest.approx(power * strength * 445 / 177.83)
