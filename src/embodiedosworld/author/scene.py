"""Builds a scene of your own, checks it, tries a task in it and writes an episode."""
import json
import os
from pathlib import Path
import runpy
import subprocess

import mujoco as mj
import numpy as np
from PIL import Image

from ..blocks import Belt
from ..camera import Camera
from ..predicates import Predicates, load_task
from ..scenes import files
from ..scenes.checks import validate
from ..simulation import Simulation
from .plan import plan
from .problems import blocked, label, overlaps, reach, readable
from .routes import routes

SETTLE = 1000
HOLD = 200


def _robot(scene, name):
    """The robot asked for, or one that suits the scene: streets need one that moves around."""
    return name or ("tiago" if "ground" in scene else "panda")


def _simulation(scene, robot):
    sim = Simulation(robot, scene=scene)
    # MuJoCo bodies of the blocks that stay where they are.
    sim.standing = {name+"_case" if b.main else name for name, b in sim.blocks.blocks.items() if not b.loose}
    return sim


def check_task(sim, scene, path):
    """Load a BDDL task and compare it with the settled scene."""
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
        start, goal = ({readable(atom, names): ok for atom, ok in task.checks(state, initial=first).items()}
                       for first in (True, False))
    except Exception as exc:
        return None, [f"{path}: cannot evaluate a condition. {exc}"], []
    problems += [f"{path}: {atom} in :init is false in the scene" for atom, ok in start.items() if not ok]
    if all(goal.values()):
        problems.append(f"{path}: the goal is already met before the robot moves")
    notes += [f"goal at the start: {atom} is {'true' if ok else 'false'}" for atom, ok in goal.items()]
    return task, problems, notes


def check(source, robot=None, task=None, output=None, light=None, times=None):
    """Build a scene, let it settle and report problems in plain words."""
    try:
        scene = files.parse(source)
        samples = None
        if times is not None:
            from ..rendering.daylight import validate_light
            values = times.split(",") if isinstance(times, str) else times
            if not isinstance(values, (list, tuple)) or not values:
                raise ValueError("times must contain comma-separated HH:MM values")
            samples = []
            for value in values:
                value = value.strip() if isinstance(value, str) else value
                hour = validate_light({"time": value})["time"]
                minutes = round(hour * 60)
                name = f"{minutes // 60:02d}-{minutes % 60:02d}"
                if name in [sample[1] for sample in samples]:
                    raise ValueError("times must be distinct at minute precision")
                samples.append((value, name))
        if light is not None:
            if not isinstance(light, dict):
                raise ValueError("light override must be a JSON object")
            if isinstance(scene, dict):
                scene["light"] = {**scene.get("light", {}), **light}
        if samples is not None:
            scene["light"] = {**scene.get("light", {}), "time": samples[0][0], "speed": 0}
    except (OSError, ValueError, TypeError) as exc:
        return dict(ok=False, problems=[f"{source}: {exc}"], notes=[], names=[], pictures=[])
    problems = validate(scene)
    if problems:
        return dict(ok=False, problems=problems, notes=[], names=[], pictures=[])
    notes, pictures, robot = [], [], _robot(scene, robot)
    with _simulation(scene, robot) as sim:
        names = files.instances(scene, sim)
        # What carries every loose thing
        loose = {files.engine_name(files.block_name(scene, i)): entry.get("on", "the floor")
                 for i, entry in enumerate(scene.get("blocks", [])) if files.make(entry).loose}
        problems += overlaps(sim, names, "room" in scene) + _settle(sim, names, loose)
        if not problems:
            problems += blocked(sim, names)
            if sim.base is None:
                notes += _reachable(sim, names, loose, robot)
        if task is not None:
            _, more, about = check_task(sim, scene, task)
            problems += more
            notes += about
        snapshots = []
        if samples is None:
            if output is not None:
                pictures = _photos(sim, scene, Path(output))
        else:
            for value, name in samples:
                sim.light.set(time=value, speed=0)
                paths = _photos(sim, scene, Path(output)/name) if output is not None else []
                snapshots.append(dict(time=value, light=sim.light.state, pictures=paths))
                pictures += paths
        if not problems:
            problems, about, stories = routes(sim, scene, output and Path(output))
            notes += about
            pictures += [str(path) for path in stories]
    return dict(ok=not problems, problems=list(dict.fromkeys(problems)), notes=notes,
                names=sorted(names), pictures=pictures, **({"times": snapshots} if samples is not None else {}))


