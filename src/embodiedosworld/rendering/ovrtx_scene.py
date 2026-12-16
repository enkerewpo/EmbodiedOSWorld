"""Author a retained, Z-up USD scene for the optional OVRTX renderer."""

import struct

import numpy as np

RGB_VAR = "HdrColor"
DEPTH_VAR = "Depth"
MODE = "RealTimePathTracing"
OFFLINE_MODE = "PathTracing"
REFERENCE_SPP = 32


def row_transform(position, rotation):
    """Convert a MuJoCo local-to-world rotation to USD's row-vector convention."""
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, :3] = np.asarray(rotation).reshape(3, 3).T
    matrix[3, :3] = position
    return matrix


def light_transform(position, direction):
    """USD lights emit along local -Z."""
    z = -np.asarray(direction, dtype=float)
    z /= np.linalg.norm(z)
    x = np.cross([0, 1, 0] if abs(z[2]) > .99 else [0, 0, 1], z)
    x /= np.linalg.norm(x)
    return row_transform(position, np.column_stack((x, np.cross(z, x), z)))


def _products(out, cameras, width, height, mode):
    print('def Scope "Render" {', file=out)
    for source in (RGB_VAR, DEPTH_VAR):
        print(f'    def RenderVar "{source}" {{', file=out)
        print(f'        string sourceName = "{source}"', file=out)
        print('        uniform token sourceType = "raw"\n    }', file=out)
    for index in cameras.values():
        print(f'    def RenderProduct "Camera_{index}" {{', file=out)
        print(f'        rel camera = </World/Camera_{index}>', file=out)
        print(f'        int2 resolution = ({width}, {height})', file=out)
        print('        float pixelAspectRatio = 1', file=out)
        print(f'        rel orderedVars = [</Render/{RGB_VAR}>, </Render/{DEPTH_VAR}>]', file=out)
        print(f'        token omni:rtx:rendermode = "{mode}"', file=out)
        if mode == OFFLINE_MODE:
            print(f'        uint omni:rtx:pt:samplesPerPixel = {REFERENCE_SPP}', file=out)
            print(f'        int omni:rtx:pt:samplesPerIteration = {REFERENCE_SPP}', file=out)
            print('        bool omni:rtx:pt:adaptiveSampling:enabled = false', file=out)
            # The native light-sampling cache produces biased horizontal bands
            # on the floor, even with denoising and radiance caching disabled.
            print('        bool omni:rtx:pt:lightCache:enabled = false', file=out)
            print('        uint omni:rtx:pt:limits:maxBounces = 10', file=out)
        else:
            print('        uint omni:rtx:rtpt:maxBounces = 10', file=out)
            # Trace the full physical roughness range instead of terminating
            # rough diffuse paths in the native approximation cache.
            print('        float omni:rtx:rtpt:maxRoughness = 1', file=out)
            print('        bool omni:rtx:rtpt:cached:terminatePathOnFirstDiffuseHit = false', file=out)
        print('        int omni:rtx:dlss:frameGenerationInterpolatedFrameCount = 0', file=out)
        print('    }', file=out)
    print('}', file=out)


def _write_hdr(path, pixels):
    """Write linear RGB as Radiance RGBE without an optional image dependency."""
    pixels = np.maximum(np.asarray(pixels, dtype=np.float32), 0.)
    height, width, _ = pixels.shape
    _, exponent = np.frexp(pixels.max(axis=2))
    rgbe = np.empty((height, width, 4), np.uint8)
    rgbe[:, :, :3] = np.minimum(np.ldexp(pixels, 8-exponent[:, :, None]), 255).astype(np.uint8)
    rgbe[:, :, 3] = np.where(pixels.max(axis=2) > 0, exponent+128, 0).astype(np.uint8)
    with path.open("wb") as stream:
        stream.write(f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {height} +X {width}\n".encode("ascii"))
        for row in rgbe:
            stream.write(struct.pack(">BBH", 2, 2, width))
            for channel in row.T:
                for start in range(0, width, 127):
                    block = channel[start:start+127]
                    stream.write(bytes([len(block)]))
                    stream.write(block.tobytes())


def write_scene(path, model, data, width, height, *, environment=True, mode=MODE):
    """Export the shared retained USD visual scene."""
    from .usd_scene import scene
    retained = scene(model, data)
    previous = retained.environment
    retained.width, retained.height = width, height
    retained._cameras(model)
    retained._select('default')
    retained.update(data)
    retained.environment = environment
    try:
        cameras, dynamic, hdr = retained.export(path, mode=mode)
        return cameras, dynamic, hdr if environment else None
    finally:
        retained.environment = previous
