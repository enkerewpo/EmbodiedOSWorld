"""Window garden in room coordinates. Every foreground surface enters the MJCF."""
from math import cos, sin, pi

import numpy as np


def _grid(rows, cols):
    a = np.arange(rows*cols).reshape(rows, cols)[:-1, :-1].ravel()
    return np.vstack((np.c_[a, a+1, a+cols], np.c_[a+1, a+cols+1, a+cols]))


def foliage(a, base, scale, species, seed):
    """Arching strap leaves, paired basil leaves and a trailing heartleaf vine."""
    rng = np.random.default_rng(seed)
    sets = {"leaf": [], "sage": []}
    stems = []
    phi = np.arange(6)*pi/3
    ring = np.c_[np.cos(phi), np.sin(phi), np.zeros(6)]*.0016*scale
    garden = species == "shrub"
    rows, cols = (5, 3) if garden else (10, 5)
    t, u = np.mgrid[0:1:complex(rows), -1:1:complex(cols)]
    uv = np.c_[((u+1)/2).ravel(), t.ravel()]
    faces = _grid(rows, cols)
    grid = np.arange(rows*cols).reshape(rows, cols)
    edge = np.r_[grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0]]
    other = np.roll(edge, -1)
    count = len(uv)
    shell = np.vstack((faces[:, ::-1], faces+count, np.c_[edge, other, other+count],
                       np.c_[edge, other+count, edge+count]))
    for i in range(18 if garden else 11):
        angle = i*2.4+rng.normal(0, .15)
        radial = np.array([cos(angle), sin(angle), 0])
        up = np.array([0., 0., 1.])
        root = np.asarray(base)+scale*radial*rng.uniform(.006, .046)
        vine = species == "vine"
        strap = species == "strap"
        reach = rng.uniform(.045, .144)
        tall = rng.uniform(.115, .292)
        if strap:
            reach *= .25
            tall *= .22
        if vine and i % 3 == 0:
            reach, tall = .158, -.095
            radial = np.array([-1., .4*sin(angle), 0])
        last = root
        levels = 1 if strap else (6 if garden else 4)
        for j in range(1, levels+1):
            along = j/levels
            tip = root+scale*(radial*reach*along+up*(tall*along+.065*sin(pi*along)))
            stems.append(np.vstack((last+ring, tip+ring)))
            last = tip
            for sign in ((1,) if strap else (-1, 1)):
                yaw = angle+sign*rng.uniform(.43, 1.61) if not strap else angle
                forward = np.array([cos(yaw), sin(yaw), 0.])
                across = np.array([-sin(yaw), cos(yaw), rng.uniform(-.36, .36)])
                length = rng.uniform(.057, .107)*(1-.23*along)
                width = length*(.44 if vine else .29)
                rise = rng.uniform(.1, .75)
                droop = rng.uniform(.36, .99)
                shape = np.sin(pi*t)**.72
                if strap:
                    length = rng.uniform(.24, .385)
                    width = rng.uniform(.011, .024)
                    rise, droop = 1.14, rng.uniform(.18, 1.51)
                    shape = (1-t)**.56
                elif vine:
                    shape = np.sin(pi*t**.59)**.75
                w = width*(.02+shape)*(1+.055*np.sin(21*t+u*3))
                spine = length*t*(.48 if strap else .95)
                if vine:
                    spine -= .02*abs(u)*shape*(1-t)
                height = length*(rise*t-droop*t**2)+w*(.21*abs(u)+.07*np.sin(t*9)*u)
                p = tip+scale*(spine[..., None]*forward+(w*u)[..., None]*across
                               +height[..., None]*up)
                key = "sage" if rng.random() < .26+along*.18 else "leaf"
                # A thin lamina with opposite normals, not a transparent card.
                front = p.reshape(-1, 3)
                sets[key].append(np.vstack((front, front-[0, 0, .00032])))
    for key, patches in sets.items():
        if patches:
            a.mesh(key, np.vstack(patches),
                   np.vstack([shell+i*2*count for i in range(len(patches))]),
                   np.tile(uv, (2*len(patches), 1)))
    # Merge all petioles in a pot. Use the same six-sided profile in both passes.
    i = np.arange(6)
    j = (i+1) % 6
    sides = np.vstack((np.c_[i, j, j+6], np.c_[i, j+6, i+6]))
    a.mesh("shoot", np.vstack(stems), np.vstack([sides+k*12 for k in range(len(stems))]),
           np.zeros((len(stems)*12, 2)))


def exterior(a):
    # The landscape is printed on a finite curved return behind a real yard.
    # Keep the visible sky on that return too, never substitute a skybox hit.
    r = 5.1
    theta = np.linspace(-pi/2, pi/2, 81)
    z = np.linspace(-.36, 6.5, 24)
    angle, height = np.meshgrid(theta, z)
    x, y = 2.99+r*np.cos(angle), -.35+r*np.sin(angle)
    points = np.stack([x, y, height], axis=-1).reshape(-1, 3)
    uv = np.stack([.5-angle/(2*pi), .5-np.arctan((height-1.42)/r)/pi], axis=-1)
    # Close the zenith for cameras close to the open sash.
    i = np.arange(len(points)-len(theta), len(points)-1)
    cap = np.c_[i+1, i, np.full_like(i, len(points))]
    a.mesh("horizon", np.vstack((points, [2.99, -.35, z[-1]])),
           np.vstack((_grid(len(z), len(theta))[:, ::-1], cap)),
           np.vstack((uv.reshape(-1, 2), [.5, .01])))
    a.box("grass", (5.54, -.35, -.14), (5.1, 10.4, .16))
    # Horizontal cedar battens and eased cap. Gaps reveal the further hedge.
    for y in (-4.2, -2.51, -.82, .87, 2.56):
        a.box("board", (5.86, y, .52), (.076, .076, 1.27))
    for j in range(10):
        a.box("cedar", (5.92, -.8, .012+j*.116), (.032, 7.5, .109))
    a.box("oak", (5.88, -.8, 1.153), (.134, 7.5, .033))
    for i, y in enumerate((-2.43, -1.46, -.71, .29, 1.1)):
        size = (3.2, 2.25, 2.8, 2., 3.5)[i]
        x = 4.48+.46*sin(3.7*i)
        a.disc("clay", x, y, -.06, .33, .224)
        a.disc("clay", x, y, .217, .074, .245)
        a.disc("board", x, y, .29, .008, .22)
        foliage(a, (x, y, .29), size, "shrub", 125+i)


def garden_maps(part, images, key):
    if key == "horizon":
        from ..rendering.studio import PARK, STUDIO
        from ..rendering.ibl import _radiance
        hdr = _radiance(PARK if PARK.is_file() else STUDIO)
        images[key] = np.uint8(255*np.clip(hdr*.57, 0, 1))
        part.maps["emissive"] = key
        part.glow = 2.8
    elif key in ("leaf", "sage"):
        if "veins" not in images:
            y, x = np.mgrid[0:1:256j, -1:1:128j]
            ribs = np.exp(-((np.sin(25*y-6*abs(x))/.22)**2))
            vein = 38*np.exp(-900*x*x)+14*ribs
            tone = 206+19*y-26*x*x+vein+np.random.default_rng(17).normal(0, 5, x.shape)
            images["veins"] = np.uint8(np.clip(tone[..., None]*[1.02, 1., .86], 0, 255))
        part.maps["color"] = "veins"
