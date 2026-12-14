"""Save keyframes of physical manipulation, pouring, or falling cloth."""
import argparse
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image

from embodiedosworld.robots import ROBOTS
from embodiedosworld.scenes.compose import particle_counts
from embodiedosworld.simulation import Simulation

AT_A_TABLE = [name for name, robot in ROBOTS.items() if robot.station]


def _save(sim, folder, stage):
    Image.fromarray(sim.camera.render()).save(folder / f"{stage}.png")


def _pour(sim, folder, quat):
    origin = np.array(sim.robot.station)
    target = origin + [.02, .17, .225]
    sim.arm.move_tcp(target, quat)
    _save(sim, folder, "04_above_bowl")
    tilted = np.empty(4)
    for i, degrees in enumerate((85, 113)):
        half = -np.deg2rad(degrees)/2
        mj.mju_mulQuat(tilted, np.array([np.cos(half), np.sin(half), 0., 0.]), quat)
        sim.arm.move_tcp(target, tilted)
        _save(sim, folder, f"0{5+i}_tilt")
    sim.step(600)
    _save(sim, folder, "07_result")
    counts = sim.liquid.counts() if sim.liquid else particle_counts(sim.data)
    print("After pour", counts)
    if not counts["bowl"]:
        raise RuntimeError("No particles reached the bowl")


def _demo(name, args):
    folder = Path("out") / ("pour" if args.pour else "cloth" if args.cloth else name)
    folder.mkdir(exist_ok=True, parents=True)
    options = {}
    if args.pour:
        if args.radius is not None:
            options.update(particles=args.particles or 48, radius=args.radius)
        else:
            options["liquid"] = dict(particles=args.particles or 512, volume_ml=80.)
    with Simulation(name, cloth=args.cloth, **options) as sim:
        if args.cloth:
            for i in range(5):
                _save(sim, folder, f"cloth_{i}")
                sim.step(60)
            return
        arm = sim.arm
        arm.move_joints(sim.robot.home)
        origin = np.array(sim.robot.station)
        quat = arm.get_tcp_pose()[1]
        arm.move_tcp(origin+[0, 0, .14], quat)
        _save(sim, folder, "01_approach")
        if args.pour:
            print("Before pour", sim.liquid.counts() if sim.liquid else particle_counts(sim.data))
        arm.move_tcp(origin+[0, 0, .046], quat)
        sim.gripper.close(14)
        _save(sim, folder, "02_grasp")
        arm.move_tcp(origin+[0, 0, .195 if args.pour else .146], quat)
        _save(sim, folder, "03_lift")
        cup = sim.data.body("cup")
        lift = cup.xpos[2]-origin[2]
        if lift < .09:
            raise RuntimeError(f"{name} lost the cup")
        if args.pour:
            _pour(sim, folder, quat)
            return
        goal = origin+[0, -.105, 0]
        arm.move_tcp(goal+[0, 0, .146], quat)
        arm.move_tcp(goal+[0, 0, .049], quat)
        sim.gripper.open()
        arm.move_tcp(goal+[0, 0, .146], quat)
        _save(sim, folder, "04_place")
        error = np.linalg.norm(cup.xpos-goal)
        print(f"{name}: lift {lift*1000:.1f} mm, place error {error*1000:.1f} mm")
        if error > .015 or cup.xmat[8] < .95:
            raise RuntimeError(f"{name} missed the upright placement")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--robot", choices=AT_A_TABLE)
    mode.add_argument("--pour", action="store_true")
    mode.add_argument("--cloth", action="store_true")
    parser.add_argument("--particles", type=int)
    parser.add_argument("--radius", type=float, help="Use legacy beads of this radius in meters")
    options = parser.parse_args()
    if options.particles is not None and options.particles < 1:
        parser.error("Expected a positive particle count")
    names = ["panda"] if options.pour or options.cloth else (
        [options.robot] if options.robot else AT_A_TABLE)
    for robot in names:
        _demo(robot, options)
