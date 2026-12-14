"""Buildings described as text: the rooms and doors of every story, and the elevators and stairs that join them.

This file reads a description, says what is wrong with it and works out where walls, openings and shafts are. The
block `building` turns that into shapes. docs/author.md explains the format.
"""
from dataclasses import dataclass, field
from itertools import combinations

import numpy as np

OUTSIDE = "outside"
SHAFT_OPTIONS = {"elevator": ("start", "hold", "low_panel"), "stairs": (), "escalator": ("up", "speed")}
HALF, SKIN = .07, .12  # half an inner wall, and the facade on the outside of an outer one
WELL, LANDING = 2.35, 1.15  # width of a flight up beside a flight up the rest, and depth of the landing between them
SHAFT = 1.05  # half the side of an elevator shaft
PORCH = 1.7  # depth of the landing in front of an outside door
FLOORS = ("wood", "tile", "paving", "terrazzo", "concrete", "carpet")
# Passage and height of the hole that each kind of door needs. An `open` one may also take up the whole wall.
DOORS = {"open": (1.2, 2.2), "hinged_door": (1.06, 2.23), "sliding_door": (2.1, 2.305), "automatic_door": (3.2, 2.57)}
# Which way the outside lies: axis of the wall, side of the line.
SIDES = {"south": (0, -1), "north": (0, 1), "west": (1, -1), "east": (1, 1)}


@dataclass(frozen=True)
class Rect:
    x: tuple
    y: tuple

    @property
    def center(self):
        return sum(self.x)/2, sum(self.y)/2

    @property
    def sides(self):
        return self.x[1]-self.x[0], self.y[1]-self.y[0]

    def overlap(self, other):
        """Width and depth of the area that both cover. Negative if there is a distance between them."""
        return tuple(min(a[1], b[1])-max(a[0], b[0]) for a, b in ((self.x, other.x), (self.y, other.y)))

    def meets(self, other, slack=1e-6):
        return min(self.overlap(other)) > slack

    def holds(self, other, slack=1e-6):
        return all(a[0]-slack <= b[0] and b[1] <= a[1]+slack for a, b in ((self.x, other.x), (self.y, other.y)))

    def grown(self, by):
        return Rect((self.x[0]-by, self.x[1]+by), (self.y[0]-by, self.y[1]+by))


@dataclass(frozen=True)
class Opening:
    """A door, or just a hole, from `lo` to `hi` along a wall."""
    kind: str
    lo: float
    hi: float
    height: float
    start: str
    end: str
    name: str
    whole: bool = False
    ramp: str | None = None
    badge: bool = False
    base: float = 0.  # height of the threshold above the floor of the story
    drop: float = 0.  # how much lower the room or the street on the other side is


@dataclass
class Wall:
    """Straight wall between two rooms, or between a room and the outside. Axis 0 runs along x."""
    axis: int
    at: float
    lo: float
    hi: float
    low: str   # what lies on the side of smaller coordinates
    high: str
    openings: list = field(default_factory=list)

    @property
    def side(self):
        """Which way the outside lies, or None for an inner wall."""
        if OUTSIDE not in (self.low, self.high):
            return None
        return next(name for name, way in SIDES.items() if way == (self.axis, 1 if self.high == OUTSIDE else -1))

    def point(self, along, off=0.):
        return (along, self.at+off) if self.axis == 0 else (self.at+off, along)

    def rect(self, lo, hi, low, high):
        """Area beside the wall, from `low` to `high` meters off its middle."""
        span, off = (lo, hi), (self.at+low, self.at+high)
        return Rect(span, off) if self.axis == 0 else Rect(off, span)


