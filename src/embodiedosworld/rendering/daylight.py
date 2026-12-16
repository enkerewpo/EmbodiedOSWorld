"""Deterministic solar-time lighting in units of 10000 lux or cd/m².

Sources: gml.noaa.gov/grad/solcalc/solareqns.PDF; CIE S 011/E:2003 equations 5–8;
Preetham 1999 Appendices A.1–2 (doi:10.1145/311535.311545);
IALA G1038 ed.3 Table 3; Wyman et al., jcgt.org/published/0002/02/01/paper.pdf, equation 4.
"""

from calendar import isleap
from datetime import date as Date
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import tempfile

import numpy as np

from .display import NITS

DEFAULTS = {"time": 12.0, "date": "2026-06-21", "sky": "clear", "exposure": 0.0, "speed": 0.0}
SKIES = ("clear", "cloudy", "overcast")
# IALA G1038 ed.3 Table 3: geometric solar elevation degrees, illuminance lx.
_ELEVATION = [-18, -12, -6, -5, -0.8, -0.25, 0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90]
_LUX = [
    0.000651,
    0.00831,
    3.4,
    10.8,
    453,
    600,
    732,
    4760,
    10900,
    18600,
    27300,
    36700,
    47000,
    66700,
    85000,
    102000,
    113000,
    120000,
    124000,
]
_CIE = {
    "clear": (-1.0, -0.32, 10.0, -3.0, 0.45),
    "cloudy": (0.0, -1.0, 10.0, -3.0, 0.45),
    "overcast": (4.0, -0.7, 0.0, -1.0, 0.0),
}


def validate_light(light):
    """Return canonical options; reject typos, bool numerics and nonfinite values."""
    if not isinstance(light, dict):
        raise ValueError("light must be an object")
    unknown = light.keys() - {*DEFAULTS, "lamps"}
    if unknown:
        raise ValueError(f"light: unknown fields {', '.join(sorted(unknown))}")
    result = DEFAULTS | light
    hour = result["time"]
    if isinstance(hour, str):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", hour):
            raise ValueError("light.time must be HH:MM or hours in [0, 24)")
        h, m = map(int, hour.split(":"))
        hour = h + m / 60.0
    if isinstance(hour, bool) or not isinstance(hour, (int, float)) or not math.isfinite(hour) or not 0 <= hour < 24:
        raise ValueError("light.time must be HH:MM or hours in [0, 24)")
    result["time"] = float(hour)
    day = result["date"]
    try:
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError
        Date.fromisoformat(day)
    except ValueError:
        raise ValueError("light.date must be a valid YYYY-MM-DD date") from None
    if not isinstance(result["sky"], str) or result["sky"] not in SKIES:
        raise ValueError("light.sky must be clear, cloudy or overcast")
    if "lamps" in result and not isinstance(result["lamps"], bool):
        raise ValueError("light.lamps must be a boolean")
    ev = result["exposure"]
    if isinstance(ev, bool) or not isinstance(ev, (int, float)) or not math.isfinite(ev):
        raise ValueError("light.exposure must be a finite number")
    result["exposure"] = float(ev)
    speed = result["speed"]
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not math.isfinite(speed) or speed < 0:
        raise ValueError("light.speed must be a finite nonnegative number")
    result["speed"] = float(speed)
    return result


def solar_position(time=12.0, date="2026-06-21", latitude=40.0, north=0.0):
    """NOAA sun vector, Z-up; local solar hours already exclude timezone/EOT."""
    cfg = validate_light({"time": time, "date": date})
    day = Date.fromisoformat(cfg["date"])
    hour = cfg["time"]
    if not math.isfinite(latitude) or not -90 <= latitude <= 90 or not math.isfinite(north):
        raise ValueError("latitude must be in [-90,90] and north must be finite")
    g = 2 * math.pi / (366 if isleap(day.year) else 365) * (day.timetuple().tm_yday - 1 + (hour - 12) / 24)
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    lat, h, n = map(math.radians, (latitude, 15 * (hour - 12), north))
    east = -math.cos(decl) * math.sin(h)
    northward = math.cos(lat) * math.sin(decl) - math.sin(lat) * math.cos(decl) * math.cos(h)
    up = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(h)
    return np.array([math.cos(n) * east - math.sin(n) * northward, math.sin(n) * east + math.cos(n) * northward, up])


