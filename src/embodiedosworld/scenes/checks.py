"""Find every mistake in a scene file without building the scene, and say it in plain words."""
import re

import numpy as np

from .. import blocks
from .files import (BASES, COLORS, FLOORS, FURNITURE, GROUNDS, ITEMS, SIDES, TAKEN, block_name, numbers,
                    surfaces_of)

_PLACED = ("asset", "name", "at", "turn", "on")


def validate(scene):
    """The problems of a scene, or an empty list."""
    if not isinstance(scene, dict):
        return ["the file must contain one JSON object"]
    check = Check(scene)
    check.top()
    check.gnss()
    check.room()
    check.blocks()
    # Names and surfaces make sense only if the blocks do.
    if not check.problems:
        check.names()
        check.furniture()
        check.objects()
        check.locations()
        check.camera()
    return check.problems


class Check:
    def __init__(self, scene):
        self.scene = scene
        self.problems = []

    def say(self, problem):
        self.problems.append(problem)

    def keys(self, where, entry, allowed, needed=()):
        for key in sorted(entry.keys() - set(allowed)):
            self.say(f"{where}: unknown key '{key}'. Use {', '.join(allowed)}")
        missing = [key for key in needed if key not in entry]
        if missing:
            self.say(f"{where}: missing {', '.join(missing)}")
        return not missing

    def entries(self, kind, allowed, needed):
        """The complete entries of a list in the scene, each with its place for the messages."""
        for i, entry in enumerate(self.scene.get(kind, [])):
            if self.keys(f"{kind}[{i}]", entry, allowed, needed):
                yield f"{kind}[{i}]", entry

    def top(self):
        scene = self.scene
        self.keys("scene", scene, ("schema", "base", "room", "ground", "blocks", "furniture", "objects",
                                   "locations", "camera", "gnss"))
        if scene.get("schema") != "scene.v1":
            self.say("scene: set \"schema\" to \"scene.v1\"")
        if sum(key in scene for key in ("base", "room", "ground")) != 1:
            self.say("scene: give one of 'base' (a built-in room), 'room' (a new one) or 'ground' (outdoors)")
        if "ground" in scene and scene["ground"] not in GROUNDS:
            self.say(f"scene: unknown ground '{scene['ground']}'. Use {', '.join(GROUNDS)}")
        if "base" in scene and scene["base"] not in BASES:
            self.say(f"scene: unknown base '{scene['base']}'. Use {', '.join(BASES)}")

    def gnss(self):
        site = self.scene.get("gnss")
        if site is None or not self.keys("gnss", site, ("latitude", "longitude", "altitude", "north", "time"),
                                         ("latitude", "longitude")):
            return
        if not numbers(list(site.values()), len(site)) or abs(site["latitude"]) > 85 or abs(site["longitude"]) > 180:
            self.say("gnss: give numbers, with latitude in -85..85 and longitude in -180..180 degrees")

    def room(self):
        room = self.scene.get("room")
        if room is None or not self.keys("room", room, ("x", "y", "floor", "windows", "door"), ("x", "y")):
            return
        for axis in "xy":
            span = room[axis]
            if not numbers(span, 2) or not (-8 <= span[0] <= -1.2 and 1.2 <= span[1] <= 8):
                self.say(f"room: '{axis}' is [low, high] in meters around the robot at 0, "
                         "with low in -8..-1.2 and high in 1.2..8")
            elif span[1]-span[0] > 10:
                self.say(f"room: '{axis}' spans more than 10 m")
        if room.get("floor", "wood") not in FLOORS:
            self.say(f"room: unknown floor '{room['floor']}'. Use {', '.join(FLOORS)}")
        for side in [*room.get("windows", []), *([room["door"]] if "door" in room else [])]:
            if side not in SIDES:
                self.say(f"room: unknown wall '{side}'. Use {', '.join(SIDES)}")
        if room.get("door") in room.get("windows", []):
            self.say("room: the door and a window are in the same wall")

    def blocks(self):
        for where, entry in self.entries("blocks", ("block", "at", "turn", "on", "name", "options", "parts"),
                                         ("block", "at")):
            try:
                blocks.load(entry["block"])(**entry.get("options", {}))
            except Exception as exc:
                self.say(f"{where}: {exc}")
            if not numbers(entry["at"], 2) and not numbers(entry["at"], 3):
                self.say(f"{where}: 'at' is [x, y] or [x, y, z] in meters")
        labels = [block_name(self.scene, i) for i in range(len(self.scene.get("blocks", [])))]
        for label in sorted({x for x in labels if labels.count(x) > 1}):
            self.say(f"blocks: the name {label} is used twice")

    def names(self):
        """Collect what is taken already, and name the parts of blocks."""
        base = self.scene.get("base")
        self.surfaces = surfaces_of(self.scene)
        self.taken = set(surfaces_of({"base": base})) | TAKEN.get(base, set()) | {"agent.n.01_1"}
        for i, entry in enumerate(self.scene.get("blocks", [])):
            for name in entry.get("parts", {}).values():
                self.claim(f"blocks[{i}]", name)
            if "on" in entry and entry["on"] not in self.surfaces:
                self.say(f"blocks[{i}]: nothing can stand on '{entry['on']}'")

    def claim(self, where, name):
        if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z_]*\.n\.\d\d_\d+", name):
            self.say(f"{where}: name '{name}' must look like cup.n.01_1")
        elif name in self.taken:
            self.say(f"{where}: the name {name} is already taken")
        self.taken.add(name)

    def place(self, where, entry, assets, flat):
        """Whether an asset is known and has a place to stand. Only furniture may stand flat on the floor."""
        at, turn = entry["at"], entry.get("turn", 0)
        if entry["asset"] not in assets:
            self.say(f"{where}: unknown asset '{entry['asset']}'. Use {', '.join(assets)}")
            return False
        if (not (numbers(at, 2) or numbers(at, 3) and "on" not in entry)
                or type(turn) not in (int, float) or not np.isfinite(turn)):
            self.say(f"{where}: 'at' is [x, y] in meters and 'turn' is degrees")
            return False
        if "on" not in entry:
            return flat
        surface = self.surfaces.get(entry["on"])
        if surface is None:
            known = ", ".join(sorted(self.surfaces)) or "none"
            self.say(f"{where}: nothing can stand on '{entry['on']}'. Surfaces are {known}")
            return False
        *_, width, depth = surface
        if abs(at[0]) > width/2+1e-9 or abs(at[1]) > depth/2+1e-9:
            self.say(f"{where}: at {at} is off {entry['on']}, which is {width:.2f} by {depth:.2f} m "
                     "around its center")
        return True

    def furniture(self):
        for where, entry in self.entries("furniture", (*_PLACED, "parts"), ("asset", "at")):
            if "name" in entry:
                self.claim(where, entry["name"])
            if not self.place(where, entry, FURNITURE, True):
                continue
            parts = FURNITURE[entry["asset"]].parts
            for part, name in entry.get("parts", {}).items():
                if part not in parts:
                    self.say(f"{where}: {entry['asset']} has no part '{part}'. "
                             f"Parts are {', '.join(parts) or 'none'}")
                self.claim(f"{where} {part}", name)

    def objects(self):
        for where, entry in self.entries("objects", (*_PLACED, "color"), ("asset", "name", "on", "at")):
            self.claim(where, entry["name"])
            if not self.place(where, entry, ITEMS, False) or "color" not in entry:
                continue
            if not ITEMS[entry["asset"]].color:
                self.say(f"{where}: {entry['asset']} has a fixed color")
            elif entry["color"] not in COLORS:
                self.say(f"{where}: unknown color. Use {', '.join(COLORS)}")

    def locations(self):
        for where, entry in self.entries("locations", ("name", "at", "size"), ("name", "at", "size")):
            self.claim(where, entry["name"])
            at, size = entry["at"], entry["size"]
            if not (numbers(at, 2) or numbers(at, 3)) or not numbers(size, 2) or min(size) <= 0:
                self.say(f"{where}: 'at' is [x, y] or [x, y, z] and 'size' is [x, y] in meters")

    def camera(self):
        camera = self.scene.get("camera")
        if camera is None or not self.keys("camera", camera, ("eye", "target", "fov"), ("eye", "target")):
            return
        if not numbers(camera["eye"], 3) or not numbers(camera["target"], 3):
            self.say("camera: 'eye' and 'target' are [x, y, z] in meters above the floor")
        if not 10 <= camera.get("fov", 55) <= 100:
            self.say("camera: 'fov' is 10 to 100 degrees")
