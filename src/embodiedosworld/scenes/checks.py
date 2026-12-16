"""Find every mistake in a scene file without building the scene, and say it in plain words."""
import re

import numpy as np

from ..blocks import manifest
from .files import BASES, FLOORS, GROUNDS, SIDES, TAKEN, block_name, engine_name, make, numbers, surfaces_of


def validate(scene):
    """The problems of a scene, or an empty list."""
    if not isinstance(scene, dict):
        return ["the file must contain one JSON object"]
    check = Check(scene)
    check.top()
    check.gnss()
    check.light()
    check.room()
    check.blocks()
    # Names and surfaces make sense only if the blocks do.
    if not check.problems:
        check.names()
        check.places()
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
        self.keys("scene", scene, ("schema", "base", "room", "ground", "blocks", "locations", "camera", "gnss", "light"))
        if scene.get("schema") != "scene.v1":
            self.say("scene: set \"schema\" to \"scene.v1\"")
        if sum(key in scene for key in ("base", "room", "ground")) != 1:
            self.say("scene: give one of 'base' (a built-in room), 'room' (a new one) or 'ground' (outdoors)")
        if "ground" in scene and scene["ground"] not in GROUNDS:
            self.say(f"scene: unknown ground '{scene['ground']}'. Use {', '.join(GROUNDS)}")
        if "base" in scene and scene["base"] not in BASES:
            self.say(f"scene: unknown base '{scene['base']}'. Use {', '.join(BASES)}")

    def light(self):
        if "light" in self.scene:
            from ..rendering.daylight import validate_light
            try:
                validate_light(self.scene["light"])
            except ValueError as exc:
                self.say(f"light: {exc}")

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
        for where, entry in self.entries("blocks", ("block", "name", "at", "turn", "on", "options", "parts"),
                                         ("block", "at")):
            try:
                make(entry)
                known = manifest(entry["block"]).get("parts", {})
            except Exception as exc:
                for line in str(exc).splitlines():
                    self.say(f"{where}: {line}")
                continue
            for part in entry.get("parts", {}).keys() - known.keys():
                self.say(f"{where}: {entry['block']} has no part '{part}'. Parts are {', '.join(known) or 'none'}")
            turn = entry.get("turn", 0)
            if not numbers(entry["at"], 2) and not numbers(entry["at"], 3):
                self.say(f"{where}: 'at' is [x, y] or [x, y, z] in meters")
            if type(turn) not in (int, float) or not np.isfinite(turn):
                self.say(f"{where}: 'turn' is in degrees")

    def names(self):
        """Every name may occur once. Names for BDDL look like cup.n.01_1."""
        base = self.scene.get("base")
        self.taken = {engine_name(name) for name in
                      {*surfaces_of({**self.scene, "blocks": []}), *TAKEN.get(base, ()), "agent.n.01_1"}}
        for i, entry in enumerate(self.scene.get("blocks", [])):
            for name in (block_name(self.scene, i), *entry.get("parts", {}).values()):
                self.claim(f"blocks[{i}]", name)

    def claim(self, where, name):
        if not isinstance(name, str) or ".n." in name and not re.fullmatch(r"[a-z][a-z_]*\.n\.\d\d_\d+", name):
            self.say(f"{where}: name '{name}' must look like cup.n.01_1")
        elif engine_name(name) in self.taken:
            self.say(f"{where}: the name {name} is already taken")
        else:
            self.taken.add(engine_name(name))

    def places(self):
        """What stands on something must fit on it."""
        surfaces = surfaces_of(self.scene)
        for i, entry in enumerate(self.scene.get("blocks", [])):
            if "on" not in entry:
                continue
            if entry["on"] not in surfaces:
                self.say(f"blocks[{i}]: nothing can stand on '{entry['on']}'. "
                         f"Surfaces are {', '.join(sorted(surfaces)) or 'none'}")
                continue
            x, y, *_ = entry["at"]
            *_, width, depth = surfaces[entry["on"]]
            if abs(x) > width/2+1e-9 or abs(y) > depth/2+1e-9:
                self.say(f"blocks[{i}]: at [{x}, {y}] is off {entry['on']}, which is {width:.2f} by {depth:.2f} m "
                         "around its center")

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
