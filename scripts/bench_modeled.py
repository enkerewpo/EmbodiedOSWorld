"""Synchronous baked RGB cost. Require one specific, lightly loaded NVIDIA GPU."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image

from embodiedosworld import SCENES


def wait_for_window(uuid, deadline):
    """Fail closed on a different device, multiple devices or unavailable telemetry."""
    previous = None
    while True:
        row = subprocess.check_output([
            "nvidia-smi", "--query-gpu=uuid,utilization.gpu",
            "--format=csv,noheader,nounits"], text=True).strip()
        device, load = row.split(", ")
        if device != uuid:
            raise RuntimeError(row)
        sample = [datetime.now(timezone.utc).isoformat(), device, int(load)]
        if int(load) < 30 or previous is None:
            print(*sample, flush=True)
        if previous and max(previous[-1], sample[-1]) < 30:
            return [previous, sample]
        previous = sample
        if time.monotonic() > deadline:
            raise TimeoutError("No qualifying GPU window")
        time.sleep(.065 if int(load) < 30 else .18)


def measure(render, frames, burst, uuid, deadline):
    gates = [wait_for_window(uuid, deadline)]
    for _ in range(5):
        render()
    times = []
    for i in range(frames):
        if i and i % burst == 0:
            gates.append(wait_for_window(uuid, deadline))
        start = time.perf_counter_ns()
        pixels = render()
        times.append((time.perf_counter_ns()-start)*1e-6)
    return dict(mean_ms=np.mean(times), p95_ms=np.percentile(times, 95),
                samples_ms=times, checks=gates[0], burst_checks=gates), pixels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--uuid", required=True)
    parser.add_argument("--scene", choices=SCENES)
    parser.add_argument("--wait", type=int, default=300)
    parser.add_argument("--frames", type=int, default=40)
    parser.add_argument("--burst", type=int, default=10, help="Recheck load after this many draws")
    parser.add_argument("--presets", nargs="+", choices=("quality", "fast"), default=["quality", "fast"])
    parser.add_argument("--heights", nargs="+", type=int, choices=(720, 480), default=[720, 480])
    parser.add_argument("--room-only", action="store_true", help="Only measure the HD room")
    args = parser.parse_args()
    if not args.uuid.startswith("GPU-") or min(args.frames, args.burst) < 1:
        parser.error("Use a GPU UUID and positive frame and burst counts")
    if args.room_only:
        args.heights = [720]
    os.environ.update(CUDA_VISIBLE_DEVICES=args.uuid, EOW_AUTO_BAKE="0",
                      VK_ICD_FILENAMES="/usr/share/vulkan/icd.d/nvidia_icd.json")
    from embodiedosworld.rendering.filament import Filament
    from embodiedosworld.sdk import Simulation
    from scripts.render_check import aim, pose, views

    args.output.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic()+args.wait
    observer = "observer" if args.scene else "kitchen"
    with Simulation("tiago", kitchen=False if args.scene else "modeled", scene=args.scene) as sim:
        sim.step(250)
        if not args.scene:
            _, eye, target, fovy = next(views(sim))
            aim(sim, eye, target, fovy)
        for preset in args.presets:
            renderer = None
            for height in args.heights:
                size = (1280, 720) if height == 720 else (640, 480)
                cameras = [observer, "head_camera"] if height == 720 else ["head_camera"]
                if args.room_only:
                    cameras = [observer]
                name = f"{preset}-{size[1]}"
                out = args.output/(name+".json")
                if out.exists():
                    raise FileExistsError(out)
                os.environ["EOW_RENDER_QUALITY"] = preset
                checks = wait_for_window(args.uuid, deadline)
                if renderer is None:
                    renderer = Filament(sim.model, sim.data, *size)
                else:
                    renderer.buffer = np.empty((size[1], size[0], 3), np.uint8)
                    renderer.renderer.target("rgb", renderer.buffer)
                if not renderer.baked:
                    raise RuntimeError("Run scripts.bake_kitchen before timing")
                record = dict(size=size, scene=args.scene or "modeled", uuid=args.uuid, preset=preset, baked=True,
                              init_checks=checks, warmups=5, frames=args.frames,
                              burst=args.burst, cameras={})
                # Setup and uploads can outlast a gap between training batches.
                for camera in cameras:
                    stats, image = measure(lambda: renderer.render(sim.data, camera),  # noqa: F821
                                           args.frames, args.burst, args.uuid, deadline)
                    stats.update(pose=pose(sim, camera, size))
                    record["cameras"][camera] = stats
                    print(name, camera, stats["mean_ms"], stats["p95_ms"], flush=True)
                    Image.fromarray(image).save(args.output/f"{name}-{camera}.png")
                    out.write_text(json.dumps(record, indent=2))
            del renderer


if __name__ == "__main__":
    main()
