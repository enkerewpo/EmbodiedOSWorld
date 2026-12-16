"""Published anchors, coordinate invariants and the actual HDR interchange."""
import math
from pathlib import Path

import numpy as np
import pytest

from embodiedosworld.rendering.daylight import (
    cie_luminance, environment, horizontal_illuminance, sky_radiance,
    solar_position, validate_light,
)


def test_iala_published_civil_twilight():
    # IALA G1038 ed.3 (2016), Table 3: elevation -6 degrees, 3.4 lux.
    assert horizontal_illuminance(-6) == pytest.approx(3.4)


def test_iala_published_noon_illuminance():
    # Same table: elevation 90 degrees, 12.4e4 lux.
    assert horizontal_illuminance(90) == pytest.approx(124000)


def test_cie_overcast_published_coefficients():
    # CIE S 011/E:2003 type 1: a=4,b=-0.7,c=e=0; zenith-normalized.
    assert cie_luminance(0,1,1,"overcast") == pytest.approx(1)
    assert cie_luminance(math.pi/2,1,1,"overcast") == pytest.approx(1/(1+4*math.exp(-.7)))


def test_solar_noon_solstice_and_north():
    noon=solar_position(12,"2026-06-21",40)
    # Earth's summer-solstice declination ~23.44 degrees (NOAA approximation).
    assert math.degrees(math.asin(noon[2])) == pytest.approx(73.44,abs=.1)
    assert noon[0] == pytest.approx(0,abs=1e-12)
    assert noon[1] < 0
    morning=solar_position(9,"2026-06-21",40)
    rotated=solar_position(9,"2026-06-21",40,90)
    np.testing.assert_allclose(rotated,[-morning[1],morning[0],morning[2]],atol=1e-12)
    assert morning[0] > 0
    assert solar_position(15,"2026-06-21",40)[0] < 0


@pytest.mark.parametrize("value",[
    {"time":True},{"time":24},{"time":-1},{"time":float("nan")},
    {"time":"25:00"},{"time":"12:60"},{"date":"2025-02-29"},
    {"date":"20260621"},{"sky":[]},{"sky":"rain"},{"lamps":1},
    {"exposure":float("inf")},{"exposure":False},{"exposur":1},
])
def test_validation(value):
    with pytest.raises(ValueError):
        validate_light(value)


def test_canonical_time_and_no_mutation():
    source={"time":"09:30","date":"2024-02-29"}
    assert validate_light(source)["time"] == 9.5
    assert source["time"] == "09:30"


@pytest.mark.parametrize("sky",["clear","cloudy","overcast"])
def test_sky_energy_and_night(sky):
    day,direct=sky_radiance(solar_position(12),sky)
    night,night_direct=sky_radiance(solar_position(0),sky)
    assert np.isfinite(day).all() and np.isfinite(night).all()
    assert day.min() >= 0 and night.min() >= 0
    assert day.max() > night.max()*10000
    assert night_direct == 0
    if sky != "clear":
        assert direct == 0
    np.testing.assert_allclose(day[64:], .18*horizontal_illuminance(
        math.degrees(math.asin(solar_position(12)[2])))/(math.pi*10000), rtol=1e-6)


def test_environment_hdr_roundtrip(tmp_path,monkeypatch):
    from embodiedosworld.rendering.ibl import _radiance
    monkeypatch.chdir(tmp_path)
    # A unique north angle avoids prior cached files from other integration tests.
    result=environment({"time":12},{"latitude":40,"north":13.1234})
    assert Path(result["sky_file"]).is_file()
    actual=_radiance(Path(result["sky_file"]))
    expected,_=sky_radiance(-np.array(result["sun"]))
    np.testing.assert_allclose(actual,expected,atol=float(expected.max())/128)
    assert result["lamps"] is False
    assert environment({"time":0})["lamps"] is True
    assert environment({"time":0,"lamps":False})["lamps"] is False


@pytest.mark.parametrize("day,elevation,azimuth",[
    ("2003-10-17",39.872046,194.340241),
    ("2003-10-18",39.505196,194.311132),
])
def test_published_spa_positions(day,elevation,azimuth):
    # NREL SPA Appendix A.5 Golden, Colorado worked case and next-day fixture:
    # https://docs.nlr.gov/docs/fy08osti/34302.pdf
    # https://github.com/pvlib/pvlib-python/blob/main/tests/test_solarposition.py
    # expected_solpos_multi publishes GEOMETRIC elevation and north azimuth.
    # Convert published 12:30:30 MST to solar time with NOAA EOT equation.
    from datetime import date
    n=date.fromisoformat(day).timetuple().tm_yday
    civil=12+30/60+30/3600
    g=2*math.pi/365*(n-1+(civil-12)/24)
    eot=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)
               -.014615*math.cos(2*g)-.040849*math.sin(2*g))
    solar=civil+(eot+4*(-105.1786)-60*(-7))/60
    actual=solar_position(solar,day,39.742476)
    altitude=math.degrees(math.asin(actual[2]))
    bearing=math.degrees(math.atan2(actual[0],actual[1]))%360
    # NOAA's low-order declination/EOT is not the high-precision NREL SPA.
    assert altitude == pytest.approx(elevation,abs=.5)
    assert bearing == pytest.approx(azimuth,abs=.5)


def test_sunlight_reddens_at_low_elevation():
    from embodiedosworld.rendering.daylight import sunlight_color
    high=np.array(sunlight_color(80))
    low=np.array(sunlight_color(5))
    assert low[0]/low[2] > high[0]/high[2]
    assert low @ [.2126,.7152,.0722] == pytest.approx(1)


def test_sky_cache_does_not_write_to_current_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    environment({"time": 11.123})
    assert not (tmp_path/"out").exists()
