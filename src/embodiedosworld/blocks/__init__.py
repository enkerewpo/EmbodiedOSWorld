"""One folder describes one thing: its shape, its moving parts and how it works. See docs/blocks.md."""
from functools import lru_cache
import hashlib
import importlib.util
from itertools import count
import io
import json
import os
from pathlib import Path
import re
import tarfile
import urllib.request

import mujoco as mj
import numpy as np

from .. import _joinery
from .._joinery import Assembly

HERE = Path(__file__).parent
CACHE = Path(os.getenv("EMBODIEDOSWORLD_CACHE", Path.home()/".cache/embodiedosworld"))
ADDED = CACHE/"blocks"
LIMIT = 1 << 20  # Larger files stay outside the repository and are listed under "files".
# Copies of the files of accepted blocks, named by their SHA-256, for when an address stops working.
MIRROR = "https://github.com/enkerewpo/EmbodiedOSWorld/releases/download/assets/"
# `properties` and `actions` have the meaning of a W3C Web of Things Thing Description.
KEYS = ("schema", "description", "author", "license", "properties", "actions", "files")
# Segments of a digit: middle, then clockwise from the top.
_SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
             "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g", "E": "afged",
             "F": "afge", "P": "abfge", "H": "fbgec", "L": "fed", "U": "fbced"}
_BARS = {"a": (0, 1, 1), "b": (.5, .5, 0), "c": (.5, -.5, 0), "d": (0, -1, 1),
         "e": (-.5, -.5, 0), "f": (-.5, .5, 0), "g": (0, 0, 1)}


class Block:
    """Subclass this in a file of your own. Plain class attributes are the options of the block."""
    size = (1., 1., 1.)  # width, depth, height in meters. The front faces -y, the origin is on the floor.
    flat = False         # Other things may stand on it.
    files = {}           # Large files named in block.json: path to the downloaded copy.

    def __init__(self, **options):
        for key, value in options.items():
            if key not in self.options():
                raise ValueError(f"{type(self).__name__.lower()} has no option '{key}'. "
                                 f"Use {', '.join(self.options()) or 'none'}")
            setattr(self, key, value)
        self.state = {}
        self.time = 0.

    @classmethod
    def options(cls):
        found = {}
        for base in reversed(cls.__mro__[:-1]):
            if base is not Block:
                found.update({k: v for k, v in vars(base).items()
                              if k not in ("size", "flat", "files") and not k.startswith("_") and not k.isupper()
                              and isinstance(v, (bool, int, float, str, list, tuple, type(None)))})
        return found

    def places(self):
        """Areas where things can stand: name to (x, y, z, width, depth)."""
        return {}

    def build(self, a):
        raise NotImplementedError

    def step(self):
        """Runs every millisecond. Read buttons, set motors and lights, write self.state."""


class _Device:
    """Something that the behavior can read or set. The addresses are known once the model is compiled."""

    def bind(self, model, data):
        self.data = data
        joint = model.joint(self.name)
        self.q, self.v = joint.qposadr[0], joint.dofadr[0]

    def update(self):
        pass


class Button(_Device):
    """A spring-loaded cap that a finger has to push in."""
    travel = .005

    def __init__(self, name, light):
        self.name, self.light, self.down, self.pressed = name, light, False, False

    def update(self):
        depth, before = self.data.qpos[self.q], self.down
        # Two thresholds, so that a trembling finger counts once.
        self.down = depth > (.0015 if before else .003)
        self.pressed = self.down and not before


class Switch(_Device):
    """A part that is either in sight or hidden. It moves, so every renderer and recording shows it."""

    def __init__(self, name, travel):
        self.name, self.travel, self.on = name, travel, False

    def update(self):
        self.data.qpos[self.q] = self.travel if self.on else 0.
        self.data.qvel[self.v] = 0.


class Display:
    def __init__(self, switches):
        self._switches = switches

    def show(self, value):
        for key, switch in self._switches.items():
            switch.on = key == str(value)


