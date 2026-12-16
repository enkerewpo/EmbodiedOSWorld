"""Convert a Radiance RGBE panorama to a linear floating-point KTX cubemap."""

import copy
from functools import cache
from pathlib import Path
import struct

import mujoco as mj
import numpy as np

from .lighting import lights


def _radiance(path):
    with path.open("rb") as f:
        while (line := f.readline()) and line.strip():
            pass
        y, h, x, w = f.readline().split()
        if (y, x) != (b"-Y", b"+X"):
            raise ValueError("Expected a top-down Radiance panorama")
        h, w = int(h), int(w)
        raw = np.empty((h, 4, w), np.uint8)
        for row in raw:
            if f.read(4) != struct.pack(">BBH", 2, 2, w):
                raise ValueError("Expected RGBE scanline encoding")
            for channel in row:
                i = 0
                while i < w:
                    count = f.read(1)[0]
                    if count > 128:
                        count -= 128
                        channel[i : i + count] = f.read(1)[0]
                    elif count:
                        channel[i : i + count] = np.frombuffer(f.read(count), np.uint8)
                    else:
                        raise ValueError("Invalid run length")
                    i += count
    return np.ldexp(raw[:, :3].transpose(0, 2, 1).astype("f"), raw[:, 3, :, None].astype(int) - 136)


def dome_pixels(dome, clamp):
    """Read a UsdLux dome into the renderer's world-space Z-up panorama."""
    pixels = np.minimum(_radiance(Path(dome["inputs:texture:file"])), clamp)
    rotation = np.asarray(dome["xformOp:transform"], dtype=float)[:3, :3]
    legacy = np.diag([-1., -1., 1.])
    if not np.array_equal(rotation, legacy):
        h, w = pixels.shape[:2]
        phi = (np.arange(w)+.5)/w*(2*np.pi)
        theta = (np.arange(h)+.5)/h*np.pi
        directions = np.stack(np.broadcast_arrays(-np.sin(theta[:, None])*np.cos(phi),
            np.sin(theta[:, None])*np.sin(phi), np.cos(theta[:, None])), axis=-1)
        local = directions @ np.linalg.inv(rotation)
        local /= np.linalg.norm(local, axis=-1, keepdims=True)
        u = (-np.arctan2(local[..., 1], local[..., 0])/(2*np.pi)*w) % w
        v = np.arccos(np.clip(local[..., 2], -1, 1))/np.pi*h
        pixels = pixels[np.minimum(v.astype(int), h-1), u.astype(int) % w]
    return pixels * radiance(dome) * np.asarray(dome.get("inputs:color", [1., 1., 1.]), dtype=pixels.dtype)


def sky(stage, display):
    """The environment picture in the radiance units of the authored stage."""
    dome = next(light for light in lights(stage) if light["type"] == "DomeLight")
    return dome_pixels(dome, display["environment_clamp"])


