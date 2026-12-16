"""Filament's shared display transform and local environment lighting."""
from pxr import Usd

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering import ibl
from embodiedosworld.rendering.display import display_rgb, filmic_rgb, to_agx
from embodiedosworld.rendering.filament import _options
from embodiedosworld.rendering.studio import Part, _cut


@pytest.mark.parametrize("fast", [False, True])
def test_render_options_disable_headlight(fast):
    model = _options(fast, exposure=1.65)
    assert model.numeric("filament.fallback.head_light_intensity").data[0] == 0
    assert model.numeric("filament.cg.exposure").data[0] == pytest.approx(1.65)


@pytest.mark.parametrize("look", ["AgX - Medium High Contrast", "AgX - High Contrast"])
def test_filmic_round_trip_matches_agx(look):
    rng = np.random.default_rng(17)
    # Neutral and moderately saturated surfaces across shadows and highlights.
    linear = np.geomspace(.001, 12., 256)[None, :, None]*rng.uniform(.5, 1., (8, 256, 3))
    actual = to_agx(filmic_rgb(linear), look)
    expected = display_rgb(linear, look=look)
    assert np.abs(actual.astype(float)-expected).mean() <= 1.


def test_surroundings_sees_sky_and_ceiling(monkeypatch):
    outside = np.full((8, 16, 3), [2., 3., 4.], dtype=np.float32)
    monkeypatch.setattr(ibl, "sky", lambda rig, display: outside)
    rig = Usd.Stage.CreateInMemory()
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
      <geom name="ceiling" type="box" pos="0 0 2" size="4 4 .1"/>
    </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    ceiling = Part("ceiling", (), (.2, .2, .2, 1.), .5, geom=0)
    opened = ibl.surroundings(model, data, [], {}, rig, [0, 0, 0], size=(8, 16), paths=2)
    np.testing.assert_allclose(opened, outside)
    covered = ibl.surroundings(model, data, [ceiling], {}, rig, [0, 0, 0], size=(8, 16), paths=2)
    # The top row looks almost straight up; the lower hemisphere remains sky.
    assert np.all(covered[0] < opened[0])
    np.testing.assert_allclose(covered[-1], opened[-1])


def test_cut_discards_only_clear_triangles():
    vertices = np.arange(18, dtype=float).reshape(6, 3)
    normals = np.tile([0., 0., 1.], (6, 1))
    uv = np.array([[.2, .2]]*3+[[.8, .2]]*3)
    faces = np.array([[0, 1, 2], [3, 4, 5]])
    mesh = vertices, normals, uv, faces
    texture = np.full((2, 2, 4), 255, np.uint8)
    texture[:, 0, 3] = 0
    result = _cut(mesh, texture)
    assert all(actual is original for actual, original in zip(result[:3], mesh[:3]))
    np.testing.assert_array_equal(result[3], faces[1:])
    assert _cut(mesh, texture[..., :3]) is mesh


def test_ies_intensity_reads_authored_asset(tmp_path):
    from embodiedosworld.rendering.lighting import IES
    path = tmp_path / "custom.ies"
    path.write_text(IES.replace("445 432", "890 432"))
    source = {"inputs:intensity": 2., "inputs:exposure": -1.,
              "inputs:shaping:ies:file": str(path)}
    assert ibl.intensity(source, 1.) == pytest.approx(890.)


def test_shaping_cone_limits_analytic_irradiance():
    source = {"inputs:intensity": 2., "inputs:shaping:cone:angle": 30.,
              "inputs:shaping:cone:softness": .5}
    assert ibl.intensity(source, 1.) == pytest.approx(2.)
    assert ibl.intensity(source, np.cos(np.deg2rad(45.))) == 0.
    assert ibl.intensity(source, np.cos(np.deg2rad(22.5))) == pytest.approx(np.cos(np.deg2rad(22.5)))
