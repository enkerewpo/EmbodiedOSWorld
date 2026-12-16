from embodiedosworld.blocks import Block
from embodiedosworld.blocks.floors import HALF, OUTSIDE, SIDES, SKIN, Plan, well
from embodiedosworld.blocks.shapes import pipe, porch, texture, trim

OUT = HALF+SKIN
FINISHES = {"wood": "parquet", "tile": "floor_tile", "paving": "pavers", "terrazzo": "terrazzo",
            "concrete": "cast", "carpet": "rug"}
TURNS = {"south": 0, "east": 90, "north": 180, "west": -90}  # so that the front of a thing looks outward
PARAPET = .45


def spans(lo, hi, taken):
    """What is left of lo..hi without the taken spans."""
    out = []
    for a, b in sorted(taken):
        if a > lo:
            out.append((lo, min(a, hi)))
        lo = max(lo, b)
    return [(a, b) for a, b in [*out, (lo, hi)] if b-a > 1e-6]


class Building(Block):
    """Building described by the rooms and doors of every story. Walls, stairs, elevators and the way in are made."""
    floors = [{
        "rooms": {"lobby": {"x": [-5, 2], "y": [-4, 4], "floor": "terrazzo", "windows": ["south", "west"]},
                  "office": {"x": [2, 6], "y": [-4, 4], "windows": ["south", "east"]}},
        "doors": [{"from": "outside", "to": "lobby", "kind": "automatic_door", "side": "south"},
                  {"from": "lobby", "to": "office", "kind": "hinged_door"}]}]
    story = 3.4  # from floor to floor
    rise = 0.  # height of the ground floor above the street, with steps and a ramp at every outside door
    elevators = []  # such as {"at": [x, y], "turn": 0}. They join all stories, as the stairs do.
    stairs = []
    escalators = []  # each joins two stories
    facade = "brick"  # or "plaster", "concrete"

    def __init__(self, **options):
        super().__init__(**options)
        plan = self._plan = Plan(self.floors, self.story, self.rise, self.elevators, self.stairs,
                                 self.escalators)
        if self.facade not in ("brick", "plaster", "concrete"):
            plan.say(f"facade: unknown '{self.facade}'. Use brick, plaster or concrete")
        if plan.problems:
            raise ValueError("\n".join(plan.problems))

    @property
    def size(self):
        rects = [r.grown(OUT+.09) for rooms in self._plan.rooms for r in rooms.values()]
        rects += [p.grown(.05) for p in self._plan.porches.values()]
        rects += [p.grown(.02) for p in self._plan.canopies.values()]
        wide, deep = (2*max(abs(v) for r in rects for v in getattr(r, axis)) for axis in "xy")
        return wide, deep, self.rise+len(self.floors)*self.story+(1.2 if self.elevators else PARAPET+.12)

    @property
    def rooms(self):
        return [name for rooms in self._plan.rooms for name in rooms]

    def places(self):
        return {name: (*r.center, self.rise+n*self.story+self._plan.heights[name], *(v-2*HALF for v in r.sides))
                for n, rooms in enumerate(self._plan.rooms) for name, r in rooms.items()}

    def build(self, a):
        for name, path, tile, tint in (
            ("floor_tile", "large_floor_tiles_02", 2.2, (1.35, 1.36, 1.34)),
            ("brick", "red_brick_03", 1.12, (1., .91, .83)),
            ("basalt", "granite_tile", 1.65, (.74, .77, .78)),
            ("cast", "concrete_wall_008", 2.5, (1., .99, .94)),
            ("pavers", "large_floor_tiles_02", 2.2, (1., .95, .87)),
            ("terrazzo", "terrazzo_tiles", 2.35, (.71, .93, 1.)),
        ):
            texture(a, self.files, name, path, tile, tint)
        a.finish("bronze", (.16, .103, .058), .34, .64)
        a.finish("alloy", (.065, .077, .077), .32, .55)
        a.finish("plaster", (.74, .70, .62), .88)
        self._skin = {"concrete": "cast"}.get(self.facade, self.facade)
        a = a.turned((0, 0, self.rise), 0)
        for level in range(len(self.floors)+1):
            self._slab(a, level)
        for level, walls in enumerate(self._plan.walls):
            for wall in walls:
                self._wall(a, level, wall)
            for rect in self._plan.rooms[level].values():
                self._lamps(a, level, rect)
        for shaft in self._plan.shafts:
            here = a.turned((*shaft.at, 0), shaft.turn)
            low, top = shaft.levels[0]*self.story, shaft.stories[-1]*self.story
            if shaft.kind == "elevator":
                here.block("elevator", (0, 0), name=shaft.name, floors=shaft.stories[-1], stories=list(shaft.stories),
                           story=self.story, **shaft.options)
                if self._plan.room_at(shaft.stories[-1], shaft.at) == OUTSIDE:
                    here.box("alloy", (0, 0, top+.51), (2.2, 2.2, 1.02))
            elif shaft.kind == "stairs":
                for level in shaft.levels[:-1]:
                    self._flights(here, shaft, level)
            else:
                here.block("escalator", (0, 0, low), name=shaft.name, rise=self.story, **shaft.options)
                wide, start, end = shaft.size[0]/2, 2.4-shaft.size[1]/2, shaft.size[1]/2-1
                for one, two in (((-wide, start), (-wide, end)), ((wide, start), (wide, end)),
                                 ((-wide, start), (wide, start))):
                    self._rail(here, one, two, low+self.story)

    # Floors

    def _slab(self, a, level):
        """Ceiling of the story below, floor of this one and, where nothing is above, the roof."""
        z, plan = level*self.story, self._plan
        below = list(plan.rooms[level-1].values()) if level else []
        above = list(plan.rooms[level].items()) if level < len(self.floors) else []
        shafts = [(hole.x, hole.y) for s in plan.shafts if (hole := s.hole(level))]
        # The car of an elevator is the floor of its lowest stop.
        cars = [(s.rect.x, s.rect.y) for s in plan.shafts if s.kind == "elevator" and s.levels[0] == level]
        for rect in below:
            a.wall("ceiling", rect.x, rect.y, (z-.28, z-.25), shafts)
            a.wall("concrete", rect.x, rect.y, (z-.25, z-.03), shafts)
            a.wall("cast", rect.x, rect.y, (z-.03, z), shafts+[(r.x, r.y) for _, r in above])
        for name, rect in above:
            top = z+plan.heights[name]
            if level:
                a.wall("concrete", rect.x, rect.y, (z-.25, z-.03), shafts+[(r.x, r.y) for r in below])
            low = z-.03 if level else -self.rise
            if top-.06 > low:
                a.box("concrete" if level else "basalt", (*rect.center, (low+top-.06)/2), (*rect.sides, top-.06-low))
            a.wall(FINISHES[plan.looks[name]["floor"]], rect.x, rect.y,
                   (top-.03 if level and top == z else top-.06, top+.002), shafts+cars)

    def _lamps(self, a, level, rect):
        z = (level+1)*self.story-.28
        (x0, x1), (y0, y1) = rect.x, rect.y
        nx, ny = max(1, round((x1-x0)/3)), max(1, round((y1-y0)/3))
        for i in range(nx):
            for j in range(ny):
                x, y = x0+(i+.5)*(x1-x0)/nx, y0+(j+.5)*(y1-y0)/ny
                if any(level in s.levels and s.rect.grown(.2).holds(type(rect)((x, x), (y, y)))
                       for s in self._plan.shafts):
                    continue
                dims = (1.2, .14) if x1-x0 >= y1-y0 else (.14, 1.2)
                trim(a, "iron", (x, y, z-.02), (*dims, .04))
                trim(a, "lit_white", (x, y, z-.042), (*(d-.03 for d in dims), .008))
                a._lamp((x, y, z-.047), tuple(d-.03 for d in dims), lumens=1800, kelvin=4000)

    # Walls

    def _wall(self, a, level, wall):
        """One straight wall in a frame whose x axis points across it: outward, or to the larger coordinate."""
        side = wall.side or ("north" if wall.axis == 0 else "east")
        here = a.turned((*wall.point(0), level*self.story), {"south": -90, "east": 0, "north": 90, "west": 180}[side])
        sign = 1 if side in ("south", "east") else -1

        def along(lo, hi):
            return tuple(sorted((sign*lo, sign*hi)))

        heights = [self._plan.heights[name] for name in (wall.low, wall.high) if name != OUTSIDE]
        z0, z1 = min(0., *heights), self.story-.28
        whole = [(o.lo, o.hi) for o in wall.openings if o.whole]
        holes = [(along(o.lo, o.hi), (o.base, o.base+o.height)) for o in wall.openings if not o.whole]
        # A wall along x closes the corners, unless the next one goes on in the same line.
        ends = {end for w in self._plan.walls[level] if w is not wall and (w.axis, w.at) == (0, wall.at)
                for end in (w.lo, w.hi)}
        before, after = ((HALF-.001)*(wall.axis == 0 and end not in ends) for end in (wall.lo, wall.hi))
        panes = self._bays(level, wall) if wall.side else []
        sill, head = self._heights(max(heights))
        glass = [(along(*bay), (sill, head)) for bay in panes]
        for lo, hi in spans(wall.lo, wall.hi, whole):
            over = before*(lo == wall.lo), after*(hi == wall.hi)
            lo, hi = lo-over[0], hi+over[1]
            here.wall("lime", (-HALF, 0 if wall.side else HALF), along(lo, hi), (z0, z1), holes+glass)
            for lo, hi in spans(lo+over[0], hi-over[1], [(o.lo, o.hi) for o in wall.openings]):
                for face in (-1,) if wall.side else (-1, 1):
                    trim(here, "trim", (face*(HALF+.009), sum(along(lo, hi))/2, heights[face > 0]+.055), (.018, hi-lo, .11))
        if wall.side:
            self._facade(here, level, wall, along, holes, glass)
            for bay in glass:
                self._window(here, *bay)
        for opening in wall.openings:
            if not opening.whole:
                self._door(a, level, wall, opening)

    def _heights(self, floor):
        return floor+.85, min(floor+2.5, self.story-.55)

    def _bays(self, level, wall):
        """Places for windows between the doors, if the room asks for them on this side."""
        room = wall.low if wall.high == OUTSIDE else wall.high
        if wall.side not in self._plan.looks[room]["windows"]:
            return []
        taken = [(o.lo-.25, o.hi+.25) for o in wall.openings]
        sign = SIDES[wall.side][1]
        near = wall.rect(wall.lo, wall.hi, *sorted((-sign*.6, 0)))
        for shaft in self._plan.shafts:
            if level in shaft.levels and shaft.rect.meets(near):
                taken.append(shaft.rect.x if wall.axis == 0 else shaft.rect.y)
        out = []
        for lo, hi in spans(wall.lo+.2, wall.hi-.2, taken):
            count = max(1, round((hi-lo)/2.5))
            pitch = (hi-lo)/count
            wide = min(1.9, pitch-.4)
            if wide > .6:
                out += [(lo+pitch*(i+.5)-wide/2, lo+pitch*(i+.5)+wide/2) for i in range(count)]
        return out

    def _facade(self, here, level, wall, along, holes, glass):
        lo, hi = (end+way*self._corner(level, wall, end, way) for end, way in ((wall.lo, -1), (wall.hi, 1)))
        skin, base = (0, OUT), .14 if level == 0 else 0.
        if level == 0:
            here.wall("basalt", (0, OUT+.012), along(lo, hi), (-self.rise, base), holes)
        elif not self._covered(level-1, wall, (lo+hi)/2, outer=True):
            base = -.28
        here.wall(self._skin, skin, along(lo, hi), (base, self.story), holes+glass)
        if level:
            trim(here, "cast", (OUT+.01, sum(along(lo, hi))/2, 0), (.05, hi-lo, .13))
        # A parapet stands where no wall goes on and no room lies above.
        cuts = sorted({lo, hi, *(v for r in self._above(level) for v in (r.x if wall.axis == 0 else r.y)
                                 if lo < v < hi)})
        for u0, u1 in zip(cuts, cuts[1:]):
            if level+1 == len(self.floors) or not self._covered(level+1, wall, (u0+u1)/2, outer=False):
                middle = sum(along(u0, u1))/2
                # 4 mm behind the facade, because the corner of a higher story may begin in the same place.
                here.box(self._skin, (OUT/2-.032, middle, self.story+PARAPET/2), (OUT+.056, u1-u0, PARAPET))
                trim(here, "iron", (OUT/2-.03, middle, self.story+PARAPET+.025), (OUT+.16, u1-u0, .05))

    def _above(self, level):
        return self._plan.rooms[level+1].values() if level+1 < len(self.floors) else ()

    def _covered(self, level, wall, along, outer):
        """Whether the story has a room behind this spot of the wall and, if `outer`, its own facade there."""
        sign = SIDES[wall.side][1]
        inside = self._plan.room_at(level, wall.point(along, -.01*sign)) != OUTSIDE
        return inside and not (outer and self._plan.room_at(level, wall.point(along, .01*sign)) != OUTSIDE)

    def _corner(self, level, wall, end, way):
        """How much longer the facade is than the wall. One of the two walls at a corner fills it."""
        sign = SIDES[wall.side][1]
        inner, outer = (self._plan.room_at(level, wall.point(end+.01*way, off*sign)) != OUTSIDE for off in (-.01, .01))
        if not inner and not outer and wall.axis == 0:
            return OUT
        return -OUT if inner and outer and wall.axis == 1 else 0.

    def _window(self, here, y, z):
        (y0, y1), (z0, z1) = y, z
        mid, wide, tall = (y0+y1)/2, y1-y0, z1-z0
        here.box("pane", (.03, mid, (z0+z1)/2), (.014, wide, tall))
        for v in (y0+.025, y1-.025, *([mid] if wide > 1.2 else [])):
            trim(here, "iron", (.03, v, (z0+z1)/2), (.09, .05, tall))
        for v in (z0+.025, z1-.025, z1-.5):
            trim(here, "iron", (.03, mid, v), (.085, wide, .05))
        trim(here, "cast", (OUT-.02, mid, z0-.02), (.17, wide+.1, .06))
        trim(here, "oak", (-HALF-.04, mid, z0-.012), (.17, wide+.06, .03))

    # Doors

    def _door(self, a, level, wall, o):
        """The front of every door looks to where people come from."""
        side = wall.side
        if side is None:
            low = o.start == wall.low
            side = ("south" if low else "north") if wall.axis == 0 else ("west" if low else "east")
        middle, wide = (o.lo+o.hi)/2, o.hi-o.lo
        here = a.turned((*wall.point(middle), level*self.story+o.base), TURNS[side])
        outer = wall.side is not None
        if o.kind == "open":
            deep, off = (OUT+HALF+.03, -SKIN/2) if outer else (2*HALF+.03, 0)
            for x in (-1, 1):
                here.box("oak", (x*(wide/2-.025), off, o.height/2), (.05, deep, o.height))
            here.box("oak", (0, off, o.height-.025), (wide, deep, .05))
        elif o.kind == "hinged_door":
            # It swings toward its own front, so it stands the other way round.
            here.block("hinged_door", (0, 0), turn=180, name=o.name, width=wide-.12)
        else:
            here.block(o.kind, (0, -.05 if outer else 0), name=o.name, **(dict(badge=True) if o.badge else {}))
        if outer:
            self._entrance(here, o, wide)
        if o.drop:
            self._way_down(a, level, wall, o)

    def _way_down(self, a, level, wall, o):
        """Landing, steps and ramp on the lower side of a door."""
        sign = self._plan.way_down(wall, o)
        side = next(name for name, way in SIDES.items() if way == (wall.axis, sign))
        off = OUT if wall.side else HALF
        here = a.turned((*wall.point((o.lo+o.hi)/2, sign*off), level*self.story+o.base), TURNS[side])
        half = self._plan.porch(wall, o)[0]
        if wall.side or o.ramp:
            way = 0 if o.ramp is None else 1 if (o.ramp in ("east", "north")) == (side in ("south", "east")) else -1
            porch(here, o.drop, half=half, width=2*half-.1, start=half+.3, side=way, name=o.name+"_")
        else:
            steps = -int(-o.drop//.17)
            here.block("stairs", (0, -steps*.16, -o.drop), name=o.name+"_steps", rise=o.drop, width=2*half, going=.32,
                       rails=False, finish="pavers")

    def _entrance(self, here, o, wide):
        top = o.height+.16
        here.box("bronze", (0, -OUT-.6, top), (wide+.7, 1.2, .12))
        trim(here, "oak", (0, -OUT-.6, top-.066), (wide+.6, 1.1, .016))
        for x in (-wide/4, wide/4):
            pipe(here, "lit_white", (x, -OUT-.6, top-.085), (x, -OUT-.6, top-.072), .06)
        for x in (-1, 1):
            trim(here, "iron", (x*(wide/2+.2), -OUT-.03, 1.75), (.10, .07, .42))
            trim(here, "lit_white", (x*(wide/2+.2), -OUT-.07, 1.75), (.05, .02, .34))
        trim(here, "rubber", (0, .75, .006), (min(wide, 1.8), 1., .009))

    # Stairs

    def _flights(self, a, shaft, level):
        """Two flights with a landing in between. People start at the front on the right and arrive on the left."""
        steps, (wide, deep) = well(self.story)
        half, z, front = self.story/2, level*self.story, -deep/2
        run, lane = steps*.28, wide/2-.06
        for x, turn, low in ((wide/2-lane/2, 0, 0.), (-wide/2+lane/2, 180, half)):
            a.block("stairs", (x, front+run/2, z+low), turn=turn, name=f"{shaft.name}_{level+1}{'ab'[low > 0]}",
                    rise=half, width=lane-.06, going=.28, riser=half/steps+1e-8)
        a.box("concrete", (0, deep/2-.575, z+half-.08), (wide, 1.15, .16))
        top = z+self.story
        self._rail(a, (-wide/2, front), (-wide/2, deep/2), top)
        self._rail(a, (wide/2, front), (wide/2, deep/2), top)
        self._rail(a, (-wide/2, deep/2), (wide/2, deep/2), top)
        if level+2 == shaft.stories[-1]:
            self._rail(a, (.04, front), (wide/2, front), top)

    def _rail(self, a, start, end, z):
        count = max(1, round(max(abs(e-s) for s, e in zip(start, end))/1.1))
        for i in range(count+1):
            x, y = (s+(e-s)*i/count for s, e in zip(start, end))
            a.rod("alloy", (x, y, z), (x, y, z+1.), .018)
        for high in (.15, .55, 1.):
            a.rod("oak" if high == 1. else "alloy", (*start, z+high), (*end, z+high), .025 if high == 1. else .012)
