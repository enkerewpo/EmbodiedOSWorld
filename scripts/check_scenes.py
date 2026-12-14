"""Exercise scene-specific episodes with physical reference motions and controls."""
import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from embodiedosworld.scenes.environments import layout
from embodiedosworld.episodes.episode import Checker, load_episode, scene_options
from embodiedosworld.episodes.record import ShowcaseRecorder, settle
from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation

if __package__:
    from . import reference_table
else:
    import reference_table

ROOT = Path(__file__).resolve().parents[1]
EPISODES = ROOT / "episodes/scenes"
CONTROLS = {
    "apartment": ("reference", "wrong_object"),
    "patio": ("reference", "wrong_place"),
    "connected": ("reference", "wrong_object", "no_return", "floor_drop", "high_drop"),
}


def _pick(sim, item):
    arm = sim.arm
    quat = arm.get_tcp_pose()[1]
    source = sim.data.body(item).xpos.copy()
    for z in (.13, .018 if sim.base else .003):
        arm.move_tcp(source + [0, 0, z], quat, speed=.32)
    sim.gripper.close(15)
    arm.move_tcp(source + [0, 0, .15], quat, speed=.28)
    return quat


def _operate(sim, scene, control):
    if scene == "patio":
        if control == "wrong_place":
            reference_table.run(sim, "in_bowl", item="mug")
        else:
            reference_table.run(sim, "move_mug")
        return

    quat = _pick(sim, "block1" if control == "wrong_object" else "block0")
    if scene == "apartment":
        target = sim.data.body("bowl").xpos.copy()
        for z in (.175, .06):
            sim.arm.move_tcp(target + [0, 0, z], quat, speed=.30)
        sim.gripper.open()
        sim.arm.move_tcp(target + [0, 0, .2], quat, speed=.28)
        return

    def drive(linear, angular, ticks):
        sim.base.set_velocity(linear, angular)
        sim.step(ticks)
        sim.base.stop()
        sim.step(400)

    drive(0, 1, 1571)  # Face the doorway.
    floor_drop = control == "floor_drop"
    drive(.45, 0, 7600 if floor_drop else 8000)
    tcp, orientation = sim.arm.get_tcp_pose()
    if not floor_drop and control != "high_drop":
        # Preserve the measured grasp offset after the turn and long drive.
        item = "block1" if control == "wrong_object" else "block0"
        top = sim.data.geom("patio_table").xpos[2] + sim.model.geom("patio_table").size[2]
        dz = top + .024 + .006 - sim.data.body(item).xpos[2]
        sim.arm.move_tcp(tcp + [0, 0, dz], orientation, speed=.12)
    sim.gripper.open()
    sim.arm.move_tcp(tcp + [0, 0, .020], orientation, speed=.22)
    if control != "no_return":
        drive(-.45, 0, 7400)


def _witness(state, scene, control, verdict):
    """Reject a negative that failed for an unrelated reason."""
    test = state.test
    if control == "reference":
        return verdict["success"]
    if control == "wrong_place":
        return test("in", "mug", "bowl") and not test("ontop", "mug", "table")
    if scene == "apartment":
        return test("in", "block1", "bowl") and test("ontop", "block0", "table")
    if control in ("floor_drop", "high_drop"):
        support = "floor" if control == "floor_drop" else "patio_table"
        return (test("ontop", "block0", support) and test("in_region", "block0", "delivery")
                and test("in_region", "base_link", "indoors") and not verdict["violations"])
    if control == "no_return":
        return (not verdict["violations"] and test("in_region", "base_link", "delivery")
                and test("ontop", "block0", "patio_table") and test("in_region", "block0", "delivery"))
    return (test("in_region", "block1", "delivery") and test("ontop", "block1", "patio_table")
            and test("ontop", "block0", "table") and test("in_region", "base_link", "indoors")
            and [v["require"][0] for v in verdict["violations"]] == ["grasped_in_region"] * 2)


def run(sim, scene, control="reference", *, sample=None):
    """Run a fresh simulation, optionally observing synchronized ticks 0 through end_tick."""
    cfg = load_episode(EPISODES / f"{scene}.json")
    if (layout(sim.model) != scene or sim.robot != ROBOTS[cfg["robot"]]
            or control not in CONTROLS[scene]):
        raise ValueError(f"Invalid simulation or control for {scene}")
    settle(sim, cfg)
    checker = Checker(sim, cfg, EPISODES)
    event, = cfg["events"]
    checker.event(event)
    checker.ack(event["seq"], 0)
    tick = -1

    def observe():
        nonlocal tick
        tick += 1
        if tick > cfg["end_tick"]:
            raise RuntimeError("Motion exceeded episode deadline")
        mj.mj_forward(sim.model, sim.data)
        checker.sample(tick)
        if sample is not None:
            sample(tick)

    observe()
    sim.on_step = observe
    try:
        _operate(sim, scene, control)
        sim.step(cfg["end_tick"] - tick)
    finally:
        sim.on_step = None
    if np.any(sim.data.warning.number):
        raise RuntimeError("MuJoCo simulation warning")
    result = checker.verdict()
    bodies = ["block0", "block1", "bowl", "mug"] + (["base_link"] if sim.base else [])
    result.update(scene=scene, control=control, end_tick=tick, robot=cfg["robot"],
                  final_xyz={name: sim.data.body(name).xpos.tolist() for name in bodies},
                  witness=_witness(checker.state, scene, control, result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", choices=CONTROLS)
    parser.add_argument("--output", type=Path, default=ROOT / "out/scene-tasks")
    parser.add_argument("--video", action="store_true", help="Record each reference with replay assets")
    parser.add_argument("--camera", default="external")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    ok = True
    for scene in [args.scene] if args.scene else CONTROLS:
        cfg = load_episode(EPISODES / f"{scene}.json")
        for control in CONTROLS[scene]:
            name = f"{scene}-{control}"
            with Simulation(cfg["robot"], **scene_options(cfg)) as sim:
                if args.video and control == "reference":
                    period = cfg["video_ticks"]
                    with ShowcaseRecorder(sim, args.output/name, args.camera, period) as recorder:
                        def record(tick):
                            if tick % period == 0:
                                recorder.sample(tick)
                        result = run(sim, scene, control, sample=record)
                        recorder.finish(result)
                else:
                    result = run(sim, scene, control)
            (args.output / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            matched = result["success"] == (control == "reference") and result["witness"]
            print(name, "OK" if matched else "MISMATCH", flush=True)
            ok &= matched
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())
