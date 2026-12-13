"""Capture calibrated views and measure synchronous RGB, RGB-D and physics."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import mujoco as mj
import numpy as np
from PIL import Image

from embodiedosworld.camera import Camera, _classic
from embodiedosworld.sdk import Simulation

HD = (1280, 720)


def aim(sim, eye, target, angle):
    back = np.subtract(eye, target)
    back /= np.linalg.norm(back)
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    camera = sim.model.camera("kitchen")
    camera.pos[:] = eye
    camera.fovy[0] = angle
    mj.mju_mat2Quat(camera.quat, np.column_stack((right, np.cross(back, right), back)).ravel())
    mj.mj_forward(sim.model, sim.data)


def views(sim):
    floor = sim.model.geom("floor").pos[2]
    yield "room", [-1.28, -3.55, floor+1.64], [.26, .46, floor+1.06], 38
    if sim.base:
        yield "robot", [1.81, -.84, 1.24], [.15, -.04, .87], 30
        yield "portrait", [1.13, -.24, 1.24], [.15, 0, 1.14], 15
    origin = np.array(sim.robot.station)
    yield "table", origin+[.54, -.67, .44], origin+[0, 0, .085], 27


def pose(sim, name, size):
    c = sim.data.camera(name)
    return dict(size=size, eye=c.xpos.tolist(), rotation=c.xmat.tolist(),
                fovy=float(sim.model.camera(name).fovy[0]))


def elapsed(fn, n):
    for _ in range(5):
        fn()
    start = perf_counter()
    for _ in range(n):
        fn()
    return round(1000*(perf_counter()-start)/n, 3)


def capture(robot, out, n, kitchen="real", rates=True):
    from embodiedosworld.rendering.filament import Filament
    out.mkdir(parents=True, exist_ok=True)
    stats, poses = {}, {}
    with Simulation(robot, kitchen=kitchen) as sim:
        sim.step(250)
        cameras = [sim.camera, sim.wrist]
        if sim.base:
            cameras.append(Camera(sim, "head_camera"))
        ref = _classic(sim.model)
        try:
            ref.enable_depth_rendering()
            for cam in cameras:
                rgb, depth, *_ = cam.capture()
                assert sim._renderer.filament is not None
                ref.update_scene(sim.data, camera=cam.name)
                np.testing.assert_array_equal(ref.render(), depth)
                Image.fromarray(rgb).save(out/f"{cam.name}.png")
                poses[cam.name] = pose(sim, cam.name, (cam.width, cam.height))
                stats[cam.name] = dict(depth_sha256=hashlib.sha256(depth).hexdigest())
                if n:
                    stats[cam.name].update(rgb_ms=elapsed(cam.render, n),
                                           rgbd_ms=elapsed(cam.capture, n))
        finally:
            ref.close()
        if n and rates:
            for ticks in (100, 500):
                for active in ([2, 3] if sim.base else [2]):
                    start = perf_counter()
                    for _ in range(2000//ticks):
                        sim.step(ticks)
                        for cam in cameras[:active]:
                            cam.capture()
                    stats[f"rtf_{active}cams_{1000//ticks}hz"] = 2/(perf_counter()-start)
        sim._renderer.close()
        sim._renderer = None
    with Simulation(robot, kitchen=kitchen) as sim:
        sim.step(250)
        hd = Filament(sim.model, sim.data, *HD)
        stats["baked"] = getattr(hd, "baked", False)
        for key, eye, target, angle in views(sim):
            aim(sim, eye, target, angle)
            poses[key] = pose(sim, "kitchen", HD)
            Image.fromarray(hd.render(sim.data, "kitchen")).save(out/f"{key}.png")
            if n and (kitchen == "modeled" or key != "portrait"):
                stats[key+"_ms"] = elapsed(lambda: hd.render(sim.data, "kitchen"), n)  # noqa: F821
        del hd
    (out/"cameras.json").write_text(json.dumps(poses, indent=2))
    (out/"timings.json").write_text(json.dumps(dict(frames=n, **stats), indent=2))
    print(robot, stats, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames", type=int, default=40)
    parser.add_argument("--robots", nargs="+", default=["tiago"])
    parser.add_argument("--kitchen", choices=("real", "modeled"), default="real")
    parser.add_argument("--no-rates", action="store_true", help="Only measure individual draws")
    args = parser.parse_args()
    # Keep EGL display lifetime local to one process. Tearing down a second
    # native Vulkan context can invalidate an already cached classic display.
    if len(args.robots) == 1:
        capture(args.robots[0], args.output/args.robots[0], args.frames, args.kitchen, not args.no_rates)
    else:
        for robot in args.robots:
            subprocess.run([sys.executable, __file__, str(args.output), "--robots", robot,
                            "--frames", str(args.frames), "--kitchen", args.kitchen,
                            *(["--no-rates"] if args.no_rates else [])], check=True)