def surroundings(model, data, draws, images, rig, eye, size=None, paths=None, bounces=None, *, display=None, cache=None, sources=None):
    """What a point inside the scene sees: the sky where it is open, lit walls elsewhere.

    Filament lights every surface with one panorama and has no bounced light of its own.
    Rays through MuJoCo's geometry give it a panorama that knows about the ceiling.
    """
    metered = display is not None and display.get("metering")
    size = size if size is not None else ((16, 32) if metered else (64, 128))
    paths = paths if paths is not None else (2 if metered else 4)
    bounces = bounces if bounces is not None else (2 if metered else 3)
    # This low-frequency diffuse probe is separate from the full-resolution sky.
    # Retain the ray geometry and intersections across changes of illumination.
    if cache is None:
        cache = {}
    if cache.get("model") is not model:
        cache.clear()
        cache.update(model=model, space=copy.copy(model))
    space = cache["space"]
    space.geom_group[:] = 5
    space.geom_size[:] = model.geom_size
    albedo, glow = np.zeros((2, model.ngeom, 3))
    # Many facade parts share one texture. Average it once per image, not once
    # per window/wall on every environment change.
    averages = cache.setdefault("texture_averages", {})
    for part in draws:
        if part.geom is None or not part.static or not part.cast_shadow:
            continue
        texels = images[part.maps["color"]] if "color" in part.maps else None
        if texels is not None and texels.ndim == 3 and texels.shape[2] == 4:
            continue  # Rays cannot see the holes between leaves, so let the sky through.
        space.geom_group[part.geom] = 0
        color = np.array(part.color[:3])
        if texels is not None:
            key = part.maps["color"]
            previous = averages.get(key)
            if previous is None or previous[0] is not texels:
                sampled = texels[::8, ::8].reshape(-1, *texels.shape[2:])[..., :3]/255.
                mean = np.where(sampled <= .04045, sampled/12.92,
                                ((sampled+.055)/1.055)**2.4).mean(axis=0)
                averages[key] = texels, mean
            color = color*averages[key][1]
        albedo[part.geom], glow[part.geom] = color, color*part.emission
    included = np.flatnonzero(space.geom_group == 0)
    geometry = (tuple(size), paths, bounces, tuple(eye),
                space.geom_group.tobytes(), model.geom_size[included].tobytes(),
                data.geom_xpos[included].tobytes(), data.geom_xmat[included].tobytes())
    if cache.get("geometry") != geometry:
        cache.update(geometry=geometry, rays={}, direct={})
    shown = np.array([1, 0, 0, 0, 0, 0], np.uint8)
    sources = lights(rig) if sources is None else sources
    outside = sky(rig, display)
    direct_lights = [light for light in sources if light["type"] != "DomeLight" and radiance(light) > 0]
    rng = np.random.default_rng(0)
    geom, normal = np.empty((1, 1), np.int32), np.empty((3, 1))

    def open_sky(direction):
        h, w, _ = outside.shape
        u = (.5-np.arctan2(direction[:, 1], direction[:, 0])/(2*np.pi))*w
        v = np.arccos(np.clip(direction[:, 2], -1, 1))*h/np.pi
        return outside[np.minimum(v.astype(int), h-1), u.astype(int) % w]

    def cast(start, direction):
        key = (start.tobytes(), direction.tobytes())
        if key in cache["rays"]:
            return cache["rays"][key]
        ids, at, facing = np.full(len(start), -1), np.zeros_like(start), np.zeros_like(start)
        if len(start) and np.all(start == start[0]):
            # The primary panorama shares one origin: MuJoCo batches its
            # broad-phase geometry traversal for the entire ray packet.
            ids = np.empty(len(start), np.int32)
            reach = np.empty(len(start))
            mj.mj_multiRay(space, data, start[0], direction.ravel(), shown,
                          True, -1, ids, reach, facing.ravel(), len(start), np.inf)
            hit = reach >= 0
            at[hit] = start[hit]+reach[hit, None]*direction[hit]
        else:
            for i, (p, d) in enumerate(zip(start, direction)):
                reach = mj.mj_ray(space, data, p, d, shown, True, -1, geom, normal)
                if reach >= 0:
                    ids[i], at[i], facing[i] = geom[0, 0], p+reach*d, normal[:, 0]
        facing *= -np.sign((facing*direction).sum(1, keepdims=True))
        result = ids, at+1e-4*facing, facing
        cache["rays"][key] = result
        return result

    def direct(at, facing):
        total = np.zeros_like(at)
        packet = (at.tobytes(), facing.tobytes())
        for index, light in enumerate(direct_lights):
            key = (packet, light.get("path", index))
            # Color does not affect visibility. Replace the previous state for
            # this source, so a changing sun cannot grow the cache indefinitely.
            signature = repr({k: v for k, v in light.items() if k != "inputs:color"})
            previous = cache["direct"].get(key)
            if previous is not None and previous[0] == signature:
                total += previous[1][:, None]*light["inputs:color"]
                continue
            transform = np.asarray(light["xformOp:transform"])
            direction = -transform[2, :3]
            aim = direction/np.linalg.norm(direction)
            if light["type"] == "DistantLight":
                toward, reach = np.tile(-aim, (len(at), 1)), np.full(len(at), np.inf)
                power = np.full(len(at), np.pi*radiance(light))
            else:
                toward = transform[3, :3]-at
                reach = np.maximum(np.linalg.norm(toward, axis=1), 1e-6)
                toward /= reach[:, None]
                power = intensity(light, -toward @ aim)/reach**2
            power = power*np.maximum((toward*facing).sum(1), 0)
            # Vectorized distance, cone and cosine tests leave only reachable,
            # contributing surface/light pairs for expensive visibility rays.
            if metered:
                power[power <= 1e-4] = 0.
            for i in np.flatnonzero(power > 1e-4):
                hit = mj.mj_ray(space, data, at[i], toward[i], shown, True, -1, None)
                if 0 <= hit < reach[i]-.02:
                    power[i] = 0
            cache["direct"][key] = signature, power
            total += power[:, None]*light["inputs:color"]
        return total

    h, w = size
    theta, phi = np.meshgrid((np.arange(w)+.5)*2*np.pi/w-np.pi, (np.arange(h)+.5)*np.pi/h)
    first = np.stack((np.sin(phi)*np.cos(theta), -np.sin(phi)*np.sin(theta), np.cos(phi)), -1).reshape(-1, 3)
    ids, at, facing = cast(np.tile(np.asarray(eye, float), (len(first), 1)), first)
    result = np.where(ids[:, None] < 0, open_sky(first), 0.)
    seen = np.flatnonzero(ids >= 0)
    result[seen] += glow[ids[seen]] + albedo[ids[seen]]/np.pi*direct(at[seen], facing[seen])
    for _ in range(paths):
        rows, g, p, n = seen, ids[seen], at[seen], facing[seen]
        weight = np.full((len(rows), 3), 1/paths)
        for bounce in range(bounces):
            weight = weight*albedo[g]
            d = rng.normal(size=p.shape)
            d = n+d/np.linalg.norm(d, axis=1, keepdims=True)  # cosine-weighted
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            g, p, n = cast(p, d)
            out = g < 0
            np.add.at(result, rows[out], weight[out]*open_sky(d[out]))
            rows, g, p, n, weight = (a[~out] for a in (rows, g, p, n, weight))
            np.add.at(result, rows, weight*(glow[g]+albedo[g]/np.pi*direct(p, n)))
    return result.reshape(h, w, 3).astype("f")


