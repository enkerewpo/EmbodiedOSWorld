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


def measure(name, rgbd=False):
    from embodiedosworld.camera import Camera
    from embodiedosworld.simulation import Simulation

    robot, options = SCENES[name]
    start = time.perf_counter()
    with Simulation(robot, **options) as sim:
        sim.step(200)
        loaded = time.perf_counter()
        cameras = [sim.camera]
        if rgbd:
            second = sim.wrist or sim.cameras.get("head")
            if second is not None:
                cameras.append(second)

        def draw():
            if rgbd:
                Camera.render_group(cameras)
            else:
                cameras[0].render()

        draw()
        first = time.perf_counter()
        times = [first]
        for _ in range(60):
            sim.step(1)
            draw()
            times.append(time.perf_counter())
        drawn = times[-1]
        sim.step(2000)
        stepped = time.perf_counter()
        seconds = 2000 * sim.model.opt.timestep
        profile = sim.camera.render_profile()
        rgb = profile["rgb"]
        if rgb == "filament":
            rgb += f" {profile['api']} {profile['quality']} (bake: {'yes' if profile['bake_key'] else 'no'})"
        elif rgb in {"ovrtx", "metal-rt", "vulkan-rt"}:
            rgb += f" {profile.get('mode', 'hardware-rt')}"
        elif profile.get("classic_context"):
            rgb += f" {profile['classic_context']}"
        workload = f"{len(cameras)}× RGB-D" if rgbd else "1× RGB"
        p95 = sorted(b-a for a, b in zip(times, times[1:]))[56]  # nearest rank, 57th of 60
        print(f"| {name} | {rgb} | {workload} | {loaded-start:.1f} s | {first-loaded:.1f} s "
              f"| {60/(drawn-first):.1f} | {1000*p95:.1f} | {seconds/(stepped-drawn):.1f}× |", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", nargs="*", metavar="scene", help=", ".join(SCENES))
    parser.add_argument("--rgbd", action="store_true", help="draw RGB and depth for the default sensor cameras")
    parser.add_argument("--row", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if unknown := set(args.scene) - set(SCENES):
        parser.error(f"unknown scene {', '.join(unknown)}")
    if not args.row:
        profile = os.environ.get("EOW_RENDER_PROFILE", "legacy")
        print(f"{platform.system()} {platform.machine()}, EOW_RENDER_PROFILE={profile}, "
              f"EOW_RENDERER={os.environ.get('EOW_RENDERER', 'auto')}\n")
        print("| Scene | Effective RGB | Views | Loading | First set | Sets/s | p95 ms/set | Physics, times real time |")
        print("| --- | --- | --- | --- | --- | --- | --- | --- |", flush=True)
    if len(args.scene) == 1:
        measure(args.scene[0], args.rgbd)
    else:
        for name in args.scene or SCENES:  # one process each, so no scene warms up the next
            cmd = [sys.executable, __file__, "--row", name]
            if args.rgbd:
                cmd.append("--rgbd")
            subprocess.run(cmd, check=True)
