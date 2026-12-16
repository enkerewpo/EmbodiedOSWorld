"""Camera metering and RGB8 range recovery, without a GPU."""
import numpy as np
import pytest

from embodiedosworld.rendering.display import (
    MAX_GAIN, METER_GRAY, NITS, display_rgb, filmic_rgb, filmic_linear, merge_brackets, meter,
)

RIG = dict(metering=True, exposure=0., look="AgX - Medium High Contrast")


def test_bright_window_room_lit_room_and_dark_room():
    room = np.full((80, 100, 3), .002)
    room[:25, 70:] = 8.
    lit = np.full_like(room, .01)
    lit[:3, 48:52] = 4.
    dark = np.full_like(room, 1e-8)
    dark[:25, 70:] = 2e-7
    room_ev, _ = meter(room, RIG)
    lit_ev, _ = meter(lit, RIG)
    dark_ev, _ = meter(dark, RIG)
    assert room_ev > lit_ev
    assert dark_ev < MAX_GAIN
    assert .03 < room[40, 50, 0]*2**room_ev < .2
    assert .03 < lit[40, 50, 0]*2**lit_ev < .2
    assert display_rgb(dark, RIG).max() < 10
    assert 50 < display_rgb(room, RIG)[40, 50].mean() < 180
    assert np.array_equal(display_rgb(room, RIG), display_rgb(room.copy(), RIG))


def test_calibration_offset_and_camera_dependence():
    gray = np.full((40, 40, 3), .02)
    ev, _ = meter(gray, RIG)
    assert .02*2**ev == pytest.approx(METER_GRAY)
    assert meter(gray, RIG | {"exposure": 2})[0] == pytest.approx(ev+2)
    assert meter(gray*2, RIG)[0] == pytest.approx(ev-1)
    street = gray/(NITS*.02)  # 1 cd/m2, a lit street at night
    assert 1/NITS*2**meter(street, RIG)[0] == pytest.approx(METER_GRAY*.31, rel=.05)


def test_brackets_preserve_window_and_night_shapes_without_gray_pedestal():
    picture = np.repeat(np.geomspace(1e-8, 8, 100)[:, None, None], 3, axis=2)
    picture = np.repeat(picture, 8, axis=1)
    recovered = merge_brackets(filmic_rgb(picture), filmic_rgb(picture*256))
    assert np.all(np.isfinite(recovered))
    np.testing.assert_allclose(recovered[50:], picture[50:], rtol=.08, atol=1e-6)
    assert filmic_linear(filmic_rgb(np.zeros((2, 2, 3)))).max() == 0
    assert recovered[-1].mean() > recovered[70].mean()*100


@pytest.mark.parametrize("temperature, xy", [(3000, [.4368, .4041]), (4000, [.3804, .3767])])
def test_usd_kelvin_matches_published_planckian_chromaticity(temperature, xy):
    # Colorimetry, chapter 5, table 12: en.wikisource.org/wiki/Colorimetry/Chapter_5
    from pxr import UsdLux
    rgb = np.asarray(UsdLux.BlackbodyTemperatureAsRgb(temperature))
    xyz = np.array([[.412456, .357576, .180438], [.212673, .715152, .072175],
                    [.019334, .119192, .950304]]) @ rgb
    np.testing.assert_allclose(xyz[:2]/xyz.sum(), xy, atol=.0003)


def test_reduced_probe_has_native_optics_dimensions():
    from embodiedosworld.rendering.optics import _probe
    probe = _probe(np.zeros((16, 32, 3), np.float32), 0.)
    assert probe.shape == (2, 128, 256, 3)


def test_white_balance_keeps_lamps_warm_and_legacy_fixed():
    from pxr import UsdLux
    rgb = np.asarray(UsdLux.BlackbodyTemperatureAsRgb(3000))
    picture = np.ones((20, 20, 3))*.01*rgb
    white = rgb**-.75
    _, applied = meter(picture, RIG | {"white_balance": white})
    balanced = rgb*applied
    assert 1 < balanced[0]/balanced[2] < 1.7
    legacy = RIG | {"metering": False}
    np.testing.assert_array_equal(display_rgb(picture, legacy), display_rgb(picture))


def test_unlit_night_recovers_sky_detail_without_lifting_display_gain():
    from embodiedosworld.rendering.daylight import sky_radiance, solar_position
    sky, _ = sky_radiance(solar_position(21.5))
    recovered = merge_brackets(filmic_rgb(sky), filmic_rgb(sky*65536), 16.)
    picture = display_rgb(recovered, RIG)
    assert picture.max() < 10
    assert recovered.max() > recovered.min()
    assert meter(recovered, RIG)[0] < MAX_GAIN
