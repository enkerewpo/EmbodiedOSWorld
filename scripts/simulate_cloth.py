"""Bake both kitchen linens. Run with Python from the project root.

The cloth starts gathered by hand. Position-based dynamics then relaxes it
under gravity on the countertop, with static friction on horizontal contacts.
Only the settled midsurfaces ship with the scene.
"""
import numpy as np
from scipy.ndimage import zoom

from embodiedosworld.downloads import pack

ASSET = pack("studio")/"cloth.npz"  # Publish it with scripts/pack_assets.py.
STEP = .009
EDGE, TOP = .803, .9
RADIUS = .00165


def gather(towel):
    rows, cols = (61, 33) if towel else (29, 33)
    v, u = np.indices((rows, cols)) * STEP
    # Roll the warp back and forth without lengthening the weft. Cross
    # grain variation keeps adjacent folds from falling exactly in parallel.
    phase = u * (79 if towel else 101) + 1.7*np.sin(9*v + 16*u)
    angle = (.78 if towel else 1.37)*np.sin(phase) + .22*np.cos(47*u + 17*v)
    x = np.cumsum(STEP*np.cos(angle), axis=1)
    h = np.cumsum(STEP*np.sin(angle), axis=1)
    x -= x.mean(axis=1, keepdims=True)
    h -= h.mean(axis=1, keepdims=True)
    if towel:
        # Feed the short end over the counter. The bias makes one corner
        # hang slightly lower, with the hem free to swing during settling.
        s = v - .229 + .15*x
        r = .032 + h
        a = np.clip(-s/.032, 0, np.pi/2)
        y = EDGE + np.maximum(0, s) - r*np.sin(a)
        z = TOP + r*np.cos(a) + np.minimum(0, s+.032*np.pi/2)
        x -= 2.327
    else:
        y = v - v.mean()
        z = TOP + .057 + h + .013*np.cos(24*y+16*x)
        x, y = 1.69+.98*x-.199*y, .978+.199*x+.98*y
    return np.stack((x, y, z), axis=-1)


def contacts(p, old, towel):
    _, y, z = p.transpose(2, 0, 1)
    # The slab has a sharp front edge. Use the exterior quarter cylinder
    # traced by the particle center as it slides around the corner.
    dy, dz = np.maximum(EDGE-y, 0), np.maximum(z-TOP, 0)
    d = np.maximum(np.hypot(dy, dz), 1e-12)
    push = np.maximum(RADIUS/d - 1, 0)
    y -= dy*push
    z += dz*push
    touch = (y >= EDGE) & (z <= TOP+RADIUS)
    z[touch] = TOP+RADIUS
    p[touch, :2] = old[touch, :2]
    if towel:
        # Keep the loose end outside the cabinet and its brass drawer pull.
        y[:] = np.minimum(y, np.where(z < TOP, .838-RADIUS, np.inf))
        inside = (abs(p[..., 0]+2.327) < .083) & (abs(z-.754) < .009)
        y[inside] = np.minimum(y[inside], .801-np.sqrt(.009**2-(z[inside]-.754)**2))


def settle(towel):
    p = gather(towel)
    velocity = np.zeros_like(p)
    springs = []
    for di, dj, weight in ((1, 0, .37), (0, 1, .37), (1, 1, .19), (1, -1, .19),
                           (2, 0, .105), (0, 2, .105)):
        left = np.s_[:(-di or None), max(0, -dj):(-dj if dj > 0 else None)]
        right = np.s_[di:, max(0, dj):(dj if dj < 0 else None)]
        springs.append((left, right, STEP*np.hypot(di, dj), weight))
    dt = .0024
    correction = np.zeros_like(p)
    for _ in range(220):
        old = p.copy()
        velocity[..., 2] -= 9.81*dt
        p += dt*velocity
        for _ in range(6):
            # Jacobi projections of warp/weft, bias and two-hop bending
            # constraints. Equal and opposite impulses conserve momentum.
            correction.fill(0)
            for left, right, rest, weight in springs:
                d = p[right] - p[left]
                length = np.sqrt(np.einsum("ijk,ijk->ij", d, d))
                move = d * (.58*weight*(1-rest/length))[..., None]
                correction[left] += move
                correction[right] -= move
            p += correction
            contacts(p, old, towel)
        velocity = .975*(p-old)/dt
    # Interpolate before solidifying. Reproject after cubic interpolation
    # to keep the inner skin clear of the stone at tight bends.
    p = zoom(p, [2 - 1/n for n in p.shape[:2]] + [1], order=3, mode="nearest")
    contacts(p, p.copy(), towel)
    if towel:
        # Chords spanning a convex edge can cut inside the obstacle even
        # when their endpoints clear it. Pad by a small margin around corners.
        x, y, z = p.transpose(2, 0, 1)
        shift = .55*np.maximum(.008-np.hypot(y-EDGE, z-TOP), 0)
        y -= shift
        z += shift
        cap = np.maximum(abs(x+2.327)-.082, 0)
        d = np.sqrt(cap**2+(z-.754)**2)
        y[:] = np.minimum(y, np.where(
            d < .010, .801-np.sqrt(np.maximum(.010**2-d**2, 0)), np.inf))
    if not np.isfinite(p).all():
        raise ValueError("Unstable cloth simulation")
    print("towel" if towel else "dishcloth", p.shape, p.min((0, 1)), p.max((0, 1)))
    return p.astype("<f4")


if __name__ == "__main__":
    np.savez_compressed(ASSET, towel=settle(True), dishcloth=settle(False))