def horizontal_illuminance(elevation):
    """Log-linear interpolation of IALA Table 3; endpoint clamping is explicit."""
    return float(np.exp(np.interp(elevation, _ELEVATION, np.log(_LUX))))


def cie_luminance(theta, gamma, sun_zenith, sky="clear"):
    """CIE general sky L/Lz; angles radians, theta in the upper hemisphere."""
    a, b, c, d, e = _CIE[sky]

    def f(angle):
        return 1 + c * (np.exp(d * angle) - np.exp(d * math.pi / 2)) + e * np.cos(angle) ** 2

    gradation = 1 + a * np.exp(b / np.maximum(np.cos(theta), 1e-8))
    return gradation * f(gamma) / ((1 + a * math.exp(b)) * f(sun_zenith))


def _chromaticity(theta, gamma, sun_zenith, turbidity=2.0):
    """Preetham Appendix A.2 x,y Perez distributions, daylight domain only."""
    t, T = sun_zenith, turbidity
    xz = (
        (0.00166 * t**3 - 0.00375 * t * t + 0.00209 * t) * T * T
        + (-0.02903 * t**3 + 0.06377 * t * t - 0.03202 * t + 0.00394) * T
        + (0.11693 * t**3 - 0.21196 * t * t + 0.06052 * t + 0.25886)
    )
    yz = (
        (0.00275 * t**3 - 0.00610 * t * t + 0.00317 * t) * T * T
        + (-0.04214 * t**3 + 0.08970 * t * t - 0.04153 * t + 0.00516) * T
        + (0.15346 * t**3 - 0.26756 * t * t + 0.06670 * t + 0.26688)
    )

    def p(coeff, theta, gamma):
        a, b, c, d, e = coeff
        return (1 + a * np.exp(b / np.maximum(np.cos(theta), 1e-8))) * (
            1 + c * np.exp(d * gamma) + e * np.cos(gamma) ** 2
        )

    xc = (-0.0193 * T - 0.2592, -0.0665 * T + 0.0008, -0.0004 * T + 0.2125, -0.0641 * T - 0.8989, -0.0033 * T + 0.0452)
    yc = (-0.0167 * T - 0.2608, -0.0950 * T + 0.0092, -0.0079 * T + 0.2102, -0.0441 * T - 1.6537, -0.0109 * T + 0.0529)
    return xz * p(xc, theta, gamma) / p(xc, 0, t), yz * p(yc, theta, gamma) / p(yc, 0, t)


