"""Checks that a robot can get from its start to every room and every location of a scene, also across stories."""
from dataclasses import dataclass

import mujoco as mj
import numpy as np

from ..scenes import files
from .problems import outer_points

CELL = .05
MARGIN = 6.    # meters around the rooms and the start in which a way may lie
HEADROOM = 1.5
# What each kind of robot can step over, and the radius that it needs around its middle, in meters
KINDS = {"wheels": (.03, .27), "legs": (.20, .20)}
COLORS = {"wheels": "#a9d7bd", "legs": "#f4d58d", "none": "#eda9a0", "wall": "#39424a",
          "other": "#e8eaec"}


@dataclass
class Goal:
    """A room or a location: middle, height of its floor, and its two half widths along its own axes."""
    name: str
    at: np.ndarray
    half: np.ndarray
    axes: np.ndarray
    room: bool

    def holds(self, points):
        local = (points[:, :2]-self.at[:2]) @ self.axes
        return (np.abs(local) < self.half).all(axis=1) & (np.abs(points[:, 2]-self.at[2]) < .15)


def routes(sim, scene, output=None):
    """Problems, notes and one picture per story. Empty if there are no rooms and no locations to get to."""
    goals = _goals(sim, scene)
    if not goals:
        return [], [], []
    start = sim.data.body(sim.robot.base).xpos.copy()
    ground = Ground(sim, np.array([start[:2], *(g.at[:2] for g in goals)]),
                    max(np.linalg.norm(g.half) for g in goals))
    links = list(_links(sim))
    found = {kind: ground.reach(start, [link[1:] for link in links if kind in link[0]], *limits) for kind, limits in KINDS.items()}
    problems, groups = [], {"both": [], "wheels": [], "legs": []}
    for goal in goals:
        can = [kind for kind, (free, reached) in found.items() if ground.covers(goal, free, reached)]
        if can:
            groups["both" if len(can) == 2 else can[0]].append(goal.name)
        else:
            problems.append(f"no robot can get from its start to {goal.name}. {ground.gap(goal, *found['legs'])}")
    notes = [f"{who} can get from the start to {', '.join(groups[key])}" for key, who in (
        ("both", "robots on wheels and on legs"), ("wheels", "only robots on wheels"),
        ("legs", "only robots on legs, which climb steps,")) if groups[key]]
    return problems, notes, [] if output is None else _draw(ground, goals, found, start, output)


def _goals(sim, scene):
    given = {path: name for name, path in files.instances(scene, sim).items()}
    sites = [(given[f"{path}:{place}"], f"{path}:{place}", True) for path, block in sim.blocks.parts.items()
             for place in block.rooms]
    if "ground" in scene:
        sites += [(entry["name"], files.engine_name(entry["name"]), False) for entry in scene.get("locations", [])]
    return [_region(sim, name, site, room) for name, site, room in sites]


def _region(sim, name, site, room):
    """Sites of places and locations are boxes that begin just under the floor. Their middle is 1 m above it."""
    spot = sim.data.site(site)
    return Goal(name, spot.xpos-[0, 0, 1.], sim.model.site(site).size[:2].copy(),
                spot.xmat.reshape(3, 3)[:2, :2].copy(), room)


def _links(sim):
    """Elevators and escalators: which robots can ride them, from which places to which."""
    for path, block in sim.blocks.parts.items():
        spots = {place: _region(sim, place, f"{path}:{place}", False) for place in block.places()}
        stops = [spot for place, spot in spots.items() if place.startswith("landing_")]
        if stops:
            yield KINDS, stops, stops
        elif {"entry", "exit"} <= spots.keys():
            yield ("legs",), [spots["entry"]], [spots["exit"]]


