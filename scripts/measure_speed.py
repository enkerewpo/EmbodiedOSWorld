"""How fast this computer draws and simulates the scenes that come with the repository. Prints a Markdown table."""
import argparse
import os
import platform
import subprocess
import sys
import time

SCENES = {
    "Tabletop": ("panda", {}),
    "Modeled kitchen": ("panda", {"kitchen": "modeled"}),
    "Apartment": ("panda", {"scene": "apartment"}),
    "Patio": ("panda", {"scene": "patio"}),
    "Indoors to outdoors": ("tiago", {"scene": "connected"}),
    "Factory": ("tiago", {"scene": "examples/factory/scene.json"}),
    "Library": ("tiago", {"scene": "examples/town_library/scene.json"}),
    "Street and office": ("tiago", {"scene": "examples/street/scene.json"}),
}


def measure(name):
    from embodiedosworld.camera import Camera
    from embodiedosworld.simulation import Simulation

    robot, options = SCENES[name]
    start = time.perf_counter()
    with Simulation(robot, **options) as sim:
        sim.step(200)
        loaded = time.perf_counter()
        camera = Camera(sim, "external")
        camera.render()
        first = time.perf_counter()
        for _ in range(60):
            sim.step(1)
            camera.render()
        drawn = time.perf_counter()
        sim.step(2000)
        stepped = time.perf_counter()
        seconds = 2000 * sim.model.opt.timestep
        print(f"| {name} | {loaded-start:.1f} s | {first-loaded:.1f} s | {60/(drawn-first):.0f} "
              f"| {seconds/(stepped-drawn):.1f}× |", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", nargs="*", metavar="scene", help=", ".join(SCENES))
    args = parser.parse_args()
    if unknown := set(args.scene) - set(SCENES):
        parser.error(f"unknown scene {', '.join(unknown)}")
    if len(args.scene) == 1:
        measure(*args.scene)
    else:
        print(f"{platform.system()} {platform.machine()}, EOW_RENDERER={os.environ.get('EOW_RENDERER', 'auto')}\n")
        print("| Scene | Loading | First picture | Pictures per second | Physics, times real time |")
        print("| --- | --- | --- | --- | --- |", flush=True)
        for name in args.scene or SCENES:  # one process each, so no scene warms up the next
            subprocess.run([sys.executable, __file__, name], check=True, stderr=subprocess.DEVNULL)
