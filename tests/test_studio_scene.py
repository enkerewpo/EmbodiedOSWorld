"""Renderer-only geometry, material and opacity invariants."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering.contact import Contacts
from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.rendering.studio import PARK, detail, parts
from embodiedosworld.simulation import Simulation


@pytest.fixture
def kitchen():
    if not (root()/"lightwheel").exists():
        pytest.skip("Requires the real kitchen")
    with Simulation("tiago", kitchen="real") as sim:
        yield sim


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
        assert settings.color_grading.tone_mapper == rf.ToneMapper.TONE_MAPPER_FILMIC
        assert settings.color_grading.output_color_space == rf.ColorSpace.COLORSPACE_SRGB
        assert settings.color_grading.exposure == pytest.approx(0.)
        assert (settings.shadow.type == rf.ShadowType.SHADOW_TYPE_SOFT) == (not fast)
        assert not settings.ambient_occlusion.ssct_enable
        rf.model_render_opts(settings, _options(fast, exposure=-1.))
        assert settings.color_grading.exposure == pytest.approx(-1.)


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
