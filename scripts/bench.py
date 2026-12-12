"""Measure startup in fresh interpreters and steady offscreen rendering."""
import argparse
import os
import platform
import subprocess
import sys
from time import perf_counter, process_time


def _measure(name, args):
    cpu = process_time()
    t = perf_counter()
    from embodiedosworld.sdk import Simulation
    import mujoco as mj

    with Simulation(name) as sim:
        sim.camera.render()
        startup = perf_counter()-t
        cpu = process_time()-cpu

        def physics(scene):
            mj.mj_step(scene.model, scene.data, nstep=250)
            t = perf_counter()
            mj.mj_step(scene.model, scene.data, nstep=args.steps)
            return args.steps/(perf_counter()-t)

        def fps(depth):
            sim.camera.render(depth)
            t = perf_counter()
            for _ in range(args.frames):
                sim.camera.render(depth)
            return args.frames/(perf_counter()-t)

        empty = physics(sim)
        rgb, depth = fps(False), fps(True)
    with Simulation(name, particles=args.particles, radius=args.radius) as filled:
        liquid = physics(filled)
    print(f"| {name} | {startup:.2f} | {cpu:.2f} | {empty:.0f} | {liquid:.0f} | {rgb:.2f} | {depth:.2f} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--frames", type=int, default=10)
    parser.add_argument("--particles", type=int, default=48)
    parser.add_argument("--radius", type=float, default=.005)
    parser.add_argument("--robot")
    args = parser.parse_args()
    if args.robot:
        _measure(args.robot, args)
    else:
        from embodiedosworld.robots import ROBOTS
        print(platform.system(), platform.machine(), "Python", platform.python_version())
        print("Initial load averages", os.getloadavg())
        print(f"{args.steps} steps, {args.frames} frames per mode, radius {args.radius} m")
        print(f"| Robot | First RGB (s) | Startup CPU (s) | Steps/s | Steps/s + {args.particles} | RGB fps | Depth fps |")
        print("|---|---:|---:|---:|---:|---:|---:|", flush=True)
        for name in ROBOTS:
            child = subprocess.run([sys.executable, *sys.argv, "--robot", name],
                                   check=True, stdout=subprocess.PIPE, text=True)
            for line in child.stdout.splitlines():
                if line:
                    print(line, file=sys.stdout if line.startswith("|") else sys.stderr,
                          flush=True)
