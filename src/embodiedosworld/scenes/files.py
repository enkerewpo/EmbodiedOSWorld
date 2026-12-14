"""Scenes described by a scene.v1 JSON file. See docs/author.md for the format."""
from itertools import count
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from .. import SCENES, blocks
from .assembly import Assembly

_G = mj.mjtGeom
BASES = (*SCENES, "kitchen")
GROUNDS = {"grass": "grass", "paving": "floor", "asphalt": "asphalt", "concrete": "concrete"}
FLOORS = {"wood": "parquet", "tile": "stone", "paving": "floor"}
SIDES = {"east": (1, 0), "west": (-1, 0), "north": (0, 1), "south": (0, -1)}
# Names that a built-in room already uses for its own furniture.
TAKEN = {"kitchen": {"cabinet.n.01_1", "door.n.01_1"},
         **{scene: {"cabinet.n.01_1"} for scene in SCENES}}
TAKEN["connected"] |= {"location.n.01_1", "location.n.01_2"}
_OUTDOOR = {"patio": -2.29, "connected": -.18}


def engine_name(name):
    """BDDL instance to MuJoCo name. The built-in tasks use the same table."""
    from ..predicates import _SCENE
    return _SCENE.get(name, name)


def parse(path):
    """Read a scene file. A block given as a path counts from the folder of that file."""
    scene = json.loads(Path(path).read_text(encoding="utf-8"))
    for entry in scene.get("blocks", []) if isinstance(scene, dict) else []:
        if isinstance(entry, dict) and "/" in str(entry.get("block")):
            entry["block"] = str((Path(path).parent/entry["block"]).resolve())
    return scene


def read(source):
    """Accept a path or an already parsed scene and return a checked copy."""
    scene = json.loads(json.dumps(source)) if isinstance(source, dict) else parse(source)
    from .checks import validate
    problems = validate(scene)
    if problems:
        raise ValueError("Scene file: " + "; ".join(problems))
    return scene


def numbers(value, n):
    """Whether this is a list of n finite numbers."""
    return (isinstance(value, list) and len(value) == n
            and all(type(v) in (int, float) and np.isfinite(v) for v in value))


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
    waiting = list(enumerate(scene.get("blocks", [])))
    while ready := [(i, entry) for i, entry in waiting if entry.get("on") is None or entry["on"] in out]:
        for i, entry in ready:
            _add_places(out, block_name(scene, i), entry)
        waiting = [item for item in waiting if item not in ready]
    return out


def _add_places(out, label, entry):
    x, y, z, yaw = pose(entry, out)
    c, s = np.cos(yaw), np.sin(yaw)
    for name, (u, v, w, *size) in make(entry).places().items():
        spot = (x+c*u-s*v, y+s*u+c*v, z+w, yaw, *size)
        out[f"{label}:{name}"] = spot
        if name == "top":
            out[label] = spot
        if name in entry.get("parts", {}):
            out[entry["parts"][name]] = spot


def make(entry):
    """The block that one entry of a scene file asks for."""
    return blocks.load(entry["block"])(**entry.get("options", {}))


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


def build(spec, scene, floor, origin):
    """Add the room and the blocks around the robot and its table."""
    scene = read(scene)
    base = scene.get("base")
    from . import joinery, environments
    before = set(spec.geoms)
    if base == "kitchen":
        joinery.build(spec, floor)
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
        parts = {part: engine_name(name) for part, name in entry.get("parts", {}).items()}
        made.append(blocks.place(spec, make(entry), engine_name(block_name(scene, i)), (x, y, z+floor), yaw,
                                 a.serial, parts))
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


def instances(scene, sim):
    """BDDL instance to engine name for everything a task can mention in this scene."""
    from ..predicates import _SCENE
    m = sim.model
    present = {m.body(i).name for i in range(m.nbody)} | {m.geom(i).name for i in range(m.ngeom)}
    present |= {m.site(i).name for i in range(m.nsite)} | {"agent"}
    out = {key: value for key, value in _SCENE.items() if value in present}
    for i, entry in enumerate(scene.get("blocks", [])):
        for name in (block_name(scene, i), *entry.get("parts", {}).values()):
            out[name] = engine_name(name)
    out |= {entry["name"]: engine_name(entry["name"]) for entry in scene.get("locations", [])}
    given = {value: key for key, value in out.items()}
    for path, block in sim.blocks.parts.items():
        name = given.get(path, path)
        out |= {name: path, **{f"{name}:{place}": f"{path}:{place}" for place in block.places()}}
    return out
