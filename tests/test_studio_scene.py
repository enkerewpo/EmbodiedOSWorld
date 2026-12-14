"""Renderer-only geometry, material, bake and opacity invariants."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering.contact import Contacts
from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.rendering.lightmap import SIZE, cache_path, receivers
from embodiedosworld.rendering.studio import PARK, detail, parts
from embodiedosworld.simulation import Simulation


@pytest.fixture
def kitchen():
    if not (root()/"lightwheel").exists():
        pytest.skip("Requires the real kitchen")
    with Simulation("tiago", kitchen="real") as sim:
        yield sim


def test_stationary_atlas(kitchen):
    m, d = kitchen.model, kitchen.data
    draws, pixels = parts(m)
    original = cache_path(draws, pixels, d)
    occupied = np.zeros((SIZE, SIZE), bool)
    for i, face, (x, y, w, h) in receivers(draws):
        assert draws[i].static and 0 <= face < 6
        assert x+w <= SIZE and y+h <= SIZE
        assert not occupied[y:y+h, x:x+w].any()
        occupied[y:y+h, x:x+w] = True
    assert occupied.any()
    kitchen.step(10)
    assert original == cache_path(draws, pixels, d)
    for part in draws:
        if part.static and part.maps:
            key = part.maps["color"]
            pixels[key] = pixels[key].copy()
            pixels[key][0, 0, 0] ^= 1
            break
    assert original != cache_path(draws, pixels, d)


def test_finishes(kitchen):
    draws, images = parts(kitchen.model)
    detail(draws, images, kitchen.model)
    table = next(p for p in draws if p.name == "world/table")
    assert set(table.maps) == {"normal", "roughness", "color"}
    assert any("orm" in p.maps and "head_2" in p.name for p in draws)
    assert any("normal" in p.maps and "fridge" in p.name for p in draws)
    for part in draws:
        p, n, uv, faces = part.mesh
        assert uv.shape == (len(p), 2) and n.shape == p.shape
        assert 0 <= faces.min() <= faces.max() < len(p)
        assert 0 <= part.rough <= 1 and 0 <= part.metal <= 1
        assert all(images[key].size for key in part.maps.values())


def test_grasp_removes_contact(kitchen):
    m, d = kitchen.model, kitchen.data
    contact = Contacts(m)
    at_rest = contact.mask(d)
    assert contact.mask(d) is None
    joint = m.body("cup").jntadr[0]
    d.qpos[m.jnt_qposadr[joint]+2] += .18
    mj.mj_forward(m, d)
    lifted = contact.mask(d)
    assert lifted.sum() < at_rest.sum()
    assert np.all(lifted <= at_rest)


def test_studio_options():
    from embodiedosworld.rendering.filament import _options, rf

    for fast in (False, True):
        settings = rf.RenderOpts()
        rf.model_render_opts(settings, _options(fast))
        assert settings.color_grading.tone_mapper == rf.ToneMapper.TONE_MAPPER_ACES
        assert settings.color_grading.output_color_space == rf.ColorSpace.COLORSPACE_SRGB
        assert settings.color_grading.exposure == pytest.approx(.82)
        assert (settings.shadow.type == rf.ShadowType.SHADOW_TYPE_SOFT) == (not fast)
        assert settings.ambient_occlusion.ssct_enable == (not fast)
        rf.model_render_opts(settings, _options(fast, room=False))
        assert settings.color_grading.exposure == pytest.approx(-1.)


def test_indirect_is_additive_and_linear(tmp_path):
    from embodiedosworld.rendering.lightmap import apply
    from embodiedosworld.rendering.studio import Part
    from embodiedosworld.rendering.export import _box

    p, f, n, uv = _box(np.array([.5, .5, .02]), [1., 1.])
    original = np.full((8, 8, 3), 128, np.uint8)
    for indirect in (0., .5):
        part = Part("wood", (p, n, uv, f), (1., .5, 1., 1.), .4, maps={"color": "oak"})
        draws, images = [part], {"oak": original.copy()}
        np.savez(tmp_path/"light.npz", indirect=np.full((64, 64, 3), indirect),
                 ao=np.ones((64, 64)))
        apply(draws, images, tmp_path)
        face = draws[-1]
        assert face.glow > 0
        assert len(face.mesh[3]) + len(part.mesh[3]) == len(f)
        assert np.all(images[face.maps["color"]] == 128)
        assert np.all(images[face.maps["occlusion"]] == 255)
        # 128 sRGB decodes to 0.216. Half irradiance gives 28 in linear RGB8.
        expected = [28, 14, 28] if indirect else [0, 0, 0]
        assert np.all(images[face.maps["emissive"]] == expected)


def test_unbaked_daylight_keeps_source_texture(kitchen):
    from embodiedosworld.rendering.lightmap import apply

    draws, images = parts(kitchen.model)
    floor = next(p for p in draws if p.name == "world/planks")
    source = images[floor.maps["color"]].copy()
    apply(draws, images, None)
    np.testing.assert_array_equal(images[floor.maps["color"]], source)
    fill = images[floor.maps["emissive"]]
    assert fill.shape == source.shape and fill.dtype == np.uint8
    assert 0 < fill.max() < 255


def test_appliance_maps(kitchen):
    if not all((PARK.parent/f"Metal{k}_1K-JPG.zip").is_file() for k in ("009", "027")):
        pytest.skip("Requires python -m embodiedosworld.downloads.fetch_render")
    draws, images = parts(kitchen.model)
    detail(draws, images, kitchen.model)
    panels = [part for part in draws if part.name.endswith(" panel")]
    assert len(panels) == 2
    rough = images[panels[0].maps["orm"]][..., 1].astype(float)
    # The brushed scan varies faster across the grain than along it.
    assert np.abs(np.diff(rough, axis=0)).mean() > 2*np.abs(np.diff(rough, axis=1)).mean()
    oven = next(part for part in draws if "stove_door_Clear" in part.name)
    assert oven.metal == 0 and 0 < oven.color[3] < 1
    assert images[oven.maps["roughness"]].std() > 0
    assert np.ptp(oven.mesh[2], axis=0).min() > .9
    for part in draws:
        if "drawer0" in part.name or "Disc001" in part.name:
            assert part.metal == 0 and "orm" not in part.maps
