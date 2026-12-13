"""Scenes described by a scene.v1 JSON file. See docs/author.md for the format."""
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import count
import json
from pathlib import Path
import re

import mujoco as mj
import numpy as np

from . import SCENES, _robot_finish, blocks
from ._joinery import Assembly, microwave, oven, refrigeration
from ._scene_assets import model, planter, proxy

_G = mj.mjtGeom
BASES = (*SCENES, "kitchen")
GROUNDS = {"grass": "grass", "paving": "floor", "asphalt": "asphalt", "concrete": "concrete"}
FLOORS = {"wood": "parquet", "tile": "stone", "paving": "floor"}
SIDES = {"east": (1, 0), "west": (-1, 0), "north": (0, 1), "south": (0, -1)}
COLORS = {"red": (.62, .07, .05), "orange": (.85, .31, .05), "yellow": (.82, .56, .05),
          "green": (.13, .36, .13), "teal": (.07, .33, .36), "blue": (.07, .20, .52),
          "white": (.78, .76, .70), "black": (.03, .03, .035), "brown": (.30, .15, .07)}


@dataclass(frozen=True)
class Surface:
    """A place to put objects, in the frame of the asset. Meters."""
    x: float
    y: float
    z: float
    width: float
    depth: float


@dataclass(frozen=True)
class Furniture:
    text: str
    size: tuple[float, float, float]  # width, depth, height
    build: Callable
    surface: Surface | None = None
    parts: dict = field(default_factory=dict)  # part: (what it is, Surface or None)
    main: str | None = None  # The part that carries the name of the whole piece.
    origin: tuple[float, float, float] = (0, 0, 0)


@dataclass(frozen=True)
class Item:
    text: str
    size: tuple[float, float, float]
    color: bool = False


def _dining_table(a):
    model(a, "dining_table", (0, 0, 0), .88)
    proxy(a, (0, 0, .671), (1.80, 1.01, .09))
    for x in (-.75, .75):
        for y in (-.40, .40):
            proxy(a, (x, y, .313), (.085, .085, .626))


def _coffee_table(a):
    model(a, "modern_coffee_table_01", (0, 0, 0), yaw=np.pi/2)
    proxy(a, (0, 0, .366), (1.20, .60, .048))
    for x in (-.52, .52):
        for y in (-.23, .23):
            proxy(a, (x, y, .171), (.055, .055, .342))


def _side_table(a):
    a.disc("iron", 0, 0, 0, .012, .17)
    a.disc("iron", 0, 0, .012, .51, .018)
    a.disc("oak", 0, 0, .522, .028, .24)


def _desk(a):
    a.box("oak", (0, 0, .74), (1.40, .70, .044))
    for x in (-.62, .62):
        a.box("iron", (x, 0, .359), (.056, .56, .718))


def _bench_top(a):
    """A run of lower cabinets under a stone countertop. The fronts are fixed."""
    a.box("iron", (0, .02, .05), (1.56, .52, .10))
    a.box("oak", (0, .01, .484), (1.60, .56, .768))
    for x in (-.60, -.20, .20, .60):
        a.box("paint", (x, -.28, .484), (.392, .02, .75))
        a.handle(x, -.29, .78, .168)
    a.box("stone", (0, 0, .884), (1.64, .64, .032))


def _shelf(a):
    for x in (-.45, .45):
        a.box("oak", (x, 0, .70), (.03, .32, 1.40))
    a.box("board", (0, .15, .70), (.87, .02, 1.40))
    for name, z in (("shelf_low", .30), ("shelf_middle", .74), ("shelf_high", 1.18)):
        a.part(name, (0, 0, z)).box("oak", (0, -.01, z-.015), (.87, .30, .03))


def _bookcase(a):
    from .environments import _books
    model(a, "wooden_bookshelf_worn", (0, 0, 0))
    proxy(a, (0, 0, 1.03), (1.36, .56, 2.06))
    for j, z in enumerate((.38, .67, .948, 1.278, 1.68)):
        _books(a, -.51+.17*(j % 3), -.08, z, 5+j)