class Motor(_Device):
    """Follows `target` with limited speed, acceleration and force."""

    def __init__(self, name, speed, acceleration, start):
        self.name, self.speed, self.acceleration = name, speed, acceleration
        self.target = self._at = start
        self._rate = 0.

    def bind(self, model, data):
        super().bind(model, data)
        self._ctrl = model.actuator(self.name).id
        data.qpos[self.q] = data.ctrl[self._ctrl] = self._at
        self._dt = model.opt.timestep

    @property
    def position(self):
        return self.data.qpos[self.q]

    @property
    def arrived(self):
        return self._at == self.target and abs(self.position-self.target) < .004

    @property
    def braking(self):
        """Distance needed to stop from the present speed, plus a small margin."""
        return self._rate**2/(2*self.acceleration)+.02

    @property
    def blocked(self):
        """Something keeps the part from following. The motor only pushes with its set force."""
        return abs(self.position-self._at) > .02

    def update(self):
        gap = self.target-self._at
        fastest = min(self.speed, np.sqrt(2*self.acceleration*abs(gap)))
        rate = np.sign(gap)*fastest
        change = self.acceleration*self._dt
        self._rate = np.clip(rate, self._rate-change, self._rate+change)
        step = self._rate*self._dt
        if abs(gap) <= max(abs(step), 1e-5):
            self._at, self._rate = self.target, 0.
        else:
            self._at += step
        self.data.ctrl[self._ctrl] = self._at

    def stop(self):
        """Give up on the target and stay where the part is now."""
        self._at = self.target = float(self.position)
        self._rate = 0.


class Belt(_Device):
    """A surface that keeps moving by `speed` and repeats every `pitch` meters, such as steps or a belt."""

    def __init__(self, name, pitch, speed):
        self.name, self.pitch, self.speed = name, pitch, speed
        self._at = 0.

    def bind(self, model, data):
        super().bind(model, data)
        self._dt = model.opt.timestep

    def update(self):
        self._at = (self._at+self.speed*self._dt) % self.pitch
        self.data.qpos[self.q], self.data.qvel[self.v] = self._at, self.speed


class Sensor:
    """Tells whether a robot or a loose object is inside a box."""

    def __init__(self, name):
        self.name = name

    def bind(self, model, data):
        self._site = data.site(self.name)
        self._half = model.site(self.name).size
        free = [model.jnt_bodyid[j] for j in range(model.njnt)
                if model.jnt_type[j] == mj.mjtJoint.mjJNT_FREE or model.joint(j).name == "base_x"]
        self._bodies, self._data = np.array(free, int), data

    def update(self):
        pass

    @property
    def occupied(self):
        local = (self._data.xpos[self._bodies]-self._site.xpos) @ self._site.xmat.reshape(3, 3)
        return bool((abs(local) < self._half).all(axis=1).any())