def radiance(light):
    """Read UsdLux intensity including its standard exposure multiplier."""
    return light["inputs:intensity"] * 2**light.get("inputs:exposure", 0.)


def intensity(light, cosine):
    """Watts per steradian of a UsdLux lamp at an angle from its axis."""
    angle = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
    if light.get("inputs:shaping:ies:file"):
        power = radiance(light)*np.interp(angle, *zip(*ies_samples(light["inputs:shaping:ies:file"])))
    else:
        power = radiance(light)*np.maximum(cosine, 0)
    cone = light.get("inputs:shaping:cone:angle", 90.)
    softness = light.get("inputs:shaping:cone:softness", 0.)
    if cone < 90. or softness:
        fade = np.clip((cone-angle)/max(cone*softness, 1e-12), 0, 1)
        power = power*fade
    return power


@cache
def ies_samples(path):
    """Read rotationally symmetric Type-C LM-63 photometry from its USD asset."""
    text = Path(path).read_text()
    marker = "TILT=NONE"
    if marker not in text:
        raise ValueError("IES adapter requires an LM-63 profile with TILT=NONE")
    values = list(map(float, text.split(marker, 1)[1].replace(",", " ").split()))
    if len(values) < 13:
        raise ValueError("Incomplete LM-63 photometry")
    vertical, horizontal, kind = int(values[3]), int(values[4]), int(values[5])
    if horizontal != 1 or kind != 1:
        raise ValueError("IES adapter supports rotationally symmetric Type-C profiles only")
    angles = values[13:13+vertical]
    candela = values[14+vertical:14+2*vertical]
    if len(angles) != vertical or len(candela) != vertical:
        raise ValueError("Incomplete LM-63 angular samples")
    return tuple((angle, value*values[2]) for angle, value in zip(angles, candela))


def cubemap(hdr, size=256):
    h, w, _ = hdr.shape
    u, v = np.meshgrid(
        (np.arange(size) + 0.5) * 2 / size - 1, (np.arange(size) + 0.5) * 2 / size - 1
    )
    a = np.ones_like(u)
    faces = []
    for x, y, z in [(a, -v, -u), (-a, -v, u), (u, a, v), (u, -a, -v), (u, -v, a), (-u, -v, -a)]:
        j = ((0.5 + np.arctan2(z, x) / (2 * np.pi)) * w).astype(int) % w
        i = (np.arccos(y / np.sqrt(x * x + y * y + z * z)) * h / np.pi).astype(int)
        faces.append(np.dstack((hdr[i, j], a)))
    data = np.asarray(faces, dtype="f")
    # KTX1 Filament IBL convention: RGBA16F and irradiance SH.
    # Integrate the panorama over solid angle; polynomial coefficients include
    # clamped-cosine convolution divided by pi.
    theta, phi = np.meshgrid(
        (np.arange(w) + 0.5) * 2 * np.pi / w - np.pi, (np.arange(h) + 0.5) * np.pi / h
    )
    x, y, z = np.sin(phi) * np.cos(theta), np.cos(phi), np.sin(phi) * np.sin(theta)
    basis = (
        np.ones_like(x),
        2 * y,
        2 * z,
        2 * x,
        3.75 * x * y,
        3.75 * y * z,
        0.3125 * (3 * z * z - 1),
        3.75 * x * z,
        0.9375 * (x * x - y * y),
    )
    weights = np.sin(phi)
    coeff = [np.einsum("ij,ijk->k", b * weights, hdr) / weights.sum() for b in basis]
    text = " ".join(f"{c:.7g}" for rgb in coeff for c in rgb)
    sh = b"sh\0" + text.encode() + b" " + b"\0"
    meta = struct.pack("<I", len(sh)) + sh + b"\0" * (-len(sh) % 4)
    result = bytearray(b"\xabKTX 11\xbb\r\n\x1a\n")
    result.extend(
        struct.pack(
            "<13I",
            0x04030201,
            0x140B,
            2,
            0x1908,
            0x881A,
            0x1908,
            size,
            size,
            0,
            0,
            6,
            size.bit_length(),
            len(meta),
        )
    )
    result.extend(meta)
    while size:
        result.extend(struct.pack("<I", size * size * 8))
        result.extend(data.astype("<f2").tobytes())
        size //= 2
        if size:
            data = data.reshape(6, size, 2, size, 2, 4).mean((2, 4))
    return bytes(result)