def _settle(sim, names, loose):
    """Run the first second. Loose things must not start inside something and must stay where they are."""
    m, d = sim.model, sim.data
    problems = []
    for contact in d.contact:
        pair = [m.body(m.geom_bodyid[g]).name for g in contact.geom]
        if contact.dist < -.004 and loose.keys() & set(pair):
            text = " and ".join(sorted(label(names, p) if p != "world" else "a table" for p in pair))
            problems.append(f"{text} start inside each other")
    before = {name: (d.body(name).xpos.copy(), d.body(name).xmat[8]) for name in loose}
    belts = {name for name, block in sim.blocks.blocks.items() if any(isinstance(x, Belt) for x in block.devices)}
    sim.step(SETTLE)
    for name, (where, upright) in before.items():
        body, support = d.body(name), loose[name]
        # A belt carries what lies on it, so only a fall counts there.
        axes = slice(2, 3) if support.split(":")[0] in belts else slice(3)
        moved = np.linalg.norm((body.xpos-where)[axes])
        if moved > .02 or body.xmat[8] < upright-.05:
            problems.append(f"{label(names, name)} does not stay on {support}. It moved {100*moved:.0f} cm "
                            "in the first second")
    return problems


def _reachable(sim, names, loose, robot):
    notes = []
    for name in loose:
        try:
            ok, far = reach(sim, name)
        except ModuleNotFoundError as missing:
            if missing.name != "mink":
                raise
            return [*notes, "reach was not checked, because mink is not installed"]
        notes.append(f"{label(names, name)}: {far:.2f} m from the {robot} base, "
                     + ("can be grasped from above" if ok else "cannot be grasped from above"))
    return notes


def _photos(sim, scene, output):
    output.mkdir(parents=True, exist_ok=True)
    pictures = [output/f"{name}.png" for name in ("observer", "external", "plan")]
    for path in pictures[:2]:
        Image.fromarray(Camera(sim, path.stem).render()).save(path)
    plan(scene, sim, pictures[2])
    return [str(path) for path in pictures]


def attempt(source, task, solution, robot=None, output=None):
    """Run solve(sim, where) from a Python file, then score the goal for 200 ticks."""
    import imageio_ffmpeg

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
        held = {readable(atom, names): ok for atom, ok in held.items()}
        return dict(ok=error is None and all(held.values()), goal=held, seconds=used/1000,
                    **({"error": error} if error else {}), **({"video": str(path)} if video else {}))


def episode(source, task, text, output, robot=None, seconds=60):
    """Write an episode.v1 file for your own system."""
    output = Path(output)
    here = output.resolve().parent
    robot = _robot(json.loads(Path(source).read_text(encoding="utf-8")), robot)
    # Windows has no relative path from one drive to another.
    source, task = (Path(os.path.relpath(p, here) if p.drive == here.drive else p).as_posix()
                    for p in (Path(source).resolve(), Path(task).resolve()))
    ticks = round(1000*seconds)
    result = dict(schema="episode.v1", instance=f"{Path(source).stem}/{Path(task).stem}", scene=source,
                  robot=robot, seed=1, physics_hz=1000, settle_ticks=SETTLE, end_tick=ticks, decision_ticks=50,
                  camera_ticks=100, video_ticks=40, trace_ticks=20, task_ack_limit_ticks=500,
                  events=[dict(seq=1, tick=0, op="add", task="task", rev=1, text=text)],
                  checks=[{"for": "task@1", "final": task, "hold_ticks": HOLD}])
    output.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    return dict(ok=True, episode=str(output))
