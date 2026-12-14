"""Convert a Radiance RGBE panorama to a linear floating-point KTX cubemap."""

import struct
import numpy as np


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


def cubemap(path, size=256, bounce=False):
    # A direct sun is a separate light. Bound radiance before RGBA16F conversion.
    hdr = np.minimum(_radiance(path), 256.)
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
    if bounce:  # Ceilings are lit by the sunny floor below them, not by the meadow in the picture.
        above = y > 0
        hdr[~above] = 5*np.average(hdr[above], axis=0, weights=weights[above]).mean()*np.array([1.04, 1., .94])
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
