"""Prepare Cycles input from the live RGB geometry, then bake or render views."""
import argparse
import json
from pathlib import Path

from embodiedosworld import SCENES
from embodiedosworld.rendering import lightmap
from embodiedosworld.scenes import environments
from embodiedosworld.rendering.studio import parts
from embodiedosworld.simulation import Simulation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robot", default="tiago")
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--samples", type=int)
    parser.add_argument("--cameras", type=Path, help="Render references instead of baking")
    parser.add_argument("--output", type=Path, default=Path("out/cycles"))
    parser.add_argument("--device", choices=("CPU", "CUDA", "OPTIX", "METAL", "HIP"), default="CPU")
    room = parser.add_mutually_exclusive_group()
    room.add_argument("--scene", help=f"{', '.join(SCENES)} or a scene file")
    room.add_argument("--kitchen", choices=("real", "modeled"), default="real")
    args = parser.parse_args()
    if args.samples is None:
        args.samples = environments.SAMPLES if args.scene else lightmap.SAMPLES
    views = {}
    if args.cameras:
        cameras = json.loads(args.cameras.read_text(encoding="utf-8"))
        views = {k: cameras[k] for k in ("room", "robot", "table", "head_camera") if k in cameras}
        if args.kitchen == "modeled" or args.scene:
            for key in ("portrait", "external", "wrist"):
                if key in cameras:
                    views[key] = cameras[key]
    with Simulation(args.robot, kitchen=False if args.scene else args.kitchen, scene=args.scene) as sim:
        sim.step(250)
        draws, images = parts(sim.model)
        path = args.output if views else lightmap.cache_path(draws, images, sim.data, args.samples)
        if not views and lightmap.ready(path):
            print("Using", path.name)
            return
        lightmap.generate(draws, images, sim.data, float(sim.model.geom("floor").pos[2]),
                           path, blender=args.blender, device=args.device, samples=args.samples,
                           views=views)
        print("Created", path.name)


if __name__ == "__main__":
    main()