def _sofa(a):
    model(a, "sofa_02", (0, 0, 0), 1.14)
    proxy(a, (0, 0, .218), (2.06, .90, .436))
    proxy(a, (0, .34, .62), (2.06, .19, .368))


def _armchair(a):
    model(a, "modern_arm_chair_01", (0, 0, 0))
    proxy(a, (0, 0, .39), (.80, .91, .78))


def _dining_chair(a):
    from .environments import _chair
    _chair(a, 0, 0)


def _garden_table(a):
    model(a, "outdoor_table_chair_set_01", (0, 0, 0))
    proxy(a, (0, 0, .70), (.59, .59, .052))
    proxy(a, (0, 0, .337), (.40, .40, .674))


def _garden_bench(a):
    from .environments import _bench
    _bench(a, 0, 0)


def _drawers(a):
    from .environments import _sideboard
    _sideboard(a, 0, -.25)


def _planter_box(a):
    model(a, "planter_box_01", (0, 0, 0))
    proxy(a, (0, 0, .20), (.90, .40, .40))
    for j in range(3):
        model(a, "potted_plant_02", (-.28+.28*j, 0, .364), .52, j*1.7, leaves=True)


def _rug(a):
    a.box("rug", (0, 0, .002), (2.20, 1.63, .004), contype=0, conaffinity=0)


_TRAY = ("drawer, opens by sliding", Surface(-.455, -.02, .512, .40, .30))
FURNITURE = {
    "dining_table": Furniture("Wooden dining table", (1.99, 1.23, .77), _dining_table,
                              Surface(0, 0, .717, 1.70, .90)),
    "coffee_table": Furniture("Low wooden table", (1.20, .60, .39), _coffee_table,
                              Surface(0, 0, .391, 1.10, .50)),
    "side_table": Furniture("Small round table", (.48, .48, .55), _side_table,
                            Surface(0, 0, .551, .32, .32)),
    "desk": Furniture("Desk with an oak top", (1.40, .70, .76), _desk,
                      Surface(0, 0, .763, 1.32, .62)),
    "counter": Furniture("Kitchen countertop on fixed cabinets", (1.64, .64, .90), _bench_top,
                         Surface(0, 0, .901, 1.56, .56)),
    "open_shelf": Furniture("Open shelf with three boards", (.93, .32, 1.40), _shelf,
                            parts={"shelf_low": ("board 0.30 m up", Surface(0, -.01, .301, .80, .22)),
                                   "shelf_middle": ("board 0.74 m up", Surface(0, -.01, .741, .80, .22)),
                                   "shelf_high": ("board 1.18 m up", Surface(0, -.01, 1.181, .80, .22))}),
    "sideboard": Furniture("Sideboard with two drawers, a pair of doors and a plant on top",
                           (1.60, .60, .81), _drawers, Surface(-.20, 0, .807, 1.10, .42),
                           parts={"drawer_top": _TRAY,
                                  "drawer_bottom": (_TRAY[0], Surface(-.455, -.02, .222, .40, .30)),
                                  "cabinet_left": ("door, opens on a hinge", None),
                                  "cabinet_right": ("door, opens on a hinge", None)}),
    "fridge": Furniture("Refrigerator in an oak surround", (.84, .75, 2.35), refrigeration,
                        Surface(0, -.07, 1.127, .56, .36), main="fridge", origin=(-.82, 1.17, 0),
                        parts={"fridge_door": ("door, opens on a hinge", None),
                               "freezer": ("drawer, opens by sliding", None)}),
    "oven": Furniture("Range with an oven below", (.66, .77, .91), oven,
                      Surface(0, -.02, .903, .50, .46), main="stove", origin=(-1.597, 1.16, 0),
                      parts={"stove_door": ("door, opens downward", None)}),
    "microwave": Furniture("Microwave, can stand on a countertop", (.72, .51, .39), microwave,
                           Surface(-.07, 0, .041, .36, .22), main="microwave",
                           origin=(.76, 1.28, 1.458),
                           parts={"microwave_door": ("door, opens on a hinge", None)}),
    "bookcase": Furniture("Tall bookcase full of books", (1.38, .58, 2.06), _bookcase),
    "sofa": Furniture("Two-seat sofa", (2.06, .94, .81), _sofa, Surface(0, -.15, .437, 1.50, .45)),
    "armchair": Furniture("Upholstered armchair", (.82, .98, 1.02), _armchair),
    "dining_chair": Furniture("Leather dining chair", (.44, .58, .97), _dining_chair,
                              Surface(0, -.03, .481, .34, .30)),
    "garden_table": Furniture("Garden table with folding chairs", (.70, .70, .73), _garden_table,
                              Surface(0, 0, .727, .50, .50)),
    "garden_bench": Furniture("Painted wooden bench", (1.23, .53, .94), _garden_bench,
                              Surface(0, -.05, .461, 1.10, .34)),
    "plant": Furniture("Tall potted plant", (.60, .60, 1.35),
                       lambda a: planter(a, 0, 0, 0, 1., 1)),
    "small_plant": Furniture("Small potted plant, can stand on a table", (.35, .33, .42),
                             lambda a: planter(a, 0, 0, 0, .50)),
    "planter_box": Furniture("Long wooden planter", (.92, .42, .80), _planter_box),
    "rug": Furniture("Woven rug", (2.20, 1.63, .004), _rug),
}
ITEMS = {
    "cup": Item("Cup without a handle", (.06, .06, .082), True),
    "mug": Item("Red mug with a handle", (.064, .10, .075)),
    "glass": Item("Drinking glass", (.06, .06, .082)),
    "bowl": Item("Wide shallow bowl", (.184, .184, .055)),
    "bottle": Item("Tall water bottle", (.064, .064, .185)),
    "small_bottle": Item("Short water bottle", (.064, .064, .165)),
    "block": Item("Wooden cube", (.048, .048, .048), True),
    "book": Item("Hardback book, lying flat", (.15, .21, .028), True),
    "plate": Item("Flat plate", (.20, .20, .014), True),
    "basket": Item("Open wooden box", (.30, .22, .09)),
}
_KINDS = {"small_bottle": "bottle2"}
# Names that a built-in room already uses for its own furniture.
TAKEN = {"kitchen": {"cabinet.n.01_1", "door.n.01_1"},
         **{scene: {"cabinet.n.01_1"} for scene in SCENES}}