@dataclass
class Shaft:
    """An elevator, a staircase or an escalator, in the same place on every story that it joins."""
    kind: str
    name: str
    at: tuple
    turn: int
    size: tuple
    stories: tuple  # where it stops, from 1
    options: dict

    @property
    def levels(self):
        """All stories that it takes space on, from 0, also those that an elevator passes."""
        return range(self.stories[0]-1, self.stories[-1])

    def area(self, y0, y1):
        """Part of the area under it. y runs from its front to its back."""
        (x, y), half, quarter = self.at, self.size[0]/2, self.turn % 360//90
        lo, hi = ((y0, y1), (-y1, -y0), (-y1, -y0), (y0, y1))[quarter]
        return (Rect((x-half, x+half), (y+lo, y+hi)) if quarter % 2 == 0 else Rect((x+lo, x+hi), (y-half, y+half)))

    @property
    def rect(self):
        return self.area(-self.size[1]/2, self.size[1]/2)

    def hole(self, level):
        """What it cuts out of the floor of a story, if anything."""
        if not self.levels[0] < level <= self.levels[-1]:
            return None
        # People on an escalator pass below the floor until they are high enough.
        return self.area(1.4-self.size[1]/2+1, self.size[1]/2-1) if self.kind == "escalator" else self.rect

    def ways_in(self, level):
        """Where people get in or out on a story: 1 m in front of the middle of that side, with its name."""
        if level+1 not in self.stories:
            return []
        back = self.kind == "escalator" and level == self.levels[-1]
        quarter = (self.turn % 360//90+2*back) % 4
        (x, y), far = ((0, -1), (1, 0), (0, 1), (-1, 0))[quarter], self.size[1]/2+1
        return [((self.at[0]+x*far, self.at[1]+y*far), ("south", "east", "north", "west")[quarter])]


def well(story):
    """Steps of one flight, and width and depth of a staircase with two flights for a story of this height."""
    steps = -int(-(story/2)//.17)
    return steps, (WELL, steps*.28+LANDING)


def moving_stairs(story):
    """Width and length of an escalator at 30 degrees, with the plates at both ends."""
    return 1.4, story/np.tan(np.pi/6)+2


def _number(value):
    return type(value) in (int, float) and np.isfinite(value)


def _pair(value):
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(map(_number, value))


def _list(names):
    names = list(map(str, names))
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


class Plan:
    """What a description says, with `problems` in plain words. `walls` are only complete if there are none."""

    def __init__(self, floors, story, rise, elevators=(), stairs=(), escalators=()):
        self.story, self.rise = story, rise if _number(rise) else 0.
        self.problems, self.rooms, self.walls, self.shafts = [], [], [], []
        self.looks, self.heights, self.porches, self.canopies = {}, {OUTSIDE: -self.rise}, {}, {}
        doors = self._read(floors, dict(elevator=elevators, stairs=stairs, escalator=escalators))
        if self.problems:
            return
        self._check_rooms()
        if self.problems:
            return
        self.walls = [self._find_walls(rooms) for rooms in self.rooms]
        for level, entries in enumerate(doors):
            for i, entry in enumerate(entries):
                self._hang(level, i, entry)
        self._check_shafts()
        self._check_openings()
        if not self.problems:
            self._check_ways()

    def say(self, problem):
        self.problems.append(problem)

    # Reading

    def _keys(self, where, entry, allowed, needed):
        if not isinstance(entry, dict):
            self.say(f"{where}: give {{{', '.join(allowed)}}}")
            return False
        for key in sorted(entry.keys()-set(allowed)):
            self.say(f"{where}: unknown key '{key}'. Use {', '.join(allowed)}")
        missing = [key for key in needed if key not in entry]
        if missing:
            self.say(f"{where}: missing {', '.join(missing)}")
        return not missing

    def _read(self, floors, shafts):
        if not _number(self.story) or not 2.6 <= self.story <= 8:
            self.say("story: give the height from floor to floor, 2.6 to 8 m")
        if not 0 <= self.rise <= 1.2:
            self.say("rise: give the height of the ground floor above the street, 0 to 1.2 m")
        if not isinstance(floors, (list, tuple)) or not floors:
            self.say("floors: give a list with one entry for every story, the ground floor first")
            return []
        doors, taken = [], {OUTSIDE: None}
        for n, floor in enumerate(floors, 1):
            rooms = {}
            if self._keys(f"floors[{n-1}]", floor, ("rooms", "doors"), ("rooms",)):
                if not isinstance(floor["rooms"], dict) or not floor["rooms"]:
                    self.say(f"floors[{n-1}]: rooms is an object from the name of a room to its x and y")
                else:
                    rooms = {name: rect for name, room in floor["rooms"].items()
                             if (rect := self._read_room(n, name, room, taken))}
            self.rooms.append(rooms)
            entries = floor.get("doors", []) if isinstance(floor, dict) else []
            if not isinstance(entries, (list, tuple)):
                self.say(f"floors[{n-1}]: doors is a list")
                entries = []
            doors.append(entries)
        for kind, entries in shafts.items():
            self._read_shafts(kind, entries, ("at", "turn", "stories", *SHAFT_OPTIONS[kind]))
        return doors

    def _read_room(self, n, name, room, taken):
        where = f"room {name}"
        if not name.replace("_", "").isalnum() or name != name.lower():
            self.say(f"{where}: write names in lower case letters, digits and _")
        if name in taken:
            self.say(f"{where}: the name is taken" + (f" on story {taken[name]}" if taken[name] else "")
                     + ". Every room needs a name of its own, such as hall_2")
        taken[name] = n
        if not self._keys(where, room, ("x", "y", "floor", "windows", "rise"), ("x", "y")):
            return None
        rise = room.get("rise", 0.)
        lowest = -self.rise if n == 1 and self.rise else 0.
        highest = min(1., self.story-2.6) if _number(self.story) else 1.
        if not _number(rise) or not lowest-1e-9 <= rise <= highest+1e-9:
            self.say(f"{where}: 'rise' is how much higher its floor is than the story, from {lowest:.2f} to "
                     f"{highest:.2f} m here")
            rise = 0.
        self.heights[name] = float(rise)
        fine = True
        for axis in "xy":
            if not _pair(room[axis]) or not room[axis][1]-room[axis][0] >= .9:
                self.say(f"{where}: '{axis}' is [low, high] in meters and at least 0.9 m long")
                fine = False
        if room.get("floor", "wood") not in FLOORS:
            self.say(f"{where}: unknown floor '{room['floor']}'. Use {', '.join(FLOORS)}")
        windows = room.get("windows", [])
        if not isinstance(windows, (list, tuple)) or set(windows)-set(SIDES):
            self.say(f"{where}: windows is a list of outside walls, out of {', '.join(SIDES)}")
            windows = []
        self.looks[name] = dict(floor=room.get("floor", "wood"), windows=tuple(windows))
        return Rect(tuple(map(float, room["x"])), tuple(map(float, room["y"]))) if fine else None

    def _read_shafts(self, kind, entries, allowed):
        if not isinstance(entries, (list, tuple)):
            return self.say(f"{kind}: give a list such as [{{\"at\": [x, y], \"turn\": 0}}]")
        for i, entry in enumerate(entries):
            name = kind if not i else f"{kind}_{i+1}"
            if not self._keys(name, entry, allowed, ("at",)):
                continue
            if not _pair(entry["at"]):
                self.say(f"{name}: 'at' is [x, y], the middle of it in the meters of the rooms")
            elif entry.get("turn", 0) not in (0, 90, 180, 270, -90, -180):
                self.say(f"{name}: 'turn' is 0, 90, 180 or 270. At 0 people get in from the south")
            elif len(self.rooms) == 1:
                self.say(f"{name}: the building has only one story, so there is nowhere to go")
            elif stories := self._stories(kind, name, entry):
                size = (2*SHAFT, 2*SHAFT) if kind == "elevator" else (
                    well(self.story)[1] if kind == "stairs" else moving_stairs(self.story))
                options = {k: v for k, v in entry.items() if k in SHAFT_OPTIONS[kind]}
                if kind == "elevator":
                    options.setdefault("start", stories[0])
                self.shafts.append(Shaft(kind, name, tuple(map(float, entry["at"])), entry.get("turn", 0), size,
                                         stories, options))

    def _stories(self, kind, name, entry):
        """The stories that an elevator, stairs or an escalator joins, or None if they make no sense."""
        count = len(self.rooms)
        stories = entry.get("stories", list(range(1, count+1)))
        if (not isinstance(stories, (list, tuple)) or len(stories) < 2 or len(set(map(str, stories))) < len(stories)
                or any(type(n) is not int or not 1 <= n <= count for n in stories)):
            return self.say(f"{name}: 'stories' lists two or more stories from 1 to {count}, such as [1, 2]")
        stories = tuple(sorted(stories))
        if kind == "escalator" and (len(stories) > 2 or stories[1] != stories[0]+1):
            return self.say(f"{name}: an escalator joins two stories, one above the other, such as \"stories\": [1, 2]. "
                            "Add another one for the next")
        if kind == "stairs" and stories[-1]-stories[0] >= len(stories):
            return self.say(f"{name}: stairs reach every story on their way. Use "
                            f"\"stories\": {list(range(stories[0], stories[-1]+1))}")
        if entry.get("start", stories[0]) not in stories:
            return self.say(f"{name}: 'start' is one of its stories, {_list(stories)}")
        if type(entry.get("up", True)) is not bool:
            return self.say(f"{name}: 'up' is true or false")
        return stories

    # Rooms and walls

    def _check_rooms(self):
        for n, rooms in enumerate(self.rooms, 1):
            for (a, one), (b, two) in combinations(rooms.items(), 2):
                over = one.overlap(two)
                if min(over) > 1e-6:
                    self.say(f"rooms {a} and {b} overlap by {over[0]:.2f} by {over[1]:.2f} m on story {n}. "
                             "Let them share a wall")
                elif max(over) > .3 and 1e-6 < -min(over) < .6:
                    self.say(f"there is a gap of {-min(over):.2f} m between {a} and {b} on story {n}. Walls need no room "
                             "of their own, so give both rooms the same coordinate there")

    def _room_at(self, rooms, point):
        return next((name for name, r in rooms.items() if r.x[0] < point[0] < r.x[1] and r.y[0] < point[1] < r.y[1]),
                    OUTSIDE)

    def room_at(self, level, point):
        return self._room_at(self.rooms[level], point) if 0 <= level < len(self.rooms) else OUTSIDE

    def _find_walls(self, rooms):
        walls = []
        for axis in (0, 1):
            along, across = ("x", "y") if axis == 0 else ("y", "x")
            lines = sorted({round(v, 6) for r in rooms.values() for v in getattr(r, across)})
            cuts = sorted({round(v, 6) for r in rooms.values() for v in getattr(r, along)})
            for at in lines:
                last = None
                for lo, hi in zip(cuts, cuts[1:]):
                    probe = Wall(axis, at, lo, hi, "", "")
                    low, high = (self._room_at(rooms, probe.point((lo+hi)/2, off)) for off in (-1e-3, 1e-3))
                    if low == high:
                        last = None
                    elif last and (last.low, last.high) == (low, high):
                        last.hi = hi
                    else:
                        last = Wall(axis, at, lo, hi, low, high)
                        walls.append(last)
        return walls

    # Doors

    def _hang(self, level, i, entry):
        """Find the wall of one door and cut the opening."""
        where = f"floors[{level}] doors[{i}]"
        if not self._keys(where, entry, ("from", "to", "kind", "width", "at", "side", "ramp", "badge"),
                          ("from", "to")):
            return
        start, end, kind = entry["from"], entry["to"], entry.get("kind", "open")
        where = f"door from {start} to {end}"
        if not self._makes_sense(where, level, start, end, kind):
            return
        wall = self._wall_for(where, level, entry, start, end)
        size = wall and self._door_size(where, entry, kind, wall)
        if not size:
            return
        width, height, whole = size
        middle = entry.get("at", (wall.lo+wall.hi)/2)
        if not _number(middle):
            return self.say(f"{where}: 'at' is one number, the {'xy'[wall.axis]} of its middle")
        edge = 0 if whole else .12
        if middle-width/2 < wall.lo+edge-1e-6 or middle+width/2 > wall.hi-edge+1e-6:
            return self.say(f"{where}: the {kind} is {width:.2f} m wide and does not fit at {'xy'[wall.axis]} = "
                            f"{middle:.2f}. The wall runs from {wall.lo:.2f} to {wall.hi:.2f}")
        if entry.get("badge") and kind != "automatic_door":
            return self.say(f"{where}: only an automatic_door can ask for a 'badge'")
        low, base = sorted((self.heights[start], self.heights[end]))
        if wall.side is None and base > low and (kind != "open" or whole):
            return self.say(f"{where}: one floor is {base-low:.2f} m higher. Use an open door with a 'width', then steps "
                            "and a ramp are made")
        if base+height > self.story-.35 and not whole:
            return self.say(f"{where}: the {kind} is {height:.2f} m high and begins {base:.2f} m above the story, which "
                            f"is too much for a story of {self.story} m")
        ramp = self._ramp(where, entry, wall, middle) if base > low else None
        name = self._free_name(f"{end if end != OUTSIDE else start}_door")
        wall.openings.append(Opening(kind, middle-width/2, middle+width/2, height, start, end, name, whole, ramp,
                                     bool(entry.get("badge")), base, base-low))

    def _free_name(self, name):
        taken, n, free = {o.name for walls in self.walls for w in walls for o in w.openings}, 2, name
        while free in taken:
            free, n = f"{name}_{n}", n+1
        return free

    def _makes_sense(self, where, level, start, end, kind):
        before = len(self.problems)
        unknown = [r for r in (start, end) if r != OUTSIDE and r not in self.rooms[level]]
        elsewhere = [f"{r} is on story {n}" for r in unknown for n, rooms in enumerate(self.rooms, 1) if r in rooms]
        if unknown:
            self.say(f"{where}: story {level+1} has no room {' or '.join(map(str, unknown))}. "
                     + (f"{elsewhere[0]}, and only elevators and stairs join stories" if elsewhere
                        else f"Its rooms are {', '.join(self.rooms[level])}"))
        elif start == end:
            self.say(f"{where}: a door joins two different rooms")
        elif OUTSIDE in (start, end) and level:
            self.say(f"{where}: there is no ground outside story {level+1}. Outside doors belong to the first")
        if kind not in DOORS:
            self.say(f"{where}: unknown kind '{kind}'. Use {', '.join(DOORS)}")
        return len(self.problems) == before

    def _wall_for(self, where, level, entry, start, end):
        shared = [w for w in self.walls[level] if {w.low, w.high} == {start, end}]
        if not shared:
            if OUTSIDE in (start, end):
                self.say(f"{where}: {end if start == OUTSIDE else start} has no outside wall")
            else:
                self.say(f"{where}: the two rooms share no wall on story {level+1}")
            return None
        side = entry.get("side")
        if side is not None:
            if OUTSIDE not in (start, end):
                self.say(f"{where}: 'side' is only for doors to the outside")
                return None
            sides = {w.side for w in shared}
            shared = [w for w in shared if w.side == side]
            if not shared:
                self.say(f"{where}: there is no outside wall to the '{side}'. Use {' or '.join(sorted(sides))}")
                return None
        elif len({w.side for w in shared}) > 1:
            self.say(f"{where}: there are outside walls to the {_list(sorted({w.side for w in shared}))}. "
                     "Say which one with \"side\"")
            return None
        at = entry.get("at")
        inside = [w for w in shared if _number(at) and w.lo < at < w.hi]
        return max(inside or shared, key=lambda w: w.hi-w.lo)

    def _door_size(self, where, entry, kind, found):
        width, height = DOORS[kind]
        given, length = entry.get("width"), found.hi-found.lo
        if given is not None and not _number(given):
            return self.say(f"{where}: 'width' is in meters")
        if kind in ("sliding_door", "automatic_door"):
            if given is not None:
                return self.say(f"{where}: every {kind} is {width} m wide, so leave 'width' out")
        elif kind == "hinged_door":
            width = (given or .94)+.12  # with its frame
            if not .7 <= width-.12 <= 1.4:
                return self.say(f"{where}: a hinged_door is 0.7 to 1.4 m wide")
        elif given is None and OUTSIDE not in (entry["from"], entry["to"]):
            return length, self.story, True  # no wall at all between the two
        else:
            width = given or width
            if width < .7:
                return self.say(f"{where}: a robot needs at least 0.7 m")
        if width+.24 > length+1e-6:
            return self.say(f"{where}: the {kind} is {width:.2f} m wide and needs a wall of {width+.24:.2f} m, but the two "
                            f"share only {length:.2f} m")
        if height > self.story-.35:
            return self.say(f"{where}: the {kind} is {height:.2f} m high, which is too much for a story of {self.story} m")
        return width, height, False

    def _ramp(self, where, entry, found, middle):
        """Which way the ramp in front of a door leads, or None."""
        ways = ("west", "east") if found.axis == 0 else ("south", "north")
        asked = entry.get("ramp")
        if asked not in (None, *ways, "none"):
            self.say(f"{where}: 'ramp' is {ways[0]}, {ways[1]} or none")
        if asked == "none":
            return None
        return asked or ways[found.hi-middle > middle-found.lo]

    def porch(self, wall, opening):
        """The way down from a door: half the width of its landing, and the area of landing, steps and ramp.

        Inside a building there is a landing only if a ramp needs it.
        """
        middle, wide = (opening.lo+opening.hi)/2, opening.hi-opening.lo
        landing = wall.side or opening.ramp
        half = max(wide/2+.35, .9) if landing else wide/2
        lo, hi, deep = middle-half, middle+half, PORCH if landing else 0.
        if opening.drop:
            deep += .32*-int(-opening.drop//.17)
            if opening.ramp in ("west", "south"):
                lo -= .3+12*opening.drop
            elif opening.ramp:
                hi += .3+12*opening.drop
        out, sign = HALF+SKIN*bool(wall.side), self.way_down(wall, opening)
        return half, wall.rect(lo, hi, *sorted((sign*out, sign*(out+deep))))

    def way_down(self, wall, opening):
        """1 if the lower side of a door has the larger coordinates, else -1."""
        return 1 if self.heights[wall.high] < self.heights[wall.low] else -1

    # Checks of the whole

    def _check_shafts(self):
        for one, two in combinations(self.shafts, 2):
            if one.rect.meets(two.rect) and set(one.levels) & set(two.levels):
                self.say(f"{one.name} and {two.name} are in the same place")
        for shaft in self.shafts:
            w, d = shaft.rect.sides
            where = "every story" if len(shaft.levels) == len(self.rooms) else \
                f"stories {_list(n+1 for n in shaft.levels)}"
            about = f"{shaft.name} takes {w:.2f} by {d:.2f} m around [{shaft.at[0]:g}, {shaft.at[1]:g}] on {where}"
            needs = shaft.rect.grown(HALF)
            for n in shaft.levels:
                rooms = self.rooms[n]
                around = next((name for name, r in rooms.items() if r.holds(needs)), None)
                if around is None:
                    cut = [name for name, r in rooms.items() if r.meets(needs)]
                    self.say(f"{about} and must stand inside one room. On story {n+1} it cuts the walls of {_list(cut)}"
                             + self._better_spot(shaft) if cut else
                             f"{about}, but there is no room around it on story {n+1}")
                    break
                if self.heights[around]:
                    self.say(f"{shaft.name} stands in {around}, whose floor is higher or lower than the story. Leave "
                             f"out the 'rise' of {around} or move the {shaft.kind}")
            else:
                self._check_way_in(shaft)

    def _better_spot(self, shaft):
        """The nearest middle that keeps a shaft inside the rooms around it, if they are large enough."""
        around = [self.rooms[n][name] for n in shaft.levels if (name := self.room_at(n, shaft.at)) != OUTSIDE]
        spot = []
        for axis, at, side in zip("xy", shaft.at, shaft.rect.sides):
            low = max(getattr(r, axis)[0] for r in around or [shaft.rect])+side/2+HALF
            high = min(getattr(r, axis)[1] for r in around or [shaft.rect])-side/2-HALF
            if low > high+1e-9:
                return ". Make that room larger"
            spot.append(min(max(at, low), high))
        return f". Try \"at\": [{spot[0]:.2f}, {spot[1]:.2f}]"

    def _check_way_in(self, shaft):
        """There must be space where people get in and out."""
        for n in shaft.levels:
            for point, side in shaft.ways_in(n):
                inside, front = self.room_at(n, shaft.at), self.room_at(n, point)
                if front != inside and not any(o.whole and {o.start, o.end} == {front, inside}
                                               for w in self.walls[n] for o in w.openings):
                    return self.say(f"{shaft.name}: people get in from the {side} on story {n+1}, but a wall is less "
                                    "than 1 m in front of it. Move it or change 'turn'")

    def _check_openings(self):
        for n, walls in enumerate(self.walls):
            shafts = [s for s in self.shafts if n in s.levels]
            for wall in walls:
                for one, two in combinations(wall.openings, 2):
                    if one.lo < two.hi+.1 and two.lo < one.hi+.1:
                        self.say(f"two doors between {one.start} and {one.end} on story {n+1} are in the same place. "
                                 "Give each its own 'at'")
                for o in wall.openings:
                    for shaft in shafts:
                        if not o.whole and wall.rect(o.lo, o.hi, -.7, .7).meets(shaft.rect):
                            self.say(f"{shaft.name} stands in front of the door from {o.start} to {o.end} on story {n+1}."
                                     " Move one of them")
                    if o.drop and not wall.side:
                        self._check_steps(n, wall, o, shafts)
        self._check_entrances()

    def _check_steps(self, level, wall, o, shafts):
        """Steps and a ramp between two rooms lie in the lower one."""
        area = self.porch(wall, o)[1]
        lower = wall.high if self.way_down(wall, o) > 0 else wall.low
        what = "steps and the ramp" if o.ramp else "steps"
        hint = "Move the door, or set \"ramp\" to the other way or to \"none\"" if o.ramp else "Move the door"
        if not self.rooms[level][lower].grown(-HALF).holds(area):
            self.say(f"the {what} from {o.start} to {o.end} take {area.sides[0]:.2f} by {area.sides[1]:.2f} m and do not "
                     f"fit into {lower}. {hint}")
        for shaft in shafts:
            if shaft.rect.meets(area):
                self.say(f"the {what} from {o.start} to {o.end} run into {shaft.name}. {hint}")

    def _check_entrances(self):
        for wall in self.walls[0]:
            for o in wall.openings if wall.side else ():
                out = SIDES[wall.side][1]
                self.canopies[o.name] = wall.rect(o.lo-.35, o.hi+.35, *sorted((0, out*(HALF+SKIN+1.2))))
                if o.drop:
                    self.porches[o.name] = self.porch(wall, o)[1]
        for (a, one), (b, two) in combinations(self.porches.items(), 2):
            if one.meets(two):
                self.say(f"the steps and ramps of {a} and {b} overlap. Move a door or set \"ramp\" to the other way "
                         "or to \"none\"")
        for name, porch in self.porches.items():
            for room, rect in self.rooms[0].items():
                if rect.grown(HALF+SKIN).meets(porch, .01):
                    self.say(f"the steps or the ramp of {name} run into {room}. Set \"ramp\" to the other way or "
                             "to \"none\"")

    def _check_ways(self):
        """Every room must be joined to the outside by doors, elevators and stairs."""
        group = {name: name for rooms in self.rooms for name in rooms} | {OUTSIDE: OUTSIDE}

        def find(name):
            while group[name] != name:
                name = group[name]
            return name

        for walls in self.walls:
            for o in (o for w in walls for o in w.openings):
                group[find(o.start)] = find(o.end)
        if not any(find(name) == find(OUTSIDE) for name in group if name != OUTSIDE):
            self.say("nobody can get in. Add a door with \"from\": \"outside\" to the first story")
        for shaft in self.shafts:
            stops = [self.room_at(n-1, shaft.at) for n in shaft.stories]
            for stop in stops[1:]:
                group[find(stop)] = find(stops[0])
        for n, rooms in enumerate(self.rooms, 1):
            cut = [name for name in rooms if find(name) != find(OUTSIDE)]
            if len(cut) == len(rooms) and n > 1:
                self.say(f"nothing leads to story {n}. Add \"stairs\", \"elevators\" or \"escalators\" "
                         "that reach it")
            elif cut:
                self.say(f"no door leads to {_list(cut)} on story {n}")