class Builder(Assembly):
    """The shapes of `Assembly` plus the devices. Coordinates are those of the block, in meters."""

    def __init__(self, spec, body, origin, serial, rename, devices, inner):
        super().__init__(spec, body, origin, serial, rename)
        self.devices, self.inner = devices, inner

    def _child(self, body, origin):
        return Builder(self.spec, body, origin, self.serial, self.rename, self.devices, self.inner)

    def solid(self, finish, kind, size, **kwargs):
        # The parts of one block never push each other. Robots and objects push all of them.
        kwargs = {"contype": 0, "conaffinity": 1, **kwargs}
        super().solid(finish, kind, size, **kwargs)

    def _moving(self, name, xyz, joint, **kwargs):
        name = self.rename(name)
        body = self.body.add_body(name=name, pos=np.subtract(xyz, self.origin), gravcomp=1)
        body.add_joint(name=name, type=joint, limited=True, **kwargs)
        self.spec.add_exclude(bodyname1=name, bodyname2="world")
        return name, self._child(body, np.array(xyz, float))

    def part(self, name, xyz, axis=None, limit=1.59, slide=False):
        """A fixed part, or one that swings or slides when it is pulled."""
        made = super().part(name, np.array(xyz, float), axis, limit, slide)
        return self._child(made.body, made.origin)

    def turned(self, xyz, turn):
        """Build the next shapes at `xyz`, turned by `turn` degrees seen from above, around a new zero."""
        half = np.deg2rad(turn)/2
        body = self.body.add_body(pos=np.subtract(xyz, self.origin), quat=[np.cos(half), 0, 0, np.sin(half)])
        return self._child(body, np.zeros(3))

    def motor(self, name, xyz, axis, limits, speed=.4, force=200, acceleration=.8, start=0., turns=False,
              stiffness=None):
        """A part moved by a motor, which slides in meters or turns in radians. Returns (part, motor)."""
        kind = mj.mjtJoint.mjJNT_HINGE if turns else mj.mjtJoint.mjJNT_SLIDE
        span = np.degrees(limits) if turns and self.spec.compiler.degree else limits
        name, child = self._moving(name, xyz, kind, axis=axis, range=list(span), armature=1.)
        a = self.spec.add_actuator(name=name, target=name, trntype=mj.mjtTrn.mjTRN_JOINT)
        a.set_to_position(kp=stiffness or 60*force, dampratio=1)
        a.forcelimited, a.forcerange = True, [-force, force]
        device = Motor(name, speed, acceleration, start)
        self.devices.append(device)
        return child, device

    def switch(self, name, xyz, offset):
        """A part that jumps by `offset` when it is on. Returns (part, switch)."""
        travel = float(np.linalg.norm(offset))
        name, child = self._moving(name, xyz, mj.mjtJoint.mjJNT_SLIDE, axis=np.divide(offset, travel),
                                   range=[0, travel], armature=.01)
        device = Switch(name, travel)
        self.devices.append(device)
        return child, device

    def belt(self, name, xyz, along, pitch, speed):
        """A part that carries things along a direction. Returns (part, belt)."""
        along = np.divide(along, np.linalg.norm(along))
        name, child = self._moving(name, xyz, mj.mjtJoint.mjJNT_SLIDE, axis=along, range=[0, pitch], armature=500)
        child.body.joints[0].limited = False
        device = Belt(name, pitch, speed)
        self.devices.append(device)
        return child, device

    def sensor(self, name, xyz, dims):
        """A box that notices robots and loose objects."""
        name = self.rename(name)
        self.body.add_site(name=name, type=mj.mjtGeom.mjGEOM_BOX, rgba=[0]*4,
                           pos=np.subtract(xyz, self.origin), size=np.array(dims)/2)
        device = Sensor(name)
        self.devices.append(device)
        return device

    def wall(self, finish, x, y, z, holes=()):
        """Boxes that fill the ranges x, y and z except `holes`, each given as two ranges.

        The thinnest direction is the one that the holes go through.
        """
        ranges = [x, y, z]
        through = int(np.argmin([hi-lo for lo, hi in ranges]))
        u, v = (i for i in range(3) if i != through)
        cuts = [sorted({*ranges[i], *(min(max(c, ranges[i][0]), ranges[i][1]) for h in holes for c in h[k])})
                for k, i in enumerate((u, v))]
        for v0, v1 in zip(cuts[1], cuts[1][1:]):
            run = None
            for u0, u1 in (*zip(cuts[0], cuts[0][1:]), (None, None)):
                solid = u0 is not None and not any(
                    h[0][0] < (u0+u1)/2 < h[0][1] and h[1][0] < (v0+v1)/2 < h[1][1] for h in holes)
                if solid:
                    run = (run[0] if run else u0, u1)
                elif run:
                    box = [None]*3
                    box[through], box[u], box[v] = ranges[through], run, (v0, v1)
                    self.box(finish, [sum(r)/2 for r in box], [r[1]-r[0] for r in box])
                    run = None

    def finish(self, name, color=(1, 1, 1), rough=.6, metal=0., tile=1., glow=False, **maps):
        """Define a finish. `color` is linear RGB or an image file.

        `maps` are image files for roughness and normal. An image covers `tile` meters. Returns the name to use.
        """
        name = f"{'lit_' if glow else ''}{name}"
        if isinstance(color, (str, Path)):
            maps, color = dict(maps, color=color), (1, 1, 1)
        _joinery.FINISH[name] = (tuple(color), rough, metal)
        if maps:
            _joinery.MAPS[name] = (maps, tile)
        return name

    def picture(self, file, xyz, width, height, glow=False):
        """An image on a face that looks along -y: a label, a menu or, with `glow`, a screen."""
        file = Path(file)
        maps = dict(color=file, emissive=file) if glow else dict(color=file)
        name = self.finish(f"picture_{file.parent.name}_{file.stem}", tile=.85, glow=glow, **maps)
        x, y, z = xyz
        corners = [(x+sx*width/2, y+depth, z+sz*height/2) for depth in (0, .001)
                   for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        faces = [(0, 1, 2), (0, 2, 3), (5, 4, 7), (5, 7, 6)]
        for i in range(4):
            j = (i+1) % 4
            faces += [(i, i+4, j+4), (i, j+4, j)]
        self.mesh(name, corners, faces, [(0, 1), (1, 1), (1, 0), (0, 0)]*2)

    def scan(self, files, path, xyz=(0, 0, 0), scale=1., turn=0.):
        """A model from a glTF file named in block.json. It does not collide, see `collide`."""
        from .. import _gltf
        yaw = np.deg2rad(turn)
        for index, (key, p, n, uv, f) in enumerate(_gltf.read(path, tuple(sorted(files.items())))):
            name = f"scan_{path}_{index}_{scale}"
            if self.spec.mesh(name) is None:
                self.spec.add_mesh(name=name, uservert=(scale*p).ravel(), usernormal=n.ravel(), usertexcoord=uv.ravel(),
                                   userface=f.ravel(), maxhullvert=32, inertia=mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX)
            self.body.add_geom(name=f"scan:{key}:{next(self.serial)}", type=mj.mjtGeom.mjGEOM_MESH, meshname=name,
                               pos=np.subtract(xyz, self.origin), quat=[np.cos(yaw/2), 0, 0, np.sin(yaw/2)],
                               rgba=[.55, .52, .47, 1], contype=0, conaffinity=0, mass=0)

    def collide(self, xyz, dims):
        """An invisible solid box, for the shape of a scan."""
        self.body.add_geom(type=mj.mjtGeom.mjGEOM_BOX, pos=np.subtract(xyz, self.origin), size=np.array(dims)/2,
                           rgba=[0]*4, contype=0, conaffinity=1)

    def light(self, name, xyz, size, color="white", round=False):
        """A lamp on a face that looks along -y. `size` is (width, height), or the radius if `round`."""
        part, device = self.switch(name, xyz, (0, -.004, 0))
        x, y, z = xyz
        free = dict(contype=0, conaffinity=0, mass=1e-4)
        # The dark glass stays. The bright one waits 1 mm behind it.
        for where, finish, thick, shift in ((self, "lens", .002, -.001), (part, "lit_"+color, .001, .0015)):
            if round:
                where.solid(finish, mj.mjtGeom.mjGEOM_CYLINDER, [size, thick/2, 0],
                            pos=np.array((x, y+shift, z))-where.origin, quat=[.7071068, .7071068, 0, 0], **free)
            else:
                where.box(finish, (x, y+shift, z), (size[0], thick, size[1]), **free)
        return device

    def button(self, name, xyz, label=None, radius=.016, color="white", finish="nickel"):
        """A push button on a face that looks along -y, with a lit ring.

        `label` is text beside the button, or 'up' or 'down' for an arrow on it."""
        x, y, z = xyz
        collar = np.clip(radius/3, .0025, .006)
        thick = collar+.0085  # fully pressed, the cap still stands 1 mm out of the ring
        self.solid("iron", mj.mjtGeom.mjGEOM_CYLINDER, [1.35*radius, collar/2, 0],
                   pos=np.array((x, y-collar/2, z))-self.origin, quat=[.7071068, .7071068, 0, 0],
                   contype=0, conaffinity=0, mass=1e-4)
        ring = self.light(name+"_light", (x, y-collar, z), 1.3*radius, color, round=True)
        name, cap = self._moving(name, xyz, mj.mjtJoint.mjJNT_SLIDE, axis=[0, 1, 0],
                                 range=[0, Button.travel], stiffness=500, damping=4, armature=.02)
        cap.solid(finish, mj.mjtGeom.mjGEOM_CYLINDER, [radius, thick/2, 0],
                  pos=[0, -thick/2, 0],
                  quat=[.7071068, .7071068, 0, 0], mass=.01, solref=[.004, 1])
        if label in ("up", "down"):
            cap.text(label, (x, y-thick, z), 1.1*radius, "iron")
        elif label is not None:
            self.text(str(label), (x-radius-.032, y, z), .026)
        device = Button(name, ring)
        self.devices.append(device)
        return device

    def text(self, text, xyz, height, finish="marking", spacing=.85):
        """Digits, a few letters, 'up' or 'down' on a face that looks along -y."""
        x, y, z = xyz
        free = dict(contype=0, conaffinity=0, mass=1e-4)
        if text in ("up", "down"):
            sign = 1 if text == "up" else -1
            for side in (-1, 1):
                tilt = side*sign*np.pi/8
                self.box(finish, (x+side*height*.24, y-.001, z), (height*.17, .002, height*.8),
                         quat=[np.cos(-tilt), 0, np.sin(-tilt), 0], **free)
            return
        for i, char in enumerate(text):
            cx = x+(i-(len(text)-1)/2)*height*spacing
            for key in _SEGMENTS[char]:
                u, v, flat = _BARS[key]
                long, thin = height*.46, height*.13
                self.box(finish, (cx+u*height*.5, y-.001, z+v*height*.5),
                         (long if flat else thin, .002, thin if flat else long), **free)

    def display(self, name, xyz, values, height=.05, color="amber"):
        """Shows one of `values` at a time, on a face that looks along -y."""
        x, y, z = xyz
        wide = height*(.85*max(len(str(v)) for v in values)+.5)
        self.box("lens", (x, y-.001, z), (wide, .002, height*1.7), contype=0, conaffinity=0, mass=1e-4)
        switches = {}
        for value in map(str, values):
            part, switches[value] = self.switch(f"{name}_{value}", (x, y+.003, z), (0, -.006, 0))
            part.text(value, (x, y+.003, z), height, "lit_"+color)
        return Display(switches)

    def block(self, kind, at, turn=0., name=None, **options):
        """Use another block inside this one. Its behavior runs too."""
        made = load(kind)(**options)
        name = name or kind
        holder = self.turned((*at, 0.) if len(at) == 2 else at, turn)
        holder.rename = lambda part: self.rename(f"{name}:{part}")
        construct(made, holder)
        made.name, made.path = name, self.rename(name)
        self.inner.append(made)
        return made


def construct(block, builder):
    block.build(builder)
    for name, (x, y, z, width, depth) in block.places().items():
        builder.body.add_site(name=builder.rename(name), type=mj.mjtGeom.mjGEOM_BOX, rgba=[0]*4,
                              pos=np.array((x, y, z+1.))-builder.origin, size=[width/2, depth/2, 1.1])


def place(spec, block, name, xyz, yaw, serial, names):
    """Put one block into the world. Returns every block with behavior, inner ones included."""
    body = spec.worldbody.add_body(name=name, pos=xyz, quat=[np.cos(yaw/2), 0, 0, np.sin(yaw/2)])
    devices, inner = [], []
    a = Builder(spec, body, np.zeros(3), serial, lambda part: names.get(part, f"{name}:{part}"), devices, inner)
    construct(block, a)
    block.name = block.path = name
    block.inner, block.devices = inner, devices
    return block


class Running:
    """The blocks of one simulation, ready to step."""

    def __init__(self, blocks, model, data):
        self.blocks = {b.name: b for b in blocks}
        self._devices = [d for b in blocks for d in b.devices]
        self._all = [b for top in blocks for b in (*top.inner, top)]
        self.parts = {b.path: b for b in self._all}  # inner blocks too, such as office:elevator
        self._data = data
        for device in self._devices:
            device.bind(model, data)

    def __getitem__(self, name):
        return self.blocks[name]

    def step(self):
        buttons = [d for d in self._devices if isinstance(d, Button)]
        for device in buttons:
            device.update()
        for block in self._all:
            block.time = self._data.time
            block.step()
        for device in self._devices:
            if not isinstance(device, Button):
                device.update()


def kinds():
    """Blocks that can be used by name: those of EmbodiedOSWorld and those added on this machine."""
    return sorted({p.parent.name for root in (HERE, ADDED) for p in root.glob("*/block.json")})


def manifest(kind):
    """The block.json of a block. A single .py file has none."""
    folder = _folder(kind)
    if folder.suffix == ".py":
        return {}
    data = json.loads((folder/"block.json").read_text())
    problems = [f"unknown key '{k}'" for k in sorted(data.keys() - set(KEYS))]
    problems += [f"missing '{k}'" for k in KEYS[:4] if not data.get(k)]
    if data.get("schema") != "block.v1":
        problems.append('set "schema" to "block.v1"')
    for name, action in data.get("actions", {}).items():
        if not {"description", "result"} <= action.keys() <= {"description", "result", "within"}:
            problems.append(f"action '{name}' has 'description', 'result' and optionally 'within' seconds")
    for f in data.get("files", []):
        if f.keys() - {"author"} != {"path", "url", "sha256", "license"} or not f["url"].startswith("https://"):
            problems.append("a file has 'path', an https 'url', 'sha256', 'license' and optionally 'author'")
    problems += [f"{p.name} is larger than 1 MB. List it under 'files' instead"
                 for p in folder.iterdir() if p.stat().st_size > LIMIT]
    if problems:
        raise ValueError(f"{folder/'block.json'}: {'; '.join(problems)}")
    return data


def _folder(kind):
    path = Path(kind)
    if path.suffix == ".py" and path.is_file() or (path/"block.json").is_file():
        return path
    for root in (HERE, ADDED):
        if (root/kind/"block.json").is_file():
            return root/kind
    raise ValueError(f"unknown block '{kind}'. Use {', '.join(kinds())}, the path of a .py file, "
                     "or a folder with block.json")


def fetch(entry):
    """Download one large file of a block once, and refuse it if its SHA-256 differs."""
    target = CACHE/"files"/entry["sha256"]/Path(entry["path"]).name
    if not target.is_file():
        for url in (entry["url"], MIRROR+entry["sha256"]):
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        url, headers={"User-Agent": "embodiedosworld"}), timeout=60) as response:
                    data = response.read()
            except OSError as exc:
                problem = f"cannot be downloaded ({exc})"
                continue
            if hashlib.sha256(data).hexdigest() == entry["sha256"]:
                break
            problem = "does not have the SHA-256 in block.json"
        else:
            raise ValueError(f"{entry['url']} {problem}")
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(f".{os.getpid()}")
        part.write_bytes(data)
        part.replace(target)
    return target