class Ground:
    """Every surface with enough headroom, in cells of 5 cm. Doors and other moving parts do not count."""

    def __init__(self, sim, around, extra):
        self.low = around.min(axis=0)-MARGIN-extra
        self.shape = np.ceil((around.max(axis=0)+MARGIN+extra-self.low)/CELL).astype(int)
        cell, low, high = (np.concatenate(part) for part in zip(*self._columns(sim)))
        order = np.lexsort((low, cell))
        cell, low, high = cell[order], low[order], high[order]
        # Highest point so far within each cell. Gaps between solids are where something can stand.
        tall = np.maximum.accumulate(cell*1000.+high)-cell*1000.
        last = np.r_[cell[1:] != cell[:-1], True]
        room = np.where(last, np.inf, np.r_[low[1:], np.inf])-tall
        keep = room > HEADROOM
        self.cell, self.z = cell[keep], tall[keep]
        self.solid = cell, low, high

    def _columns(self, sim):
        """For every solid that stays where it is: the cells that it covers, with its lower and upper end there."""
        m, d = sim.model, sim.data
        root = m.body_rootid[m.geom_bodyid]
        robot = m.body_rootid[m.body(sim.robot.base).id]
        still = (m.body_weldid[m.geom_bodyid] == 0) | (m.body_dofnum[root] == 6)
        everywhere = np.arange(self.shape.prod())
        for i in np.flatnonzero(still & (root != robot) & ((m.geom_contype | m.geom_conaffinity) > 0)):
            if m.geom_type[i] == mj.mjtGeom.mjGEOM_PLANE:
                top = np.full(len(everywhere), d.geom_xpos[i, 2])
                yield everywhere, top-1., top
            elif (column := self._column(outer_points(m, d, i), m.geom_type[i])) is not None:
                yield column

    def _column(self, points, kind):
        first = np.maximum(np.floor((points[:, :2].min(axis=0)-self.low)/CELL-.5).astype(int), 0)
        end = np.minimum(np.ceil((points[:, :2].max(axis=0)-self.low)/CELL+.5).astype(int), self.shape)
        if (first >= end).any():
            return None
        normals, offsets = _faces(points, kind)
        u, v = (a.ravel() for a in np.meshgrid(*(np.arange(a, b) for a, b in zip(first, end)), indexing="ij"))
        x, y = self.low[0]+(u+.5)*CELL, self.low[1]+(v+.5)*CELL
        # Thin things must not slip between the middles of two cells.
        left = offsets+CELL/2*np.abs(normals[:, :2]).sum(axis=1)-np.outer(x, normals[:, 0])-np.outer(y, normals[:, 1])
        up, down = normals[:, 2] > 1e-6, normals[:, 2] < -1e-6
        high = np.min(left[:, up]/normals[up, 2], axis=1)
        low = np.max(left[:, down]/normals[down, 2], axis=1)
        inside = (left[:, ~up & ~down] >= 0).all(axis=1) & (low < high)
        high, low = np.minimum(high, points[:, 2].max()), np.maximum(low, points[:, 2].min())
        return (u*self.shape[1]+v)[inside], low[inside], high[inside]

    def points(self, nodes=slice(None)):
        u, v = np.divmod(self.cell[nodes], self.shape[1])
        return np.column_stack((self.low[0]+(u+.5)*CELL, self.low[1]+(v+.5)*CELL, self.z[nodes]))

    def _beside(self, du, dv, step):
        """For every surface the one in the next cell that is at most a step higher or lower, or -1."""
        u, v = np.divmod(self.cell, self.shape[1])
        there = (u+du)*self.shape[1]+v+dv
        keys = self.cell*1000.+self.z
        after = np.searchsorted(keys, there*1000.+self.z)
        best, far = np.full(len(keys), -1), np.full(len(keys), np.inf)
        for at in (after-1, after):
            at = np.clip(at, 0, len(keys)-1)
            away = np.where(self.cell[at] == there, np.abs(self.z[at]-self.z), np.inf)
            best, far = np.where(away < far, at, best), np.minimum(away, far)
        return np.where(far <= step, best, -1)

    def reach(self, start, links, step, radius):
        """Where the middle of a robot can be at all, and where it can get to from its start."""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components

        ways = [self._beside(du, dv, step) for du, dv in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        corners = [self._beside(du, dv, 2*step) for du, dv in ((1, 1), (1, -1), (-1, 1), (-1, -1))]
        free = np.ones(len(self.cell), bool)
        # Crossing and diagonal steps in turn grow an octagon, which is close to a circle.
        for i in range(round(radius/CELL)):
            near = ways+corners*(i % 2)
            free = free & np.all([np.where(way < 0, False, free[way]) for way in near], axis=0)
        pairs = [(np.flatnonzero(ok), way[ok]) for way in ways[::2]
                 for ok in [free & (way >= 0) & free[way]]]
        spots = self.points()
        rows, columns = (np.concatenate(part) for part in zip(*pairs))
        size = len(self.cell)
        _, group = connected_components(coo_matrix((np.ones(len(rows), bool), (rows, columns)), (size, size)), False)
        near = np.linalg.norm(spots-start, axis=1)+np.where(free, 0, np.inf)
        first = near.argmin()
        if near[first] > 1.5:
            return free, np.zeros(size, bool)
        links = [[np.unique(group[free & np.any([spot.holds(spots) for spot in side], axis=0)]) for side in link]
                 for link in links]
        there, before = {group[first]}, 0
        while len(there) > before:
            before = len(there)
            for entry, out in links:
                if there & set(entry):
                    there |= set(out)
        return free, free & np.isin(group, list(there))

    def covers(self, goal, free, reached):
        """A robot must get to at least half of the free floor, not only to a corner behind the door."""
        inside = goal.holds(self.points())
        return 2*(inside & reached).sum() > (inside & free).sum()

    def gap(self, goal, free, reached):
        """Where the way ends."""
        from scipy.spatial import cKDTree

        spots = self.points()
        inside = goal.holds(spots) & free & ~reached
        if not inside.any():
            return "It has no free floor that is wide enough for a robot"
        if not reached.any():
            return "The robot itself starts where it has no space to move"
        level = reached & (np.abs(spots[:, 2]-goal.at[2]) < .5)
        if not level.any():
            return "Nothing leads to that story. An elevator or stairs may be blocked"
        far, nearest = cKDTree(spots[level]).query(spots[inside])
        x, y, _ = (spots[inside][far.argmin()]+spots[level][nearest[far.argmin()]])/2
        return f"The way ends near [{x:.1f}, {y:.1f}]. Look for a missing door or for something that stands in the way"


def _faces(points, kind):
    """Outward normals and offsets of the faces of a convex shape."""
    if kind == mj.mjtGeom.mjGEOM_MESH:
        from scipy.spatial import ConvexHull, QhullError
        try:
            planes = ConvexHull(points).equations
            return planes[:, :3], -planes[:, 3]
        except QhullError:  # flat
            low, high = points.min(axis=0), points.max(axis=0)
            return np.vstack((np.eye(3), -np.eye(3))), np.r_[high, -low]
    # Corners of a box, in the order of `outer_points`
    middle = points.mean(axis=0)
    edges = np.array([points[0]-points[i] for i in (1, 2, 4)])
    lengths = np.maximum(np.linalg.norm(edges, axis=1), 1e-9)
    axes = edges/lengths[:, None]
    return np.vstack((axes, -axes)), np.r_[axes @ middle, -axes @ middle]+np.tile(lengths/2, 2)


def _draw(ground, goals, found, start, output):
    """One labeled picture per story, with what each kind of robot can reach."""
    heights = []
    for z in sorted({round(g.at[2], 2) for g in goals if g.room} or {0.}):
        if not heights or z-heights[-1] > 1.2:
            heights.append(z)
    paths = []
    for n, z in enumerate(heights, 1):
        here = [g for g in goals if abs(g.at[2]-z) < 1.2]
        path = output/f"story_{n}.png"
        _story(ground, here, found, start if abs(start[2]-z) < 1.2 else None, z, n).save(path)
        paths.append(path)
    return paths


def _story(ground, goals, found, start, z, number):
    from PIL import Image, ImageColor, ImageDraw
    from scipy.ndimage import binary_dilation

    spots = np.vstack([[g.at[:2]-np.abs(g.axes) @ g.half, g.at[:2]+np.abs(g.axes) @ g.half] for g in goals]
                      + ([[start[:2]]] if start is not None else []))
    low = np.maximum(((spots.min(axis=0)-1.5-ground.low)/CELL).astype(int), 0)
    high = np.minimum(((spots.max(axis=0)+1.5-ground.low)/CELL).astype(int), ground.shape)

    def grid(cells):
        out = np.zeros(ground.shape.prod(), bool)
        out[cells] = True
        return out.reshape(ground.shape)[low[0]:high[0], low[1]:high[1]]

    near = np.abs(ground.z-z) < 1.2
    cell, bottom, top = ground.solid
    floor = grid(ground.cell[near])
    colors = np.full((*floor.shape, 3), 255, np.uint8)
    colors[floor] = ImageColor.getrgb(COLORS["other"])
    rooms = np.any([g.holds(ground.points()) for g in goals], axis=0)
    colors[grid(ground.cell[rooms])] = ImageColor.getrgb(COLORS["none"])
    for kind in ("legs", "wheels"):
        # Show the whole width of the way, not only where the middle of the robot can be.
        wide = binary_dilation(grid(ground.cell[near & found[kind][1]]), iterations=round(1.2*KINDS[kind][1]/CELL))
        colors[wide & floor] = ImageColor.getrgb(COLORS[kind])
    colors[grid(cell[(bottom < z+1.1) & (top > z+1.)])] = ImageColor.getrgb(COLORS["wall"])
    scale = min(1400/floor.shape[0], 1000/floor.shape[1])
    size = tuple(round(v*scale) for v in floor.shape)
    image = Image.new("RGB", (max(size[0]+90, 1000), size[1]+150), "white")
    image.paste(Image.fromarray(colors.transpose(1, 0, 2)[::-1]).resize(size, Image.Resampling.NEAREST), (70, 70))
    pen = ImageDraw.Draw(image)

    def at(x, y):
        u, v = (np.array([x, y])-ground.low)/CELL-low
        return 70+u*scale, 70+size[1]-v*scale

    pen.text((70, 34), f"Story {number}", anchor="lm", fill="black", font_size=34)
    x = 220
    for key, text in (("wheels", "wheels and legs"), ("legs", "only legs"), ("none", "not reached"), ("wall", "solid")):
        pen.rectangle([x, 21, x+26, 47], fill=COLORS[key])
        pen.text((x+36, 35), text, anchor="lm", fill="black", font_size=25)
        x += 64+pen.textlength(text, font_size=25)
    for axis in (0, 1):
        first, last = ground.low[axis]+low[axis]*CELL, ground.low[axis]+high[axis]*CELL
        every = 2 if last-first < 30 else 5
        for v in range(every*int(np.ceil(first/every)), int(last)+1, every):
            spot = (at(v, 0)[0], 70+size[1]+10) if axis == 0 else (62, at(0, v)[1])
            pen.text(spot, str(v), anchor="mt" if axis == 0 else "rm", fill="#555555", font_size=24)
    pen.text((70+size[0]/2, 70+size[1]+42), "meters", anchor="mt", fill="#555555", font_size=24)
    for goal in goals:
        pen.text(at(*goal.at[:2]), goal.name.split(":")[-1], anchor="mm", fill="black", font_size=30,
                 stroke_width=3, stroke_fill="white")
    if start is not None:
        u, v = at(*start[:2])
        pen.ellipse([u-9, v-9, u+9, v+9], fill="#20614f", outline="white", width=2)
        pen.text((u+14, v), "start", anchor="lm", fill="black", font_size=28, stroke_width=3, stroke_fill="white")
    return image
