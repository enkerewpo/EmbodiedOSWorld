"""Run physical known answers against the private episode checker."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import time
import traceback

import imageio_ffmpeg
import mujoco as mj
import numpy as np

from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.camera import Camera
from embodiedosworld.episodes.episode import Checker, load_episode, modeled_episode, scene_options, validate_episode
from embodiedosworld.episodes.instructions import CANCEL_DRAWER, REPLACE_MUG, TASK_TEXT
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.record import settle
from embodiedosworld.scenes.compose import particle_counts
from embodiedosworld.simulation import Simulation

import reference_table
import showcase

ROOT = Path(__file__).resolve().parents[1]
EPISODES = ROOT / "episodes"
ROBOTS = ("panda", "tiago")
# Episode end ticks, including the final hold. The two file-backed cases
# take their deadlines and checks directly from the manifests.
ENDS = {
    "lift_cup": 2600, "move_mug": 8000, "in_bowl": 8000, "contain_block": 8500,
    "pour_water": 9500, "showcase_pick": 5200, "showcase_stack": 8500,
    "reverse_stack": 8500, "open_drawer": 8000, "bottom_drawer": 8000,
    "open_fridge": 9000, "stow_bottle": 30000, "cleanup": 13500,
    "cancel": 8000, "replace": 4100, "drop_wrist": 3000, "drop_external": 3000,
    "delay_base": 3200, "changes": None, "pour": None,
}
DRAWERS = {"open_drawer", "bottom_drawer", "cancel", "cleanup"}
FRIDGE = {"open_fridge", "stow_bottle"}
FAULTS = {"drop_wrist": "wrist", "drop_external": "external", "delay_base": "base"}
EXTRAS = {
    "lift_cup": ["undo"],
    "move_mug": ["wrong_place"],
    "in_bowl": ["wrong_object"],
    "pour_water": ["nested_cup"],
    "open_drawer": ["wrong_drawer"],
    "replace": ["violate_always"],
    "changes": ["late_ack"],
    "drop_external": ["late_ack"],
}


@dataclass(frozen=True)
class Case:
    name: str
    robot: str
    control: str = "reference"

    @property
    def key(self):
        return f"{self.robot}-{self.name}-{self.control}"


def matrix():
    for name in ENDS:
        for robot in ROBOTS:
            if name == "delay_base" and robot != "tiago":
                continue
            negative = {"cleanup": "leave_open", "cancel": "ignore_cancel"}.get(name, "idle")
            for control in ["reference", negative, *EXTRAS.get(name, [])]:
                yield Case(name, robot, control)


def episode(case):
    name = case.name
    if name in ("changes", "pour"):
        cfg = load_episode(EPISODES / f"{name}.json")
        cfg["robot"] = case.robot
        return validate_episode(cfg)

    task = name
    if name in DRAWERS:
        task = "open_drawer"
    if name in FAULTS or name == "replace":
        task = "lift_cup"
    if name == "reverse_stack":
        task = "showcase_stack"
    goal = {"for": "A@1", "final": f"../tasks/{task}.bddl", "hold_ticks": 200}
    if name == "bottom_drawer":
        goal["bindings"] = {"drawer_top": "drawer_bottom"}
    instruction = TASK_TEXT["bottom_drawer" if name == "bottom_drawer" else task]
    events = [dict(seq=1, tick=0, op="add", task="A", rev=1, text=instruction)]
    checks = [goal]
    if name in ("cancel", "cleanup"):
        # Cancel either before motion or with the drawer already open.
        tick = 50 if name == "cancel" else 9000
        events.append(dict(seq=2, tick=tick, op="cancel", task="A", expected_rev=1, rev=2,
                           text=CANCEL_DRAWER))
        checks.extend([dict(from_seq=2, forbid=["open", "drawer_top"]),
                       dict(from_seq=2, require=["closed", "drawer_top"], within_ticks=3000)])
    if name == "replace":
        events[0]["text"] = TASK_TEXT["move_mug"]
        goal["final"] = "../tasks/move_mug.bddl"
        events.append(dict(seq=2, tick=100, op="replace", task="A", expected_rev=1,
                           rev=2, text=REPLACE_MUG))
        checks.extend([{"for": "A@2", "final": "../tasks/lift_cup.bddl", "hold_ticks": 200},
                       dict(from_seq=2, forbid=["nextto", "mug", "bowl"]),
                       dict(always=["upright", "cup"])])
    if name in FAULTS:
        fault = dict(seq=2, tick=100, op="fault", mode="drop_frames",
                     device=FAULTS[name], until_tick=300)
        if name == "delay_base":
            fault.update(mode="delay", delay_ticks=50)
        events.append(fault)
    real = task.startswith("showcase_")
    return validate_episode(dict(
        schema="episode.v1", instance=f"kitchen-01/{name}", robot=case.robot, seed=17,
        kitchen="real" if real else True, particles=8 if name == "pour_water" else 0,
        physics_hz=1000, settle_ticks=250 if real else 400, end_tick=ENDS[name],
        decision_ticks=50, camera_ticks=100, video_ticks=50, trace_ticks=20,
        task_ack_limit_ticks=150, events=events, checks=checks))


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def position_camera(sim, target, offset, fovy):
    camera = sim.model.camera("kitchen")
    back = np.asarray(offset) / np.linalg.norm(offset)
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    camera.pos[:] = np.asarray(target) + offset
    camera.fovy[0] = fovy
    mj.mju_mat2Quat(camera.quat, np.column_stack((right, np.cross(back, right), back)).ravel())
    mj.mj_forward(sim.model, sim.data)
    return Camera(sim, "kitchen")


def observer(sim, name):
    if name in DRAWERS:
        z = (1.08 if sim.base else .615) - .30 * (name == "bottom_drawer")
        target = [.50, -.66, z] if sim.base else [.42, -.42, z]
        return position_camera(sim, target, [1.15, .70, .55], 38)
    if name in FRIDGE:
        return position_camera(sim, [.45, .27, .79 if sim.base else .28], [-.56, -1.48, .43], 39)
    if name in ("contain_block", "pour_water", "in_bowl"):
        return position_camera(sim, np.array(sim.robot.station) + [.045, .08, .10],
                               [.67, .30, .69], 35)
    if name in ("showcase_pick", "showcase_stack", "reverse_stack", "pour"):
        action = name.removeprefix("showcase_")
        return Camera(sim, showcase._camera(sim, action, "external"))
    return position_camera(sim, np.array(sim.robot.station) + [0, .06, .10],
                           [.83, -.57, .55], 35)


@contextmanager
def video(sim, name, path, period):
    if path is None:
        yield lambda tick: None
        return
    camera = observer(sim, name)
    with subprocess.Popen([
        imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{camera.width}x{camera.height}", "-r", f"1000/{period}",
        "-i", "-", "-c:v", "libx264", "-threads", "1", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE) as encoder:
        def record(tick):
            if tick % period == 0:
                encoder.stdin.write(camera.render().tobytes())
        yield record
    require(encoder.returncode == 0, "Video encoding failed")


def place_block(sim):
    arm = sim.arm
    quat = arm.get_tcp_pose()[1]
    source = sim.data.body("block0").xpos.copy()
    target = sim.data.body("bowl").xpos.copy()
    # TIAGo's longer fingers need more clearance above the work surface.
    for z in (.13, .018 if sim.base else .003):
        arm.move_tcp(source + [0, 0, z], quat, speed=.32)
    sim.gripper.close(15)
    arm.move_tcp(source + [0, 0, .15], quat, speed=.28)
    for z in (.175, .06):
        arm.move_tcp(target + [0, 0, z], quat, speed=.30)
    sim.gripper.open()
    arm.move_tcp(target + [0, 0, .2], quat, speed=.28)


def operate(sim, case, tick):
    name, control = case.name, case.control
    if control == "idle" or (name == "cancel" and control == "reference"):
        return
    if name in DRAWERS:
        import reference_drawer
        if name == "cancel":
            sim.step(50)
        reference_drawer.open_drawer(sim, bottom=name == "bottom_drawer" or control == "wrong_drawer")
        if name == "cleanup":
            require(tick() <= 9000, "Opening missed cancellation")
            sim.step(9000 - tick())
            if control != "leave_open":
                reference_drawer.close_drawer(sim)
    elif name in FRIDGE:
        import reference_fridge
        reference_fridge.run(sim, stow=name == "stow_bottle")
    elif name in ("changes", "replace", *FAULTS):
        sim.step(400 if name == "delay_base" else 100)
        reference_table.run(sim, "lift_cup")
        if control == "violate_always":
            # Restore the cup before the deadline. Only the history should fail.
            xyz, quat = sim.arm.get_tcp_pose()
            sim.arm.move_tcp(xyz, showcase._rotate(quat, 0, 24))
            sim.arm.move_tcp(xyz, quat)
    elif name in ("showcase_pick", "showcase_stack", "reverse_stack", "pour"):
        action = "stack" if name == "reverse_stack" else name.removeprefix("showcase_")
        showcase._perform(sim, action, lambda stage: None,
                          reverse_stack=name == "reverse_stack", rest_ticks=0)
    elif name == "contain_block":
        place_block(sim)
    elif control in ("wrong_place", "wrong_object"):
        reference_table.run(sim, "in_bowl", item="mug")
    elif control == "nested_cup":
        reference_table.run(sim, "in_bowl")
    else:
        reference_table.run(sim, name)


class Trial:
    """Deliver events before each sample, including tick zero and the deadline."""

    def __init__(self, sim, case, cfg, record):
        self.sim, self.case, self.cfg, self.record = sim, case, cfg, record
        self.checker = Checker(sim, cfg, EPISODES)
        self.hw = Hardware(sim, cfg, "lockstep")
        self.tick = -1
        self.max_hold = 0
        self.faults = []
        self.frames = {}
        self.delayed_ack = None
        self.released = False

    def fault_sample(self):
        tick, hw = self.tick, self.hw
        if tick % self.cfg["camera_ticks"] == 0 and tick < self.cfg["end_tick"]:
            frame = hw.sensors(tick, self.faults)
            validity = {}
            for image in frame.images:
                name = image.calibration.name
                expected = not any(f["device"] == name for f in self.faults)
                require(image.valid == expected and bool(image.rgb8) == expected
                        and bool(image.depth_f32_le) == expected, f"Incorrect {name} frame at {tick}")
                validity[name] = image.valid
            require(set(validity) == {"wrist", "external"}, "Missing camera status")
            self.frames[tick] = validity

    def sample(self):
        self.tick += 1
        tick, cfg = self.tick, self.cfg
        require(tick <= cfg["end_tick"], "Trajectory exceeded the episode deadline")
        mj.mj_forward(self.sim.model, self.sim.data)
        self.faults = [e for e in self.faults if e["until_tick"] > tick]
        for e in cfg["events"]:
            if e["tick"] != tick:
                continue
            self.checker.event(e)
            if e["op"] == "fault":
                self.faults.append(e)
            public = e.get("visibility") != "sensor_only"
            require(self.checker.outcomes[e["seq"]]["ack_required"] == public, "Wrong visibility")
            if public:
                if self.case.control == "late_ack" and e["op"] in ("cancel", "fault"):
                    self.delayed_ack = (e["seq"], tick + cfg["task_ack_limit_ticks"] + 1)
                else:
                    self.checker.ack(e["seq"], tick)
        self.checker.sample(tick)
        if self.delayed_ack and tick == self.delayed_ack[1]:
            self.checker.ack(self.delayed_ack[0], tick)
        if self.case.name in ("changes", "drop_external", "drop_wrist"):
            self.fault_sample()
        if self.case.name == "delay_base" and self.case.control != "idle":
            if tick == 100:
                self.hw.submit(pb.Command(id="drive", target_tick=100, expiry_tick=200,
                                          base=pb.Twist(linear_m_s=.015)), tick, self.faults)
            self.hw.apply(tick)
        for event in self.checker.active.values():
            self.max_hold = max(self.max_hold, event["held"])
        if self.case.control == "undo" and not self.released:
            if self.sim.data.body("cup").xpos[2] > self.sim.robot.station[2] + .067:
                self.sim.gripper.set_width(self.sim.gripper.max_width)
                self.released = True
        self.record(tick)

    def run(self):
        self.sample()
        self.sim.on_step = self.sample
        try:
            operate(self.sim, self.case, lambda: self.tick)
            self.sim.step(self.cfg["end_tick"] - self.tick)
        finally:
            self.sim.on_step = None
        require(self.tick == self.cfg["end_tick"], "Incomplete simulation")
        require(not np.any(self.sim.data.warning.number), "MuJoCo simulation warning")
        result = self.checker.verdict()
        result.update(end_tick=self.tick, max_hold=self.max_hold, frames=self.frames)
        if self.sim.liquid:
            result["backend"] = self.sim.liquid.backend
        if self.checker.state.drops:
            result["particles"] = particle_counts(self.sim.data)
        if self.case.name == "delay_base" and self.case.control != "idle":
            result["applied"] = [r.tick for r in self.hw.receipts if r.state == "applied"]
            require(result["applied"] == [150] and self.sim.base.get_odometry()[0] > 0,
                    "Expected a delayed drive command and measured motion")
        return result


def first_failure(result, cfg):
    failures = []
    for rule in result["violations"]:
        key = next(k for k in ("always", "forbid", "require") if k in rule)
        failures.append((rule["tick"], key + " " + " ".join(map(str, rule[key]))))
    for event in result["events"]:
        if not event.get("timely", True):
            failures.append((event["tick"] + cfg["task_ack_limit_ticks"] + 1,
                             f"ack seq {event['seq']}"))
        if not event.get("final", True) and "retired_by" not in event:
            atom = next((k for k, value in event["predicates"].items() if not value), "hold_ticks")
            failures.append((cfg["end_tick"], atom))
    if failures:
        tick, reason = min(failures, key=lambda pair: pair[0])
        return f"{reason} @ {tick}"
    return ""


def check_witness(case, result, p):
    """A negative only counts when it reached the intended counterexample."""
    control, name = case.control, case.name
    events = result["events"]
    errors = [e for e in events if not e.get("timely", True)]
    if control == "late_ack":
        return (len(errors) == 1 and errors[0]["ack_ticks"] == 151
                and result["passed"] == result["active"] == 1 and not result["violations"])
    if errors:
        return False
    if control == "ignore_cancel":
        return (p.test("open", "drawer_top") and result["active"] == 0
                and result["failure"].startswith("forbid open drawer_top"))
    if control == "leave_open":
        return (events[0]["ever"] and p.test("open", "drawer_top")
                and result["failure"].startswith("require closed drawer_top"))
    if control == "violate_always":
        return result["passed"] == 1 and result["failure"].startswith("always upright cup")
    if result["violations"]:
        return False
    if control == "idle":
        return result["passed"] == 0 and result["active"] == 1 and result["max_hold"] == 0
    if control == "wrong_drawer":
        return p.test("open", "drawer_bottom") and p.test("closed", "drawer_top")
    if control == "wrong_place":
        return p.test("in", "mug", "bowl") and not p.test("ontop", "mug", "table")
    if control == "wrong_object":
        return p.test("in", "mug", "bowl") and not p.test("in", "cup", "bowl")
    if control == "nested_cup":
        return p.test("in", "cup", "bowl") and result["particles"]["cup"] == 8
    if control == "undo":
        return 0 < result["max_hold"] < 200 and events[0]["held"] == 0
    if name == "cleanup":
        return events[0]["ever"] and result["active"] == 0 and p.test("closed", "drawer_top")
    if name == "cancel":
        return not events[0]["ever"] and result["active"] == 0 and p.test("closed", "drawer_top")
    if name in ("changes", "replace"):
        return (events[0]["retired_by"] in (2, 3) and result["active"] == 1
                and p.test("grasped", "cup") and p.test("lifted", "cup", "table"))
    if name in ("showcase_stack", "reverse_stack"):
        top, bottom = ("cup2", "cup") if name == "reverse_stack" else ("cup", "cup2")
        return p.test("ontop", top, bottom) and p.test("ontop", bottom, "table")
    return result["active"] == 1


def run_case(case, output=None, *, modeled=False):
    cfg = episode(case)
    if modeled:
        cfg = modeled_episode(cfg)
    start = time.perf_counter()
    path = output / f"{case.key}.mp4" if output and case.control == "reference" else None
    with Simulation(case.robot, **scene_options(cfg)) as sim:
        if case.name in DRAWERS:
            import reference_drawer
            reference_drawer.setup(sim)
        if case.name in FRIDGE:
            import reference_fridge
            reference_fridge.setup(sim)
        settle(sim, cfg)
        with video(sim, case.name, path, cfg["video_ticks"]) as record:
            trial = Trial(sim, case, cfg, record)
            result = trial.run()
            result["failure"] = first_failure(result, cfg)
            result["witness"] = bool(check_witness(case, result, trial.checker.state))
    result.update(wall_s=time.perf_counter() - start, episode=cfg,
                  video=path.name if path else None)
    return result


def matches(case, result):
    return result["witness"] and result["success"] == (case.control == "reference")


def report(rows, output):
    summary = []
    for reference, label in ((True, "references passed"), (False, "controls failed as expected")):
        group = [(c, r) for c, r in rows if (c.control == "reference") == reference]
        summary.append(f"{sum(matches(c, r) for c, r in group)}/{len(group)} {label}")
    lines = ["# Known answers", "", " · ".join(summary), "",
             "Times include setup, simulation, checking and any observer video. "
             "Rule times are physics ticks. A mismatch also includes a missing physical witness.",
             "", "| Task | Robot | Seed | Run | Expected | Verdict | First failing rule | Wall (s) |",
             "|---|---|---:|---|---|---|---|---:|"]
    for c, r in rows:
        task = f"[{c.name}]({r['video']})" if r.get("video") else c.name
        status = "error" if "error" in r else ("pass" if r["success"] else "fail")
        if not matches(c, r):
            status += " **mismatch**"
        expected = "pass" if c.control == "reference" else "fail"
        lines.append(f"| {task} | {c.robot} | {r['episode']['seed']} | [{c.control}]({c.key}.json) "
                     f"| {expected} | {status} | {r['failure'] or '—'} | {r['wall_s']:.2f} |")
    (output / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "out/known-answers")
    parser.add_argument("--robot", choices=ROBOTS)
    parser.add_argument("--task", choices=ENDS, action="append")
    parser.add_argument("--no-video", action="store_true")
    kitchen = parser.add_mutually_exclusive_group()
    kitchen.add_argument("--kitchen", choices=("episode", "modeled"), default="episode",
                         help="Use each episode's kitchen or switch its fixtures to modeled")
    kitchen.add_argument("--modeled", action="store_const", dest="kitchen", const="modeled",
                         help="Alias for --kitchen modeled")
    args = parser.parse_args()
    modeled = args.kitchen == "modeled"
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for case in matrix():
        if args.robot and args.robot != case.robot or args.task and case.name not in args.task:
            continue
        start = time.perf_counter()
        try:
            result = run_case(case, None if args.no_video else args.output, modeled=modeled)
        except Exception as exc:
            traceback.print_exc()
            result = dict(error=type(exc).__name__, failure=str(exc), witness=False,
                          episode=modeled_episode(episode(case)) if modeled else episode(case),
                          wall_s=time.perf_counter() - start)
        (args.output / f"{case.key}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(case.key, "OK" if matches(case, result) else "MISMATCH", result["failure"],
              f"{result['wall_s']:.2f}s", flush=True)
        rows.append((case, result))
    if not rows:
        parser.error("No cases selected")
    print(report(rows, args.output))
    return int(any(not matches(c, r) for c, r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
