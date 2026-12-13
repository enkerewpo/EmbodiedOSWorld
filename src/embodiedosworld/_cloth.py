"""Settled kitchen linens. Regenerate the grids with scripts/simulate_cloth.py."""
from pathlib import Path

import numpy as np


def _shell(p):
    """Offset a regular midsurface and stitch the two skins along the hem."""
    rows, cols, _ = p.shape
    v, u = np.indices((rows, cols))
    uv = np.stack((u/(cols-1), v/(rows-1)), axis=-1).reshape(-1, 2)
    dv, du = np.gradient(p, axis=(0, 1))
    normal = np.cross(du, dv)
    offset = normal * (.001 / np.linalg.norm(normal, axis=-1, keepdims=True))
    vertices = np.concatenate((p+offset, p-offset)).reshape(-1, 3)
    n = rows*cols
    grid = np.arange(n).reshape(rows, cols)
    a = grid[:-1, :-1].ravel()
    b, c, d = a+1, a+cols, a+cols+1
    front = np.concatenate((np.column_stack((a, b, c)), np.column_stack((b, d, c))))
    i = np.concatenate((grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0]))
    j = np.roll(i, -1)
    faces = np.concatenate((front, front[:, ::-1]+n, np.column_stack((i, i+n, j)),
                            np.column_stack((j, i+n, j+n))))
    # Wrap the outer stitch across the thickness without zero-area UVs.
    inset = .002 / (.0045*np.array((cols-1, rows-1)))
    back = inset + uv*(1-2*inset)
    return vertices, faces.astype(np.int32), np.concatenate((uv, back)).astype(np.float32)


def drape(a):
    asset = Path(__file__).with_name("render_assets") / "cloth.npz"
    with np.load(asset) as grids:
        for key in ("towel", "dishcloth"):
            a.mesh(key, *_shell(grids[key]))


def weave(part, images, key):
    """Warp and weft relief, woven stripes or checks, and a stitched hem."""
    part.maps.update(color=key, normal=key+"_normal", roughness=key+"_rough")
    part.rough = 1.
    if key in images:
        return
    towel = key == "towel"
    rows, cols = (960 if towel else 448), 512
    y, x = np.indices((rows, cols), dtype="f")
    u, v = np.minimum(x, cols-1-x), np.minimum(y, rows-1-y)
    rng = np.random.default_rng(712)
    fiber = rng.standard_normal((rows, cols), dtype="f")
    yarn = (np.cos(np.pi*x/2)*np.cos(np.pi*y/2) + .19*fiber
            + .24*rng.standard_normal((1, cols), dtype="f")
            + .24*rng.standard_normal((rows, 1), dtype="f"))
    if towel:
        dye = ((abs(u-25) < 3) | (abs(u-41) < 9) | (abs(u-57) < 3)).astype("f")
        ink = (160, 65, 44)
    else:
        dye = .5*((x % 56 < 19).astype("f") + (y % 56 < 19).astype("f"))
        ink = (47, 76, 97)
    edge = np.minimum(u, v)
    stitches = (abs(edge-9) <= 1) & ((x+y) % 6 < 4)
    relief = yarn + 1.6*(edge < 9) - 1.1*stitches
    dy, dx = np.gradient(relief)
    normal = np.stack((-.28*dx, .28*dy, np.ones_like(x)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    images[key+"_normal"] = np.uint8(127.5+127.5*normal)
    rough = np.uint8(np.clip(217+9*yarn+4*fiber, 0, 255))
    images[key+"_rough"] = np.repeat(rough[..., None], 3, axis=-1)
    base = np.array((237, 223, 196), dtype="f")
    rgb = base + dye[..., None]*(np.array(ink, dtype="f")-base)
    images[key] = np.uint8(np.clip(rgb+(10*yarn-23*stitches)[..., None], 0, 255))
