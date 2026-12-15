"""Physical lighting and the unchanged, independent Filament parameter stream."""
import hashlib
import json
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


def _capture(kind, fast, realistic, baked):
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
    owner = SimpleNamespace(renderer=renderer, fast=fast, realistic=realistic, room=kind != 'open',
                            space=kind if kind in ('apartment', 'connected', 'patio') else None,
                            kitchen=kind == 'kitchen', baked=baked, textures={'ibl': 'image-texture'})
    try:
        filament.Filament._light(owner, model, data)
    finally:
        filament.rf = old
    return result


def test_filament_parameter_stream_unchanged():
    # Small readable contract for the realistic open rig. Tolerances allow
    # platform libm differences in normalized directions and daylight color.
    sun, sky = _capture("open", False, True, False)
    assert sun.keys() == {"type", "intensity", "color", "cast_shadow", "bulb_radius",
                          "shadow_map_size", "active", "position", "direction"}
    assert sun["type"] == "directional" and sun["intensity"] == 88000
    assert sun["cast_shadow"] and sun["active"] and sun["shadow_map_size"] == 2048
    assert sun["color"] == pytest.approx([1., .9751009568, .9595560098], abs=1e-9)
    assert sun["direction"] == pytest.approx([-.6552966843, .4417844824, -.6127093329], abs=1e-9)
    assert sun["position"] == [3., -1., 1.2]
    assert sun["bulb_radius"] == pytest.approx(.2322731679, abs=1e-9)
    assert sky == dict(type="image", intensity=17800, color=[1., 1., 1.],
                       texture="image-texture", image_diffuse_scale=.4, active=True,
                       position=[0., 0., 0.], direction=[0., 0., -1.])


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


def test_ray_tracing_does_not_consume_raster_bakes(monkeypatch):
    from embodiedosworld.rendering import lighting, lightmap
    monkeypatch.setattr(lightmap,"cache_path",lambda *a:pytest.fail("Raster bake lookup"))
    model,data=_model_for("apartment")
    rig=lighting.build_lighting(model,data,environment_image="park.hdr")
    assert rig.environment_image=="park.hdr"
    assert len(rig.lights)==7
    assert all(l.kind in ("sun","disk") for l in rig.lights)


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


@pytest.mark.parametrize("bounce,expected", [
    (False, "f3ac0ecf494c5b66489517649e08adce796edf408405e89155e288a68f739d5c"),
    (True, "c7deee9ea73384a91b543f0977f83b566103c190decb6326464d4e3055deb9f7"),
])
def test_environment_extraction_preserves_filament_ktx(bounce, expected):
    from embodiedosworld.rendering.ibl import cubemap
    from embodiedosworld.rendering.studio import STUDIO

    # Captured before extracting the lobe processing. This covers both the
    # original glossy texels and the packed diffuse spherical harmonics.
    assert hashlib.sha256(cubemap(STUDIO, size=8, bounce=bounce)).hexdigest() == expected


@pytest.mark.parametrize("baked,expected", [
    (False, "af4b9b112768485c9de59a3b0e5638f0019473dbfe8b3d667c18c403faa2acc5"),
    (True, "cb98e97db7624716e3b1c024fdc551ef787fd6227b507e710c78b13f5f13e73e"),
])
def test_material_color_extraction_preserves_filament_finishes(baked, expected):
    import numpy as np
    from embodiedosworld.rendering.studio import PANEL, TRIM, Part
    from embodiedosworld.rendering.lightmap import _daylight_materials

    draws = [Part(name, (), color, .5, maps={"color": "wood"}) for name, color in
             (("east wall", PANEL), ("world/planks", (1., .4, .2, 1.)), ("panel", PANEL),
              ("trim", TRIM), ("world/planks", PANEL), ("other", (1., 1., 1., 1.)))]
    images = {"wood": np.arange(3*16, dtype=np.uint8).reshape(4, 4, 3)*5}
    _daylight_materials(draws, images, baked)
    record = [(part.name, part.color, part.glow, part.maps) for part in draws]
    encoded = json.dumps(record, sort_keys=True).encode()+b"".join(images[k].tobytes() for k in sorted(images))
    # Captured before extracting shared colors: includes raster-only emissive
    # fill, its exact image bytes, and the original branch precedence.
    assert hashlib.sha256(encoded).hexdigest() == expected