TAKEN["connected"] |= {"location.n.01_1", "location.n.01_2"}
_OUTDOOR = {"patio": -2.29, "connected": -.18}


def engine_name(name):
    """BDDL instance to MuJoCo name. The built-in tasks use the same table."""
    from .predicates import _SCENE
    return _SCENE.get(name, name)


def read(source):
    """Accept a path or an already parsed scene and return a checked copy."""
    scene = json.loads(json.dumps(source) if isinstance(source, dict) else Path(source).read_text())
    if not isinstance(source, dict) and isinstance(scene, dict):
        for entry in scene.get("blocks", []):
            # A name stays a name. A path counts from the folder of the scene file.
            if isinstance(entry, dict) and "/" in str(entry.get("block")):
                entry["block"] = str((Path(source).parent/entry["block"]).resolve())
    problems = validate(scene)
    if problems:
        raise ValueError("Scene file: " + "; ".join(problems))
    return scene


def _numbers(value, n):
    return (isinstance(value, list) and len(value) == n
            and all(type(v) in (int, float) and np.isfinite(v) for v in value))


def validate(scene):
    """Every problem that can be found without building the scene, in plain words."""
    out = []
    if not isinstance(scene, dict):
        return ["the file must contain one JSON object"]

    def keys(where, entry, allowed, needed=()):
        for key in sorted(entry.keys() - set(allowed)):
            out.append(f"{where}: unknown key '{key}'. Use {', '.join(allowed)}")
        missing = [key for key in needed if key not in entry]
        if missing:
            out.append(f"{where}: missing {', '.join(missing)}")
        return not missing

    keys("scene", scene, ("schema", "base", "room", "ground", "blocks", "furniture", "objects", "locations", "camera",
                         "gnss"))
    if scene.get("schema") != "scene.v1":
        out.append("scene: set \"schema\" to \"scene.v1\"")
    if sum(key in scene for key in ("base", "room", "ground")) != 1:
        out.append("scene: give one of 'base' (a built-in room), 'room' (a new one) or 'ground' (outdoors)")
    if "ground" in scene and scene["ground"] not in GROUNDS:
        out.append(f"scene: unknown ground '{scene['ground']}'. Use {', '.join(GROUNDS)}")
    if "base" in scene and scene["base"] not in BASES:
        out.append(f"scene: unknown base '{scene['base']}'. Use {', '.join(BASES)}")
    site = scene.get("gnss")
    if site is not None and keys("gnss", site, ("latitude", "longitude", "altitude", "north", "time"),
                                 ("latitude", "longitude")):
        if not _numbers(list(site.values()), len(site)) or abs(site["latitude"]) > 85 or abs(site["longitude"]) > 180:
            out.append("gnss: give numbers, with latitude in -85..85 and longitude in -180..180 degrees")
    room = scene.get("room")
    if room is not None and keys("room", room, ("x", "y", "floor", "windows", "door"), ("x", "y")):
        for axis in "xy":
            span = room[axis]
            if not _numbers(span, 2) or not (-8 <= span[0] <= -1.2 and 1.2 <= span[1] <= 8):
                out.append(f"room: '{axis}' is [low, high] in meters around the robot at 0, "
                           "with low in -8..-1.2 and high in 1.2..8")
            elif span[1]-span[0] > 10:
                out.append(f"room: '{axis}' spans more than 10 m")
        if room.get("floor", "wood") not in FLOORS:
            out.append(f"room: unknown floor '{room['floor']}'. Use {', '.join(FLOORS)}")
        for side in [*room.get("windows", []), *([room["door"]] if "door" in room else [])]:
            if side not in SIDES:
                out.append(f"room: unknown wall '{side}'. Use {', '.join(SIDES)}")
        if room.get("door") in room.get("windows", []):
            out.append("room: the door and a window are in the same wall")
    made = []
    for i, entry in enumerate(scene.get("blocks", [])):
        where = f"blocks[{i}]"
        if not keys(where, entry, ("block", "at", "turn", "on", "name", "options", "parts"), ("block", "at")):
            continue
        try:
            made.append(blocks.load(entry["block"])(**entry.get("options", {})))
        except Exception as exc:
            out.append(f"{where}: {exc}")
        if not _numbers(entry["at"], 2) and not _numbers(entry["at"], 3):
            out.append(f"{where}: 'at' is [x, y] or [x, y, z] in meters")
    labels = [block_name(scene, i) for i in range(len(scene.get("blocks", [])))]
    for label in sorted({x for x in labels if labels.count(x) > 1}):
        out.append(f"blocks: the name {label} is used twice")
    if out:
        return out
    surfaces = surfaces_of(scene)
    names = set(surfaces_of({"base": scene.get("base")})) | TAKEN.get(scene.get("base"), set()) | {"agent.n.01_1"}

    def claim(where, name):
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z_]*\.n\.\d\d_\d+", name):
            out.append(f"{where}: name '{name}' must look like cup.n.01_1")
        elif name in names:
            out.append(f"{where}: the name {name} is already taken")
        names.add(name)

    def place(where, entry, assets, flat):
        at, turn = entry["at"], entry.get("turn", 0)
        if entry["asset"] not in assets:
            out.append(f"{where}: unknown asset '{entry['asset']}'. Use {', '.join(assets)}")
            return False
        if not (_numbers(at, 2) or _numbers(at, 3) and "on" not in entry) or type(turn) not in (int, float) or not np.isfinite(turn):
            out.append(f"{where}: 'at' is [x, y] in meters and 'turn' is degrees")
            return False
        if "on" not in entry:
            return flat
        surface = surfaces.get(entry["on"])
        if surface is None:
            known = ", ".join(sorted(surfaces)) or "none"
            out.append(f"{where}: nothing can stand on '{entry['on']}'. Surfaces are {known}")
            return False
        *_, width, depth = surface
        if abs(at[0]) > width/2+1e-9 or abs(at[1]) > depth/2+1e-9:
            out.append(f"{where}: at {at} is off {entry['on']}, which is {width:.2f} by {depth:.2f} m "
                       "around its center")
        return True

    allowed = ("asset", "name", "at", "turn", "on")
    for i, entry in enumerate(scene.get("blocks", [])):
        for name in entry.get("parts", {}).values():
            claim(f"blocks[{i}]", name)
        if "on" in entry and entry["on"] not in surfaces:
            out.append(f"blocks[{i}]: nothing can stand on '{entry['on']}'")
    for i, entry in enumerate(scene.get("furniture", [])):
        where = f"furniture[{i}]"
        if not keys(where, entry, (*allowed, "parts"), ("asset", "at")):
            continue
        if "name" in entry:
            claim(where, entry["name"])
        if place(where, entry, FURNITURE, True):
            asset = FURNITURE[entry["asset"]]
            for part, name in entry.get("parts", {}).items():
                if part not in asset.parts:
                    out.append(f"{where}: {entry['asset']} has no part '{part}'. "
                               f"Parts are {', '.join(asset.parts) or 'none'}")
                claim(f"{where} {part}", name)
    for i, entry in enumerate(scene.get("objects", [])):
        where = f"objects[{i}]"
        if not keys(where, entry, (*allowed, "color"), ("asset", "name", "on", "at")):
            continue
        claim(where, entry["name"])
        if place(where, entry, ITEMS, False) and "color" in entry:
            if not ITEMS[entry["asset"]].color:
                out.append(f"{where}: {entry['asset']} has a fixed color")
            elif entry["color"] not in COLORS:
                out.append(f"{where}: unknown color. Use {', '.join(COLORS)}")
    for i, entry in enumerate(scene.get("locations", [])):
        where = f"locations[{i}]"
        if keys(where, entry, ("name", "at", "size"), ("name", "at", "size")):
            claim(where, entry["name"])
            if not (_numbers(entry["at"], 2) or _numbers(entry["at"], 3)) or not _numbers(entry["size"], 2) or min(entry["size"]) <= 0:
                out.append(f"{where}: 'at' is [x, y] or [x, y, z] and 'size' is [x, y] in meters")
    camera = scene.get("camera")
    if camera is not None and keys("camera", camera, ("eye", "target", "fov"), ("eye", "target")):
        if not _numbers(camera["eye"], 3) or not _numbers(camera["target"], 3):
            out.append("camera: 'eye' and 'target' are [x, y, z] in meters above the floor")
        if not 10 <= camera.get("fov", 55) <= 100:
            out.append("camera: 'fov' is 10 to 100 degrees")
    return out