def sky_radiance(toward, sky="clear", size=(128, 256)):
    """Linear RGB latlong and direct-normal lux; u=.5-atan2(y,x)/(2*pi)."""
    h, w = size
    theta = (np.arange(h)[:, None] + 0.5) * math.pi / h
    phi = (0.5 - (np.arange(w)[None, :] + 0.5) / w) * 2 * math.pi
    directions = np.stack(
        np.broadcast_arrays(np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi), np.cos(theta)), axis=-1
    )
    elevation = math.degrees(math.asin(float(np.clip(toward[2], -1, 1))))
    # Freeze daylight shape at horizon for twilight; never extrapolate Preetham.
    sun = np.array(toward, dtype=float)
    if sun[2] < 0:
        sun[2] = 0
        if np.linalg.norm(sun) < 1e-8:
            sun = np.array([0.0, 1.0, 0.0])
        sun /= np.linalg.norm(sun)
    ts = math.acos(float(np.clip(sun[2], 0, 1)))
    gamma = np.arccos(np.clip(directions @ sun, -1, 1))
    upper = theta < math.pi / 2
    th = np.minimum(theta, math.pi / 2)
    relative = cie_luminance(th, gamma, ts, sky) * upper
    weights = np.sin(theta) * np.maximum(np.cos(theta), 0) * (math.pi / h) * (2 * math.pi / w)
    integral = float(np.sum(relative * weights))
    total = horizontal_illuminance(elevation)
    # Daylight diffuse estimate uses published Preetham zenith luminance.
    # Cloud/overcast put all available illuminance in the sky (obscured sun).
    chi = (4 / 9 - 2 / 120) * (math.pi - 2 * ts)
    zenith = ((4.0453 * 2 - 4.971) * math.tan(chi) - 0.2155 * 2 + 2.4192) * 1000
    diffuse = min(total, max(0.0, zenith) * integral) if sky == "clear" and elevation > 0 else total
    direct = max(0.0, total - diffuse) / toward[2] if elevation > 0 else 0.0
    Y = relative * (diffuse / integral) / NITS
    if sky == "overcast":
        x, y = 0.3127, 0.3290  # D65; CIE overcast distribution has no colour model.
    else:
        x, y = _chromaticity(th, gamma, ts)
    xyz = np.stack(np.broadcast_arrays(x * Y / y, Y, (1 - x - y) * Y / y), axis=-1)
    rgb = np.maximum(
        xyz @ np.array([[3.2406, -0.9689, 0.0557], [-1.5372, 1.8758, -0.2040], [-0.4986, 0.0415, 1.0570]]), 0
    )
    # Preetham chromaticity describes daylight only. Blend below the horizon
    # to a neutral blue night spectrum, preserving the IALA luminance below.
    night = float(np.clip(-elevation / 6., 0., 1.))
    if night:
        neutral = np.array([.82, .93, 1.12])
        neutral /= neutral @ np.array([.2126, .7152, .0722])
        rgb = rgb*(1-night) + Y[..., None]*neutral*night
    # Preserve requested luminance after out-of-gamut negative channel clipping.
    luminance = rgb @ np.array([0.2126, 0.7152, 0.0722])
    rgb *= np.divide(Y, luminance, out=np.zeros_like(Y), where=luminance > 0)[..., None]
    # Lambertian ground with 18% reflectance, including direct illuminance.
    rgb[h // 2 :] = 0.18 * total / (math.pi * NITS)
    return rgb.astype(np.float32), direct


def _write_hdr(path, rgb):
    """Radiance RGBE scanlines, literal packets (readable by all backends)."""
    peak = np.max(rgb, axis=-1)
    mantissa, exponent = np.frexp(peak)
    factor = np.divide(mantissa * 256, peak, out=np.zeros_like(peak), where=peak > 0)
    rgbe = np.zeros((*peak.shape, 4), np.uint8)
    rgbe[..., :3] = np.clip(rgb * factor[..., None], 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(peak > 0, exponent + 128, 0).astype(np.uint8)
    h, w = peak.shape
    with path.open("wb") as f:
        f.write(f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n".encode())
        for row in rgbe:
            f.write(struct.pack(">BBH", 2, 2, w))
            for channel in row.T:
                for start in range(0, w, 127):
                    packet = channel[start : start + 127]
                    f.write(bytes([len(packet)]))
                    f.write(packet.tobytes())


@lru_cache(maxsize=32)
def _sky_file(key, folder_name):
    options = json.loads(key)
    rgb, direct = sky_radiance(np.array(options["toward"]), options["sky"])
    folder = Path(folder_name)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".hdr")
    # Atomic replacement prevents another renderer from reading partial RGBE.
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".hdr", delete=False) as f:
        temporary = Path(f.name)
    try:
        _write_hdr(temporary, rgb)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return str(path), direct


def sunlight_color(elevation, turbidity=2.0):
    """5778 K Planck spectrum with Preetham extinction, Wyman XYZ, Y=1."""
    zenith = 90 - max(0.0, min(90.0, elevation))
    air_mass = 1 / (math.cos(math.radians(zenith)) + 0.15 * (93.885 - zenith) ** -1.253)
    wavelength = np.arange(380.0, 781.0, 5.0)
    microns = wavelength / 1000
    beta = 0.04608 * turbidity - 0.04586
    transmission = np.exp(-air_mass * (0.008735 * microns**-4.08 + beta * microns**-1.3))
    meters = wavelength * 1e-9
    # Planck second radiation constant hc/k = 0.01438776877 m K.
    spectrum = transmission / (meters**5 * np.expm1(0.01438776877 / (meters * 5778.0)))

    def gaussian(center, left, right):
        t = (wavelength - center) * np.where(wavelength < center, left, right)
        return np.exp(-0.5 * t * t)

    matching = np.array(
        [
            1.056 * gaussian(599.8, 0.0264, 0.0323)
            + 0.362 * gaussian(442, 0.0624, 0.0374)
            - 0.065 * gaussian(501.1, 0.049, 0.0382),
            0.821 * gaussian(568.8, 0.0213, 0.0247) + 0.286 * gaussian(530.9, 0.0613, 0.0322),
            1.217 * gaussian(437, 0.0845, 0.0278) + 0.681 * gaussian(459, 0.0385, 0.0725),
        ]
    )
    xyz = matching @ spectrum
    rgb = np.maximum(
        np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.204, 1.057]]) @ xyz, 0
    )
    return (rgb / (rgb @ np.array([0.2126, 0.7152, 0.0722]))).tolist()


