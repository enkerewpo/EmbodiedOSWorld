"""Check and try your own scenes and tasks. See docs/author.md."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

import mujoco as mj
import numpy as np

from .scenes import files
from .scenes.checks import validate
from .blocks import Belt

SETTLE = 1000
HOLD = 200


def assets():
    """Everything a scene file can contain, ready to print as JSON."""
    def surface(s):
        return dict(size=[s.width, s.depth], height=s.z)

    furniture = {}
    for name, f in files.FURNITURE.items():
        furniture[name] = entry = dict(about=f.text, size=list(f.size))
        if f.surface:
            entry["surface"] = surface(f.surface)
        if f.parts:
            entry["parts"] = {part: dict(about=text, **({"surface": surface(s)} if s else {}))
                              for part, (text, s) in f.parts.items()}
    objects = {name: dict(about=o.text, size=list(o.size), **({"color": list(files.COLORS)} if o.color else {}))
               for name, o in files.ITEMS.items()}
    return dict(base=list(files.BASES), floor=list(files.FLOORS), walls=list(files.SIDES),
                ground=list(files.GROUNDS), blocks=files.blocks.catalog(), furniture=furniture, objects=objects)


def _label(names, name):
    name = name.removesuffix("_case")
    return next((key for key, value in names.items() if value == name), name)


def _readable(text, names):
    """Write a condition with the names from the scene file."""
    back = {value.removesuffix("_case"): key for key, value in names.items()}
    return re.sub(r"[\w.]+", lambda word: back.get(word[0], word[0]), text.replace("?", ""))


def _overlaps(sim, names, room):
    """Solid furniture that sinks into other furniture, a wall, the table or the robot."""
    m, d = sim.model, sim.data
    solid = [i for i in range(m.ngeom) if (m.geom_contype[i] or m.geom_conaffinity[i])
             and m.geom_type[i] != mj.mjtGeom.mjGEOM_PLANE]
    root = m.body_rootid[m.geom_bodyid]
    free = {i for i in range(m.nbody) if m.body_dofnum[i] == 6}
    own = {m.body(i).name: i for i in range(m.nbody)}
    robot = own[sim.robot.base]
    pieces = {root[i] for i in solid if root[i] and root[i] not in free
              and m.body_parentid[root[i]] == 0 and m.body(root[i]).name in sim.furniture}
    reach, found = m.geom_rbound, {}
    others = np.array([j for j in solid if root[j] not in free])
    piece = np.isin(root[others], list(pieces))
    for i in solid:
        if root[i] not in pieces:
            continue
        far = np.linalg.norm(d.geom_xpos[others]-d.geom_xpos[i], axis=1) > reach[others]+reach[i]
        for j in others[~far & (root[others] != root[i]) & ~(piece & (others < i))]:
            depth = -mj.mj_geomDistance(m, d, i, j, .01, None)
            if depth > .006:
                other = ("the robot" if root[j] == m.body_rootid[robot] else
                         _label(names, m.body(root[j]).name) if root[j] else
                         ("a wall" if room else "a wall or built-in furniture") if m.geom(j).name.startswith(("fixture:", "haven:")) else
                         "the robot's table")
                pair = (_label(names, m.body(root[i]).name), other)
                found[pair] = max(depth, found.get(pair, 0))
    return [f"{a} overlaps {b} by {100*depth:.0f} cm. Move it." for (a, b), depth in found.items()]


def _blocked(sim, names):
    """Doors and drawers that hit something before they are fully open."""
    m, d = sim.model, sim.data
    start, out = d.qpos.copy(), []
    for key, name in names.items():
        if mj.mj_name2id(m, mj.mjtObj.mjOBJ_JOINT, name) < 0:
            continue
        joint = m.joint(name)
        if joint.type[0] not in (mj.mjtJoint.mjJNT_HINGE, mj.mjtJoint.mjJNT_SLIDE):
            continue
        for part in (.25, .5, .75, .9):
            d.qpos[:] = start
            d.qpos[joint.qposadr[0]] = joint.range[0]+part*np.ptp(joint.range)
            mj.mj_forward(m, d)
            hits = {m.geom_bodyid[g] for c in d.contact if c.dist < -.002
                    and joint.bodyid[0] in m.geom_bodyid[c.geom] for g in c.geom} - {joint.bodyid[0]}
            hits = {b for b in hits if m.body_parentid[joint.bodyid[0]] != b and m.body_dofnum[b] != 6}
            if hits:
                body = m.body(min(hits)).name
                out.append(f"{key} hits {_label(names, body) if body != 'world' else 'a wall or a table'} "
                           f"when it is {round(100*part)}% open. Leave more room.")
                break
    d.qpos[:] = start
    mj.mj_forward(m, d)
    return out


def _reach(sim, name):
    """Can a fixed arm bring its open gripper down over this object?"""
    from .predicates import Predicates
    corners = Predicates(sim)._corners(name)
    low, high = corners.min(axis=0), corners.max(axis=0)
    target = np.r_[(low+high)[:2]/2, max(high[2]-.02, low[2]+.01)]
    far = np.linalg.norm(target[:2]-sim.data.body(sim.robot.base).xpos[:2])
    if far > 1.:
        return False, far
    try:
        sim.arm.move_tcp(target, sim.arm.get_tcp_pose()[1], blocking=False)
        return True, far
    except ValueError:
        return False, far
    finally:
        sim._motion = iter(())


def _outlines(sim):
    """Footprint of everything that stands in the room and is not in the scene file."""
    from scipy.spatial import ConvexHull
    m, d = sim.model, sim.data
    floor = m.geom("floor").pos[2]
    root = m.body_rootid[m.geom_bodyid]
    skip = sim.furniture | {m.body(m.body_rootid[m.body(sim.robot.base).id]).name}
    for i in range(m.ngeom):
        body, name = m.body(root[i]).name, m.geom(i).name
        if m.body_dofnum[root[i]] == 6 or body in skip or name in ("table", "floor", "bench"):
            continue
        if m.geom_type[i] == mj.mjtGeom.mjGEOM_MESH:
            mesh = m.geom_dataid[i]
            start = m.mesh_vertadr[mesh]
            points = m.mesh_vert[start:start+m.mesh_vertnum[mesh]]
        elif m.geom_type[i] == mj.mjtGeom.mjGEOM_BOX:
            points = m.geom_size[i]*np.array(np.meshgrid(*[[-1, 1]]*3)).reshape(3, -1).T
        else:
            continue
        points = points@d.geom_xmat[i].reshape(3, 3).T+d.geom_xpos[i]
        if points[:, 2].max() < floor+.08 or points[:, 2].min() > floor+1.8 or np.ptp(points[:, :2], axis=0).min() < .004:
            continue
        label = re.sub(r"_\d+$", "", name.split(":")[1]) if name.startswith("haven:") else ""
        yield points[ConvexHull(points[:, :2]).vertices, :2], label.replace("_", " ")


def plan(scene, sim, path):
    """A labeled floor plan, because a single camera hides things."""
    from PIL import Image, ImageDraw

    surfaces = files.surfaces_of(scene, _station(sim))
    if "ground" in scene:
        corners = [(0, 0)]
        for entry in scene.get("blocks", []):
            x, y, _, yaw = files.pose(entry, surfaces)
            w, d, _ = files.blocks.load(entry["block"])(**entry.get("options", {})).size
            c, s = np.cos(yaw), np.sin(yaw)
            corners += [(x+c*u-s*v, y+s*u+c*v) for u in (-w/2, w/2) for v in (-d/2, d/2)]
        low, high = np.min(corners, axis=0)-1, np.max(corners, axis=0)+1
        room = dict(x=[low[0], high[0]], y=[low[1], high[1]])
    else:
        room = scene.get("room") or dict(x=[-3.5, 3.5], y=[-3.5, 6.6 if scene["base"] != "kitchen" else 1.8])
    (x0, x1), (y0, y1) = room["x"], room["y"]
    scale = 1000/max(x1-x0, y1-y0)
    image = Image.new("RGB", (round((x1-x0)*scale)+80, round((y1-y0)*scale)+80), "white")
    pen = ImageDraw.Draw(image)

    def at(x, y):
        return 40+(x-x0)*scale, 40+(y1-y)*scale

    def patch(x, y, yaw, w, d, fill, label):
        c, s = np.cos(yaw), np.sin(yaw)
        pen.polygon([at(x+c*u-s*v, y+s*u+c*v) for u, v in
                     ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))], fill=fill, outline="#333333")
        front = at(x+s*d/2, y-c*d/2)
        pen.ellipse([front[0]-4, front[1]-4, front[0]+4, front[1]+4], fill="#333333")
        pen.text(at(x, y), label, anchor="mm", fill="black", font_size=15)

    pen.rectangle([*at(x0, y1), *at(x1, y0)], outline="black", width=4)
    every = 5 if max(x1-x0, y1-y0) > 20 else 1
    for i in range(every*int(np.ceil(x0/every)), int(x1)+1, every):
        pen.line([*at(i, y0), *at(i, y1)], fill="#dddddd")
        pen.text((at(i, y0)[0], at(i, y0)[1]+8), f"x={i}", anchor="mt", fill="#666666", font_size=15)
    for i in range(every*int(np.ceil(y0/every)), int(y1)+1, every):
        pen.line([*at(x0, i), *at(x1, i)], fill="#dddddd")
        pen.text((4, at(x0, i)[1]), f"y={i}", anchor="lm", fill="#666666", font_size=15)
    if "base" in scene:
        for points, label in _outlines(sim):
            spots = [at(*p) for p in points]
            pen.polygon(spots, fill="#d9d9d9", outline="#aaaaaa")
            if label and not label.endswith((" pot", " legs", " pillow")):
                label = re.sub(r" \d\d( leaves)?$", "", label)
                pen.text(np.mean(spots, axis=0).tolist(), label, anchor="mm", fill="#555555", font_size=12)
    for i, entry in sorted(enumerate(scene.get("blocks", [])), key=lambda e: "on" in e[1]):
        x, y, _, yaw = files.pose(entry, surfaces)
        block = files.blocks.load(entry["block"])(**entry.get("options", {}))
        patch(x, y, yaw, *block.size[:2], "#eeeeee" if block.flat else "#d5e2ec", files.block_name(scene, i))
    for entry in sorted(scene.get("furniture", []), key=lambda e: "on" in e):
        x, y, _, yaw = files.pose(entry, surfaces)
        w, d, _ = files.FURNITURE[entry["asset"]].size
        patch(x, y, yaw, w, d, "#cfe3dc" if entry["asset"] != "rug" else "#f3efe4",
              entry.get("name", entry["asset"]))
    if "table.n.02_1" in surfaces:
        x, y, *_ = surfaces["table.n.02_1"]
        patch(x, y, np.pi/2, .72, .47, "#e7d3b5", "")
    base = sim.data.body(sim.robot.base).xpos
    cx, cy = at(*base[:2])
    pen.ellipse([cx-11, cy-11, cx+11, cy+11], fill="#20614f")
    if sim.base is None:
        r = .75*scale
        pen.ellipse([cx-r, cy-r, cx+r, cy+r], outline="#20614f", width=2)
    for entry in scene.get("objects", []):
        x, y, *_ = files.pose(entry, surfaces)
        u, v = at(x, y)
        pen.ellipse([u-5, v-5, u+5, v+5], fill="#b3412e")
        pen.text((u+8, v), entry["name"], anchor="lm", fill="#b3412e", font_size=13)
    image.save(path)


def _station(sim):
    if mj.mj_name2id(sim.model, mj.mjtObj.mjOBJ_GEOM, "table") < 0:
        return 0, 0, 0
    table, floor = sim.model.geom("table"), sim.model.geom("floor")
    return table.pos[0], table.pos[1], table.pos[2]+table.size[2]-floor.pos[2]


def _robot(scene, name):
    """The robot asked for, or one that suits the scene: streets need one that drives."""
    return name or ("tiago" if "ground" in scene else "panda")


def _simulation(scene, robot):
    from .sdk import Simulation
    sim = Simulation(robot, scene=scene)
    sim.furniture = {files.engine_name(e.get("name", f"{e['asset']}_{i}")) +
                     ("_case" if files.FURNITURE[e["asset"]].main else "")
                     for i, e in enumerate(scene.get("furniture", []))}
    sim.furniture |= {files.block_name(scene, i) for i in range(len(scene.get("blocks", [])))}
    return sim


def check_task(sim, scene, path):
    """Load a BDDL task and compare it with the settled scene."""
    from .predicates import Predicates, load_task
    names = files.instances(scene, sim)
    try:
        task = load_task(path)
    except Exception as exc:
        return None, [f"{path}: {exc}"], []
    missing = [key for key in task.bindings if key not in names]
    if missing:
        return None, [f"{path}: {', '.join(missing)} not in the scene. Names are {', '.join(sorted(names))}"], []
    state = Predicates(sim)
    problems, notes = [], []
    try:
        start, goal = ({_readable(atom, names): ok for atom, ok in task.checks(state, initial=first).items()}
                       for first in (True, False))
    except Exception as exc:
        return None, [f"{path}: cannot evaluate a condition. {exc}"], []
    problems += [f"{path}: {atom} in :init is false in the scene" for atom, ok in start.items() if not ok]
    if all(goal.values()):
        problems.append(f"{path}: the goal is already met before the robot moves")
    notes += [f"goal at the start: {atom} is {'true' if ok else 'false'}" for atom, ok in goal.items()]
    return task, problems, notes


def check(source, robot=None, task=None, output=None):
    """Build a scene, let it settle and report problems in plain words."""
    try:
        scene = json.loads(Path(source).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return dict(ok=False, problems=[f"{source}: {exc}"], notes=[], names=[], pictures=[])
    problems = validate(scene)
    if problems:
        return dict(ok=False, problems=problems, notes=[], names=[], pictures=[])
    notes, pictures, robot = [], [], _robot(scene, robot)
    with _simulation(scene, robot) as sim:
        m, d = sim.model, sim.data
        names = files.instances(scene, sim)
        problems += _overlaps(sim, names, "room" in scene)
        loose = {files.engine_name(e["name"]): e for e in scene.get("objects", [])}
        for contact in d.contact:
            if contact.dist < -.004:
                pair = [m.body(m.geom_bodyid[g]).name for g in contact.geom]
                if loose.keys() & set(pair):
                    text = " and ".join(sorted(_label(names, p) if p != "world" else "a table" for p in pair))
                    problems.append(f"{text} start inside each other")
        before = {name: (d.body(name).xpos.copy(), d.body(name).xmat[8]) for name in loose}
        belts = {name for name, block in sim.blocks.blocks.items() if any(isinstance(x, Belt) for x in block.devices)}
        sim.step(SETTLE)
        for name, (where, upright) in before.items():
            body, label = d.body(name), loose[name]["name"]
            # A belt carries what lies on it, so only a fall counts there.
            axes = slice(2, 3) if loose[name]["on"].split(":")[0] in belts else slice(3)
            moved = np.linalg.norm((body.xpos-where)[axes])
            if moved > .02 or body.xmat[8] < upright-.05:
                problems.append(f"{label} does not stay on {loose[name]['on']}. It moved {100*moved:.0f} cm "
                                "in the first second")
        if not problems:
            problems += _blocked(sim, names)
            if sim.base is None:
                for name in loose:
                    try:
                        ok, far = _reach(sim, name)
                    except ImportError:
                        notes.append("reach was not checked, because mink is not installed")
                        break
                    notes.append(f"{loose[name]['name']}: {far:.2f} m from the {robot} base, "
                                 + ("can be grasped from above" if ok else "cannot be grasped from above"))
        if task is not None:
            _, more, about = check_task(sim, scene, task)
            problems += more
            notes += about
        if output is not None:
            from PIL import Image
            from .camera import Camera
            output = Path(output)
            output.mkdir(parents=True, exist_ok=True)
            for camera in ("observer", "external"):
                path = output/f"{camera}.png"
                Image.fromarray(Camera(sim, camera).render()).save(path)
                pictures.append(str(path))
            plan(scene, sim, output/"plan.png")
            pictures.append(str(output/"plan.png"))
    return dict(ok=not problems, problems=list(dict.fromkeys(problems)), notes=notes,
                names=sorted(names), pictures=pictures)


def attempt(source, task, solution, robot=None, output=None):
    """Run solve(sim, where) from a Python file, then score the goal for 200 ticks."""
    import imageio_ffmpeg
    from .camera import Camera
    from .predicates import Predicates

    scene = files.read(source)
    solve = runpy.run_path(str(solution))["solve"]
    robot = _robot(scene, robot)
    with _simulation(scene, robot) as sim:
        sim.step(SETTLE)
        goal, problems, _ = check_task(sim, scene, task)
        if problems:
            return dict(ok=False, problems=problems)
        video = None
        if output is not None:
            Path(output).mkdir(parents=True, exist_ok=True)
            cameras = [Camera(sim, name) for name in ("observer", "external")]
            size = f"{sum(c.width for c in cameras)}x{cameras[0].height}"
            path = Path(output)/"attempt.mp4"
            video = subprocess.Popen([
                imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", size, "-r", "25", "-i", "-", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
        tick = 0

        def record():
            nonlocal tick
            tick += 1
            if video is not None and tick % 40 == 0:
                mj.mj_forward(sim.model, sim.data)
                video.stdin.write(np.hstack([c.render() for c in cameras]).tobytes())

        def where(name):
            """Position of an object, named as in the scene file."""
            return sim.data.body(files.engine_name(name)).xpos.copy()

        sim.on_step = record
        error = None
        try:
            solve(sim, where)
            used = tick
            state = Predicates(sim)
            held = {}
            for _ in range(HOLD):
                sim.step()
                for atom, ok in goal.checks(state).items():
                    held[atom] = held.get(atom, True) and ok
        except Exception as exc:
            error, held, used = f"{type(exc).__name__}: {exc}", goal.checks(Predicates(sim)), tick
        finally:
            if video is not None:
                video.stdin.close()
                video.wait()
        names = files.instances(scene, sim)
        held = {_readable(atom, names): ok for atom, ok in held.items()}
        return dict(ok=error is None and all(held.values()), goal=held, seconds=used/1000,
                    **({"error": error} if error else {}), **({"video": str(path)} if video else {}))


def block(kind, output=None, options=None):
    """Build one block alone, press its buttons as block.json says and take pictures."""
    from .blocks import Button, load, manifest
    from .camera import Camera
    from .sdk import Simulation
    from PIL import Image

    made = load(kind)(**(options or {}))
    width, depth, height = made.size
    away = depth/2+max(1.2, depth/2)
    entry = dict(block=str(kind), name="it", at=[away+.8, 0], turn=-90, options=options or {})
    center, reach = np.array([away+.8, 0, height/2]), .62*np.linalg.norm(made.size)
    problems, notes, pictures = [], [], []

    def simulate(**camera):
        sim = Simulation("tiago", scene=dict(schema="scene.v1", ground="paving", blocks=[entry], **camera))
        sim.model.vis.map.znear = min(.05, .2*reach)/sim.model.stat.extent
        return sim

    with simulate() as sim:
        m, d = sim.model, sim.data
        body = m.body("it").id
        own = [g for g in range(m.ngeom) if m.body_rootid[m.geom_bodyid[g]] == body]
        low = np.min([d.geom_xpos[g]-_extent(m, d, g) for g in own], axis=0)
        high = np.max([d.geom_xpos[g]+_extent(m, d, g) for g in own], axis=0)
        real = (high-low)[[1, 0, 2]]
        for label, is_, says in zip(("width", "depth", "height"), real, made.size):
            if is_ > says+.05:
                problems.append(f"the {label} is {is_:.2f} m, but size says {says:.2f} m")
        sim.step(SETTLE)
        live = sim.blocks["it"]
        buttons = {x.name[3:]: x for x in live.devices if isinstance(x, Button)}
        for name, button in buttons.items():
            cap, hit = d.body(button.name), np.zeros(1, np.int32)
            way = cap.xmat.reshape(3, 3) @ m.joint(button.name).axis
            mj.mj_ray(m, d, cap.xpos-.15*way, way, None, 1, -1, hit)
            if m.geom_bodyid[hit[0]] != cap.id:
                problems.append(f"the button '{name}' is hidden behind another part")

        def state():
            inner = {f"{b.name}.{k}": v for b in live.inner for k, v in b.state.items()}
            return {**inner, **live.state}

        told = manifest(kind)
        for name, rule in told.get("properties", {}).items():
            value = state().get(name)
            if value is None or "enum" in rule and value not in rule["enum"]:
                problems.append(f"block.json describes the property '{name}', but the state is {state()}")
        for name, f in told.get("actions", {}).items():
            if name not in buttons:
                problems.append(f"block.json presses '{name}'. Buttons are {', '.join(sorted(buttons)) or 'none'}")
                continue
            # A fingertip pushes with a few newtons, so a stuck button fails here.
            joint = m.joint(buttons[name].name).dofadr[0]
            d.qfrc_applied[joint] = 4
            sim.step(150)
            d.qfrc_applied[joint] = 0
            for waited in range(round(100*f.get("within", 1))+1):
                if f["result"].items() <= state().items():
                    notes.append(f"{name}: {f['description']} ({waited/100:.1f} s)")
                    break
                sim.step(10)
            else:
                problems.append(f"{name} should lead to {f['result']}, but the state is {state()}")
        missing = sorted(buttons.keys())
        if missing and not told.get("actions"):
            notes.append(f"block.json describes none of the buttons: {', '.join(missing)}")
        if d.warning.number.any():
            problems.append("the simulation became unstable")
    if output is not None:
        output = Path(output)
        output.mkdir(parents=True, exist_ok=True)
        for view, way in (("front", (-1, -.45, .35)), ("side", (-.35, -1, .25)), ("back", (1, .5, .5))):
            eye = center+np.divide(way, np.linalg.norm(way))*reach*2.3
            eye[2] = max(eye[2], .1)
            with simulate(camera=dict(eye=eye.tolist(), target=center.tolist(), fov=36)) as sim:
                sim.step(SETTLE)
                Image.fromarray(Camera(sim, "observer").render()).save(output/f"{view}.png")
            pictures.append(str(output/f"{view}.png"))
    return dict(ok=not problems, problems=problems, notes=notes, pictures=pictures)


def _extent(m, d, geom):
    """Half sizes of a geom along the world axes."""
    middle, half = m.geom_aabb[geom, :3], m.geom_aabb[geom, 3:]
    turn = d.geom_xmat[geom].reshape(3, 3)
    return abs(turn) @ half+abs(turn @ middle)


def episode(source, task, text, output, robot=None, seconds=60):
    """Write an episode.v1 file for your own system."""
    output = Path(output)
    here = output.resolve().parent
    robot = _robot(json.loads(Path(source).read_text()), robot)
    source, task = (Path(os.path.relpath(Path(p).resolve(), here)).as_posix() for p in (source, task))
    ticks = round(1000*seconds)
    result = dict(schema="episode.v1", instance=f"{Path(source).stem}/{Path(task).stem}", scene=source,
                  robot=robot, seed=1, physics_hz=1000, settle_ticks=SETTLE, end_tick=ticks, decision_ticks=50,
                  camera_ticks=100, video_ticks=40, trace_ticks=20, task_ack_limit_ticks=500,
                  events=[dict(seq=1, tick=0, op="add", task="task", rev=1, text=text)],
                  checks=[{"for": "task@1", "final": task, "hold_ticks": HOLD}])
    output.write_text(json.dumps(result, indent=2)+"\n")
    return dict(ok=True, episode=str(output))


def main():
    from .robots import ROBOTS
    parser = argparse.ArgumentParser(prog="python -m embodiedosworld.author", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("assets", help="list rooms, furniture, blocks and objects as JSON")
    four = commands.add_parser("block", help="build one block alone, press its buttons and take pictures")
    four.add_argument("block", help="a name, a folder with block.json, or a .py file")
    four.add_argument("--output", type=Path, help="folder for pictures")
    five = commands.add_parser("add", help="install a block from GitHub")
    five.add_argument("address", help="github.com/<owner>/<repository>/<folder>@<tag or commit>")
    one = commands.add_parser("check", help="build a scene, report problems and take pictures")
    two = commands.add_parser("try", help="run solve(sim, where) from a Python file and score the goal")
    three = commands.add_parser("episode", help="write an episode file for your own system")
    for p in (one, two, three):
        p.add_argument("scene", type=Path)
        p.add_argument("--robot", choices=ROBOTS, help="default: tiago in a scene with ground, else panda")
    one.add_argument("--task", type=Path, help="also check this BDDL file against the scene")
    for p in (two, three):
        p.add_argument("task", type=Path)
    two.add_argument("solution", type=Path)
    for p in (one, two):
        p.add_argument("--output", type=Path, help="folder for pictures or video")
    three.add_argument("output", type=Path, help="the episode file to write")
    three.add_argument("--text", required=True, help="the instruction your system receives")
    three.add_argument("--seconds", type=float, default=60)
    args = parser.parse_args()
    if args.command == "assets":
        result = assets()
    elif args.command == "block":
        result = block(args.block, args.output)
    elif args.command == "add":
        from .blocks import add
        result = dict(ok=True, block=add(args.address))
    elif args.command == "check":
        result = check(args.scene, args.robot, args.task, args.output)
    elif args.command == "try":
        result = attempt(args.scene, args.task, args.solution, args.robot, args.output)
    else:
        result = episode(args.scene, args.task, args.text, args.output, args.robot, args.seconds)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