def surfaces_of(scene, station=(.505, 0, .83)):
    """Instance name to (x, y, z, yaw, width, depth) of every place an object can stand on."""
    out = {"table.n.02_1": (*station, 0., .40, .62), "floor.n.01_1": (0, 0, .001, 0., 16., 16.)}
    if scene.get("base") in _OUTDOOR:
        out["table.n.02_2"] = (_OUTDOOR[scene["base"]], 4.58, .641, 0., 1.70, .70)
    if scene.get("base") == "kitchen":
        out["countertop.n.01_1"] = (.31, 1.10, .901, 0., .55, .36)
        out["electric_refrigerator.n.01_1"] = (-.82, 1.10, 1.127, 0., .56, .36)
    if "ground" in scene:
        del out["table.n.02_1"]
    for i, entry in enumerate(scene.get("blocks", [])):
        x, y, z, yaw = pose(entry, out)
        label, parts = block_name(scene, i), entry.get("parts", {})
        c, s = np.cos(yaw), np.sin(yaw)
        for name, (u, v, w, *size) in blocks.load(entry["block"])(**entry.get("options", {})).places().items():
            spot = (x+c*u-s*v, y+s*u+c*v, z+w, yaw, *size)
            out[f"{label}:{name}"] = spot
            if name in parts:
                out[parts[name]] = spot
    for entry in scene.get("furniture", []):
        asset = FURNITURE.get(entry.get("asset"))
        if asset is None or not (_numbers(entry.get("at"), 2) or _numbers(entry.get("at"), 3)) or type(entry.get("turn", 0)) not in (int, float):
            continue
        x, y, z, yaw = pose(entry, out)
        named = [(entry.get("name"), asset.surface)]
        named += [(name, asset.parts[part][1]) for part, name in entry.get("parts", {}).items()
                  if part in asset.parts]
        for name, s in named:
            if name and s:
                c, d = np.cos(yaw), np.sin(yaw)
                out[name] = (x+c*s.x-d*s.y, y+d*s.x+c*s.y, z+s.z, yaw, s.width, s.depth)
    return out