def add(address):
    """Install a block from GitHub: github.com/<owner>/<repository>/<folder>@<tag or commit>.

    A block contains Python that runs in the simulator, so a scene file never installs one by itself.
    """
    found = re.fullmatch(r"(?:https://)?github\.com/([\w.-]+)/([\w.-]+)((?:/[\w.-]+)*)@([\w./-]+)", address)
    if not found or ".." in address:
        raise ValueError("write github.com/<owner>/<repository>/<folder>@<tag or commit>")
    owner, repository, folder, version = found.groups()
    name = Path(folder or repository).name
    if (HERE/name).is_dir():
        raise ValueError(f"EmbodiedOSWorld already has a block named '{name}'")
    url = f"https://codeload.github.com/{owner}/{repository}/tar.gz/{version}"
    with urllib.request.urlopen(url, timeout=60) as response:
        archive = tarfile.open(fileobj=io.BytesIO(response.read()))
    small = {}
    for member in archive.getmembers():
        path = Path(member.name)
        if member.isfile() and "/".join(("", *path.parts[1:-1])) == folder and member.size < LIMIT:
            small[path.name] = archive.extractfile(member).read()
    if not {"block.json", "block.py"} <= small.keys():
        raise ValueError(f"{address} has no block.json and block.py")
    target = ADDED/name
    target.mkdir(parents=True, exist_ok=True)
    for file, data in small.items():
        (target/file).write_bytes(data)
    (target/"source.txt").write_text(address+"\n")
    load.cache_clear()
    load(name)
    return name