@lru_cache(maxsize=256)
def _direct_sample(hour, day, latitude, north, sky):
    # A small quadrature is enough for smoothly varying direct irradiance;
    # the full sky image still uses the original high resolution integration.
    return sky_radiance(solar_position(hour, day, latitude, north), sky, size=(16, 32))[1]


def environment(light, gnss=None, *, cached=None):
    cfg = validate_light(light)
    site = gnss or {}
    toward = solar_position(cfg["time"], cfg["date"], site.get("latitude", 40.0), site.get("north", 0.0))
    elevation = math.degrees(math.asin(float(np.clip(toward[2], -1, 1))))
    # Moving worlds share a sky for five solar minutes; direct sun is continuous.
    sky_hour = math.floor(cfg["time"] * 12) / 12 if cfg["speed"] else cfg["time"]
    cache_step = (cfg["date"], sky_hour, cfg["sky"], site.get("latitude", 40.), site.get("north", 0.))
    if cached is not None and cached.get("cache_step") == cache_step:
        path, direct = cached["sky_file"], cached["cached_direct"]
    else:
        sky_toward = solar_position(sky_hour, cfg["date"], site.get("latitude", 40.), site.get("north", 0.))
        key = json.dumps({"toward": sky_toward.tolist(), "sky": cfg["sky"]}, sort_keys=True)
        path, direct = _sky_file(key, str(Path(tempfile.gettempdir()) / "embodiedosworld-daylight"))
    if cfg["speed"]:
        from datetime import timedelta
        next_hour = sky_hour + 1 / 12
        next_day = cfg["date"]
        if next_hour >= 24:
            next_hour = 0.
            next_day = (Date.fromisoformat(next_day) + timedelta(days=1)).isoformat()
        args = (site.get("latitude", 40.), site.get("north", 0.), cfg["sky"])
        lower = _direct_sample(sky_hour, cfg["date"], *args)
        upper = _direct_sample(next_hour, next_day, *args)
        direct_smooth = lower + (upper - lower) * ((cfg["time"] - sky_hour) * 12)
    else:
        direct_smooth = direct
    lamps = cfg.get("lamps", elevation < 6)
    lux = horizontal_illuminance(elevation)
    return dict(
        sun=(-toward).tolist(),
        sun_power=direct_smooth / NITS if elevation > 0 else 0.,
        cache_step=cache_step,
        cached_direct=direct,
        sun_color=sunlight_color(elevation),
        sky_file=path,
        lamps=lamps,
        exposure=cfg["exposure"],
        exposure_offset=cfg["exposure"],
        elevation=elevation,
        illuminance=lux,
    )