def pose(entry, surfaces):
    """Position on the floor, or on a surface in the directions of that surface."""
    x, y, *up = entry["at"]
    yaw = np.deg2rad(entry.get("turn", 0))
    surface = surfaces.get(entry.get("on"))
    if surface is None:
        return x, y, up[0] if up else 0., yaw
    cx, cy, z, turn, *_ = surface
    z += up[0] if up else 0.
    c, s = np.cos(turn), np.sin(turn)
    return cx+c*x-s*y, cy+s*x+c*y, z, yaw+turn


def _wall(a, axis, sign, at, low, high, opening):
    """One plastered wall with an optional window or doorway in its middle."""
    top = 2.7

    def box(finish, u0, u1, z0, z1, depth=.12, shift=0., **kwargs):
        xyz, dims = np.zeros(3), np.zeros(3)
        xyz[axis], dims[axis] = at+sign*(.06+shift), depth
        xyz[1-axis], dims[1-axis] = (u0+u1)/2, u1-u0
        xyz[2], dims[2] = (z0+z1)/2, z1-z0
        a.box(finish, xyz, dims, **kwargs)

    if opening is None:
        box("lime", low, high, 0, top)
        box("trim", low, high, 0, .11, .028, -.074)
        return
    middle = (low+high)/2
    half = min(1.6, (high-low)/2-.35) if opening == "window" else .55
    z0, z1 = (.76, 2.38) if opening == "window" else (0, 2.26)
    for u0, u1 in ((low, middle-half), (middle+half, high)):
        box("lime", u0, u1, 0, top)
        box("trim", u0, u1, 0, .11, .028, -.074)
    box("lime", middle-half, middle+half, z1, top)
    if opening == "door":
        for side in (-1, 1):
            u = middle+side*(half-.03)
            box("oak", u-.03, u+.03, 0, z1-.06, .18)
        box("oak", middle-half, middle+half, z1-.06, z1, .18)
        return
    box("lime", middle-half, middle+half, 0, z0)
    box("trim", middle-half, middle+half, 0, .11, .028, -.074)
    cuts = np.linspace(middle-half, middle+half, 2+round(half/.55))
    for u in cuts:
        edge = min(max(u, middle-half+.0275), middle+half-.0275)
        box("iron", edge-.0275, edge+.0275, z0+.04, z1, .083)
    box("oak", middle-half, middle+half, z0, z0+.04, .29, -.10)