@lru_cache(maxsize=None)
def load(kind):
    """The class of a block: a name, a folder with block.json, or a .py file."""
    folder = _folder(kind)
    path = folder if folder.suffix == ".py" else folder/"block.py"
    label = folder.stem
    spec = importlib.util.spec_from_file_location(f"embodiedosworld.blocks._{label}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = [v for v in vars(module).values() if isinstance(v, type) and issubclass(v, Block)
             and v.__module__ == module.__name__]
    if len(found) != 1:
        raise ValueError(f"{path} must define exactly one subclass of Block, not {len(found)}")
    found[0].files = {f["path"]: fetch(f) for f in manifest(kind).get("files", [])}
    return found[0]


def describe(kind):
    """What a scene author needs to know about a block."""
    cls, data = load(kind), manifest(kind)
    block = cls()
    out = dict(about=data.get("description") or (cls.__doc__ or "").strip().split("\n")[0], size=list(block.size),
               options=json.loads(json.dumps(cls.options())))
    if block.places():
        out["places"] = sorted(block.places())
    if "properties" in data:
        out["properties"] = data["properties"]
    if "actions" in data:
        out["actions"] = {name: action["description"] for name, action in data["actions"].items()}
    return out


def catalog():
    return {kind: describe(kind) for kind in kinds()}
