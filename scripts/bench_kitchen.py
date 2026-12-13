"""Time real-kitchen construction, synchronized RGB-D draws and coupled SDK steps."""
import argparse
import json
from time import perf_counter

import mujoco as mj
import numpy as np

from embodiedosworld.camera import Camera, _classic
from embodiedosworld.sdk import Simulation


def _rate(count, call):
    start = perf_counter()
    for _ in range(count):
        call()
    return count / (perf_counter() - start)


def _bench(args):
    start = perf_counter()
    with Simulation(args.robot, kitchen=args.kitchen) as sim:
        results = dict(robot=args.robot, kitchen=args.kitchen, mujoco=mj.__version__, frames=args.frames,
                       steps=args.steps, scene_load_s=perf_counter()-start,
                       meshes=sim.model.nmesh, geoms=sim.model.ngeom)
        sim.step(250)
        cameras = (sim.camera, sim.wrist, Camera(sim, "kitchen"))
        # A separate context on exactly the same MjModel, including clipping.
        classic = _classic(sim.model)
        reference = {}
        try:
            classic.enable_depth_rendering()
            for cam in cameras:
                classic.update_scene(sim.data, camera=cam.name)
                reference[cam.name] = classic.render().copy()
        finally:
            classic.close()
        for cam in cameras:
            rgb, depth, *_ = cam.capture()
            assert rgb.any() and np.isfinite(depth).all()
            np.testing.assert_array_equal(depth, reference[cam.name])
        results["max_depth_error_m"] = max(
            float(np.abs(cam.render(True) - reference[cam.name]).max()) for cam in cameras)
        results["rgb_backend"] = "filament" if sim._renderer.filament is not None else "classic"
        for _ in range(4):
            sim.camera.capture()
        results["rgb_fps"] = _rate(args.frames, sim.camera.render)
        results["depth_fps"] = _rate(args.frames, lambda: sim.camera.render(True))
    results["liquid"] = []
    for count in (5000, 10000):
        config = dict(source="glass", particles=count, volume_ml=80., backend=args.backend)
        with Simulation(args.robot, kitchen=args.kitchen, liquid=config) as sim:
            sim.step(100)
            rate = _rate(args.steps, sim.step)
            if sim.data.warning.number.any():
                raise RuntimeError("MuJoCo warning during benchmark")
            volumes = sim.liquid.volumes()
            if not np.isclose(volumes["glass"], 80):
                raise RuntimeError(f"Loss from stationary glass: {volumes}")
            # Includes a fresh mesh and one coupled step for each image.
            def draw():
                sim.step()
                sim.camera.render()
            draw()
            fresh = _rate(args.frames, draw)
            results["liquid"].append(dict(particles=count, backend=sim.liquid.backend,
                                          steps_s=rate, volumes_ml=volumes,
                                          step_mesh_rgb_fps=fresh))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kitchen", choices=("real", "modeled"), default="real")
    parser.add_argument("--robot", choices=("panda", "tiago"), default="panda")
    parser.add_argument("--backend", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--frames", type=int, default=100)
    options = parser.parse_args()
    if min(options.frames, options.steps) < 1:
        parser.error("frames and steps must be positive")
    print(json.dumps(_bench(options), indent=2, allow_nan=False), flush=True)
