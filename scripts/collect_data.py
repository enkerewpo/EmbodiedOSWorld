"""Collect seeded checker references and negative controls, one directory per attempt."""
import argparse
import json
from pathlib import Path

import numpy as np

import check_tasks as refs
from embodiedosworld.episodes.collection import Collection
from embodiedosworld.scenes import randomization
from embodiedosworld.episodes.episode import modeled_episode, scene_options
from embodiedosworld.episodes.record import settle
from embodiedosworld.simulation import Simulation


INSTRUCTIONS = {
    "lift_cup": "Lift the orange cup and hold it upright.",
    "move_mug": "Put the green mug next to the bowl.",
    "in_bowl": "Place the orange cup upright in the bowl and release it.",
    "contain_block": "Place the first block completely inside the bowl.",
    "pour_water": "Pour the contents of the cup into the bowl.",
    "showcase_pick": "Pick up the mug and hold it.",
    "showcase_stack": "Stack the two cups upright and release them.",
    "open_drawer": "Open the top drawer.",
    "open_fridge": "Open the fridge.",
    "stow_bottle": "Put the bottle upright in the fridge and close the door.",
}


def instructions(case, cfg):
    for event in cfg["events"]:
        if event["op"] == "cancel" and "text" not in event:
            event["text"] = "Cancel the drawer task and leave the drawer closed."
        elif event.get("text") in INSTRUCTIONS:
            event["text"] = INSTRUCTIONS[event["text"]]
            if case.name == "bottom_drawer":
                event["text"] = "Open the bottom drawer."


def setup(sim, case, cfg, jitter_mm):
    if case.name in refs.DRAWERS:
        import reference_drawer
        reference_drawer.setup(sim)
    if case.name in refs.FRIDGE:
        import reference_fridge
        reference_fridge.setup(sim)
    if sim.domain:
        if jitter_mm or case.name != "lift_cup" or case.robot != "panda":
            raise ValueError("Use domain randomization only for Panda lift_cup without legacy jitter")
        cfg["domain"] = sim.domain
        cfg["object_offset_m"] = {"cup": sim.domain.get("offset_m", [0., 0.])}
    if sim.camera_width:
        cfg["camera_width"] = sim.camera_width
    if jitter_mm:
        if case.name not in ("lift_cup", "in_bowl", "move_mug") or not 0 < jitter_mm <= 5:
            raise ValueError("Use 0–5 mm jitter with lift_cup, in_bowl or move_mug")
        name = "mug" if case.name == "move_mug" else "cup"
        rng = np.random.default_rng([cfg["seed"], 1])
        offset = rng.uniform(-jitter_mm, jitter_mm, 2) / 1000
        sim.data.joint(sim.model.body(name).jntadr[0]).qpos[:2] += offset
        cfg["object_offset_m"] = {name: offset.tolist()}
    settle(sim, cfg)
    if sim.domain:
        cfg["settled"] = {name: sim.data.joint(sim.model.body(name).jntadr[0]).qpos.tolist()
                          for name in ("cup", *randomization.LAYOUT)
                          if sim.domain.get("present", {}).get(name, True)}


def collect(case, root, seed, fps, privileged, jitter_mm, options=None, camera_width=None,
            modeled=False):
    cfg = refs.episode(case)
    if modeled:
        cfg = modeled_episode(cfg)
    cfg.update(seed=seed, control=case.control)
    instructions(case, cfg)
    with Simulation(case.robot, **scene_options(cfg),
                    domain=randomization.sample(seed, **(options or {})),
                    camera_width=camera_width) as sim:
        setup(sim, case, cfg, jitter_mm)
        trial = refs.Trial(sim, case, cfg, lambda tick: None)
        if root is None:
            result = trial.run()
            return dict(seed=seed, success=result["success"], domain=sim.domain, verdict=result)
        with Collection(root / f"{case.key}-{seed}", trial.hw, trial.checker, fps,
                        "scripted", privileged, case.name) as recorder:
            result = trial.run()
            recorder.finish(result)
            return dict(seed=seed, success=result["success"], frames=recorder.meta["frames"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--kitchen", choices=("episode", "modeled"), default="episode")
    parser.add_argument("--robot", choices=refs.ROBOTS, default="panda")
    parser.add_argument("--task", choices=refs.ENDS, default="lift_cup")
    parser.add_argument("--control", default="reference")
    parser.add_argument("--seed", type=int, default=17, help="First seed, then consecutive seeds")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--fps", type=int, default=10)
    parser.add_argument("--jitter-mm", type=float, default=0)
    parser.add_argument("--privileged", action="store_true")
    parser.add_argument("--camera-width", type=int, help="Render 4:3 classic RGB-D at this width")
    parser.add_argument("--check-only", action="store_true", help="Run checker without rendering or saving")
    randomization.arguments(parser)
    args = parser.parse_args()
    case = refs.Case(args.task, args.robot, args.control)
    if case not in refs.matrix() or args.count < 1 or args.seed < 0:
        parser.error("Invalid reference/control, count or seed")
    for seed in range(args.seed, args.seed + args.count):
        print(json.dumps(collect(case, None if args.check_only else args.output, seed,
                                 args.fps, args.privileged, args.jitter_mm,
                                 randomization.options(args), args.camera_width,
                                 args.kitchen == "modeled")), flush=True)


if __name__ == "__main__":
    main()