def _room(a, room):
    """Bare room around the robot. The sun comes from the east."""
    (x0, x1), (y0, y1) = room["x"], room["y"]
    windows, door = room.get("windows", ["east"]), room.get("door")
    center = np.array([(x0+x1)/2, (y0+y1)/2])
    w, d = x1-x0, y1-y0
    a.box("grass", (*center, -.10), (w+16, d+16, .03), contype=0, conaffinity=0)
    a.box(FLOORS[room.get("floor", "wood")], (*center, -.04), (w+.12, d+.12, .08), contype=0, conaffinity=0)
    a.box("ceiling", (*center, 2.76), (w+.24, d+.24, .12))
    for side, (u, v) in SIDES.items():
        axis, sign = (0, u) if u else (1, v)
        at = room["xy"[axis]][(sign+1)//2]
        low, high = room["xy"[1-axis]]
        if axis == 0:
            low, high = low-.12, high+.12  # East and west walls close the corners.
        _wall(a, axis, sign, at, low, high,
              "door" if side == door else "window" if side in windows else None)
    nx, ny = max(2, round(w/2.4)), max(2, round(d/2.4))
    lamps = [(x0+(i+.5)*w/nx, y0+(j+.5)*d/ny) for i in range(nx) for j in range(ny)]
    for i, (x, y) in enumerate(lamps):
        a.disc("brass", x, y, 2.665, .035, .11)
        a.disc("light", x, y, 2.66, .005, .094)
        a.body.add_site(name=f"lamp:{i}", pos=(x, y, 2.63)-a.origin, size=[.001]*3, rgba=[0]*4)
    if windows:
        u, v = SIDES[windows[0]]
        edge = np.where([u, v], [room["xy"[k]][(s+1)//2]-.1*s for k, s in enumerate((u, v))], center)
        a.body.add_site(name="skylight", pos=(*edge, 1.65)-a.origin, size=[.001]*3, rgba=[0]*4,
                        zaxis=[-u, -v, -.42])


def _item(spec, entry, name, xyz, yaw):
    from ._kitchen_assets import add_object
    kind, color = entry["asset"], COLORS.get(entry.get("color"))
    width, depth, height = ITEMS[kind].size
    if kind in ("cup", "mug", "glass", "bowl", "bottle", "small_bottle"):
        body = add_object(spec, _KINDS.get(kind, kind), name, xyz, color=color)
    else:
        contact = dict(solref=[.004, 1], solimp=[.95, .99, .001, .5, 2])
        body = spec.worldbody.add_body(name=name, pos=xyz)
        body.add_freejoint()

        def box(pos, dims, rgb, mass):
            body.add_geom(type=_G.mjGEOM_BOX, pos=pos, size=np.array(dims)/2, rgba=[*rgb, 1],
                          mass=mass, **contact)

        if kind == "block":
            # The origin is the center, as for the cubes of the built-in rooms.
            body.pos = np.add(xyz, [0, 0, height/2])
            box([0, 0, 0], ITEMS[kind].size, color or COLORS["yellow"], .08)
        elif kind == "book":
            box([0, 0, height/2], (width-.006, depth-.006, height-.006), (.80, .77, .68), .25)
            for z in (.0015, height-.0015):
                box([0, 0, z], (width, depth, .003), color or COLORS["blue"], .03)
            box([-width/2+.0015, 0, height/2], (.003, depth, height-.006), color or COLORS["blue"], .01)
        elif kind == "plate":
            body.add_geom(type=_G.mjGEOM_CYLINDER, pos=[0, 0, .004], size=[.062, .004, 0],
                          rgba=[*(color or COLORS["white"]), 1], mass=.15, **contact)
            body.add_geom(type=_G.mjGEOM_CYLINDER, pos=[0, 0, .011], size=[.10, .003, 0],
                          rgba=[*(color or COLORS["white"]), 1], mass=.15, **contact)
        elif kind == "basket":
            oak = (.45, .242, .103)
            box([0, 0, .005], (width, depth, .010), oak, .30)
            for s in (-1, 1):
                box([s*(width/2-.005), 0, .05], (.010, depth, .08), oak, .08)
                box([0, s*(depth/2-.005), .05], (width-.020, .010, .08), oak, .10)
            body.add_site(name=name+"_inside", type=_G.mjGEOM_BOX, pos=[0, 0, .05], rgba=[0]*4,
                          size=[width/2-.010, depth/2-.010, .04])
    body.quat = [np.cos(yaw/2), 0, 0, np.sin(yaw/2)]


def build(spec, scene, floor, origin):
    """Add the room, the furniture and the objects around the robot and its table."""
    scene = read(scene)
    base = scene.get("base")
    from . import _joinery, environments
    before = set(spec.geoms)
    if base == "kitchen":
        _joinery.build(spec, floor)
        a = Assembly(spec, spec.worldbody, (0, 0, -floor), count(100000))
        eye, target, fov = (1.26, -3.04, 2.06), (.60, -.85, 1.33), 44
    elif base:
        environments.build(spec, base, floor)
        a = Assembly(spec, spec.worldbody, (0, 0, -floor), count(100000))
        eye = None
    elif "ground" in scene:
        a = environments.prepare(spec, "patio", floor)
        spec.geom("floor").size = [60, 60, .1]
        spec.stat.extent = 40
        a.box(GROUNDS[scene["ground"]], (0, 0, -.02), (120, 120, .03), contype=0, conaffinity=0)
        eye, target, fov = (-4.5, -5.5, 3.2), (1.5, 1., .9), 55
    else:
        room = scene["room"]
        a = environments.prepare(spec, "apartment", floor)
        _room(a, room)
        eye = (room["x"][0]+.35, room["y"][0]+.35, 1.75)
        target, fov = (.35, .25, .72), 62
    if base:
        before = set(spec.geoms)
    camera = scene.get("camera")
    if camera:
        eye, target, fov = camera["eye"], camera["target"], camera.get("fov", 55)
        if base in SCENES:
            spec.delete(next(c for c in spec.cameras if c.name == "observer"))
    if eye is not None:
        environments._camera(a, "observer", np.array(eye, float), target, fov)
    surfaces = surfaces_of(scene, (origin[0]+.045, origin[1], origin[2]-floor))
    made = []
    for i, entry in enumerate(scene.get("blocks", [])):
        x, y, z, yaw = pose(entry, surfaces)
        made.append(blocks.place(
            spec, blocks.load(entry["block"])(**entry.get("options", {})), block_name(scene, i), (x, y, z+floor), yaw,
            a.serial, {part: engine_name(name) for part, name in entry.get("parts", {}).items()}))
    for i, entry in enumerate(scene.get("furniture", [])):
        _furniture(a, i, entry, pose(entry, surfaces))
    for entry in scene.get("objects", []):
        x, y, z, yaw = pose(entry, surfaces)
        _item(spec, entry, engine_name(entry["name"]), [x, y, z+floor], yaw)
    for entry in scene.get("locations", []):
        x, y, *up = entry["at"]
        spec.worldbody.add_site(name=engine_name(entry["name"]), type=_G.mjGEOM_BOX, rgba=[0]*4,
                                pos=[x, y, floor+1+sum(up)], size=[entry["size"][0]/2, entry["size"][1]/2, 1.1])
    if base != "kitchen":
        for geom in set(spec.geoms) - before:
            if geom.name.startswith("fixture:"):
                geom.rgba[:3] = geom.rgba[:3]**.60  # Classic GL shows display colors.
    return made


def block_name(scene, index):
    """The name in the file, or the kind of block with a number."""
    entry = scene["blocks"][index]
    return entry.get("name", f"{Path(str(entry.get('block'))).stem}_{index}")


def _furniture(a, index, entry, where):
    asset = FURNITURE[entry["asset"]]
    x, y, z, yaw = where
    name = engine_name(entry.get("name", f"{entry['asset']}_{index}"))
    names = {part: engine_name(label) for part, label in entry.get("parts", {}).items()}
    if asset.main:
        names[asset.main] = name
    body = a.body.add_body(name=name+"_case" if asset.main else name, pos=(x, y, z)-a.origin,
                           quat=[np.cos(yaw/2), 0, 0, np.sin(yaw/2)])
    asset.build(Assembly(a.spec, body, asset.origin, a.serial,
                         lambda part: names.get(part, f"{name}:{part}")))


def instances(scene, sim):
    """BDDL instance to engine name for everything a task can mention in this scene."""
    from .predicates import _SCENE
    m = sim.model
    present = {m.body(i).name for i in range(m.nbody)} | {m.geom(i).name for i in range(m.ngeom)}
    present |= {m.site(i).name for i in range(m.nsite)} | {"agent"}
    out = {key: value for key, value in _SCENE.items() if value in present}
    for entry in [*scene.get("furniture", []), *scene.get("objects", []), *scene.get("locations", []),
                  *scene.get("blocks", [])]:
        for name in [entry.get("name"), *entry.get("parts", {}).values()]:
            if name:
                out[name] = engine_name(name)
    for block in sim.blocks.parts.values():
        out |= {name: name for name in (block.path, *(f"{block.path}:{place}" for place in block.places()))}
    return out
