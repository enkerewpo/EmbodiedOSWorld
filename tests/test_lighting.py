"""Physical lighting shared by the ray tracers and Filament."""
import math

from types import SimpleNamespace

import mujoco as mj
import pytest

from embodiedosworld.rendering import filament


def test_ies_uses_cycles_d65_units_without_replacing_lamp_power():
    from embodiedosworld.rendering.lighting import Light
    # A 100-candela isotropic profile: E(1m) = power * node strength * cd / efficacy.
    for power, strength in ((11., .32), (22., .16), (0., .32)):
        light = Light("point", power, (1., 1., 1.), ies=True, ies_strength=strength)
        irradiance = power * light.ies_scale * 100 / (4 * math.pi)
        assert irradiance == pytest.approx(power * strength * 100 / 177.83)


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


def _capture(kind, fast):
    from embodiedosworld.rendering.lighting import build_lighting
    model, data = _model_for(kind)
    result = []

    class Light:
        def __init__(self, params):
            self.record = dict(params)
            result.append(self.record)

        def set_active(self, active):
            self.record['active'] = active

        def set_pose(self, position, direction):
            self.record.update(position=list(position), direction=list(direction))

    old = filament.rf
    filament.rf = SimpleNamespace(
        LightParams=lambda **kw: kw,
        LightType=SimpleNamespace(LIGHT_SPOT='spot', LIGHT_DIRECTIONAL='directional', LIGHT_IMAGE='image'))
    renderer = SimpleNamespace(context=SimpleNamespace(create_light=Light),
                               scene=lambda name: SimpleNamespace(add_light=lambda light: None))
    rig = build_lighting(model, data, environment_image='park.hdr')
    owner = SimpleNamespace(renderer=renderer, fast=fast, rig=rig, textures={'ibl': 'image-texture'})
    try:
        filament.Filament._light(owner)
    finally:
        filament.rf = old
    return rig, result


@pytest.mark.parametrize("kind", ["open", "room", "kitchen", "apartment", "connected", "patio"])
@pytest.mark.parametrize("fast", [False, True])
def test_filament_uses_every_physical_rig_light(kind, fast):
    rig, lights = _capture(kind, fast)
    assert len(lights) == len(rig.lights)+1
    for source, actual in zip(rig.lights, lights):
        if source.kind == "sun":
            power = source.power
            assert actual["type"] == "directional"
        else:
            # Axial watts/steradian: cosine area emitter, or the authored IES candela.
            power = source.power/math.pi
            if source.ies:
                power = source.power*source.ies_strength*445/177.83
            assert actual["type"] == "spot"
        assert actual["intensity"] == pytest.approx(filament.WATT*power)
        assert actual["color"] == list(source.color)
        assert actual["position"] == list(source.position)
        assert actual["direction"] == list(source.direction)
        assert actual["active"]
    assert lights[-1] == dict(type="image", intensity=filament.WATT, color=[1.]*3,
                             texture="image-texture", image_diffuse_scale=1., active=True,
                             position=[0.]*3, direction=[0., 0., -1.])


@pytest.mark.parametrize("kind,expected", [("open", -1.), ("room", 0.), ("kitchen", .05), ("apartment", 1.65), ("connected", 1.65), ("patio", 0.)])
def test_physical_exposures_are_owned_by_cycles(kind, expected):
    from embodiedosworld.rendering.lighting import build_lighting
    model,data=_model_for(kind)
    rig=build_lighting(model,data,environment_image="park.hdr")
    assert rig.exposure == expected
    assert rig.transform == "AgX" and rig.environment_clamp == 12


def test_workbench_uses_patio_sun_and_sky_without_lamps():
    from embodiedosworld.rendering.lighting import build_lighting
    a,da=_model_for("open");b,db=_model_for("patio")
    open_rig=build_lighting(a,da,environment_image="park.hdr")
    patio=build_lighting(b,db,environment_image="park.hdr")
    assert len(open_rig.lights)==1
    assert open_rig.lights==patio.lights
    assert open_rig.environment_strength==patio.environment_strength==.85
    assert open_rig.lights[0].power==4 and open_rig.lights[0].angle==.012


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
    assert rig.environment_image == str(studio.STUDIO)
    assert "offline test" in caplog.text
