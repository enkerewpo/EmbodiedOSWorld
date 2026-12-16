"""Render one documentation plate at reset with the project's Cycles pipeline."""
import argparse
from pathlib import Path

import numpy as np

from embodiedosworld import SCENES
from embodiedosworld.rendering import lightmap
from embodiedosworld.rendering.studio import author_parts
from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation


VIEWS = ["apartment-hall", "apartment-study", "connected-garden"]
# Stops added for rooms without a window and taken from the two bright studio sets.
EXPOSURE = {"apartment-hall": 1.1, "apartment-study": 2.4, "compact": -1.1, "tabletop": -.8}


def setup(key):
    scene = key.split("-")[0]
    if scene in SCENES:
        return "tiago", dict(scene=scene)
    kitchen = {"compact": True, "tabletop": False, "textured": "real"}.get(key, "modeled")
    return key if key in ROBOTS else "tiago" if key == "modeled" else "panda", dict(kitchen=kitchen)


def framing(sim, key, size):
    scene, _, name = key.partition("-")
    if scene in SCENES:
        name = name or "observer"
        camera = sim.data.camera(name)
        return dict(eye=camera.xpos.tolist(), rotation=camera.xmat.tolist(),
                    fovy=float(sim.model.camera(name).fovy[0]), size=size)
    floor = sim.model.geom("floor").pos[2]
    if key in ("modeled", "textured"):
        eye, target, angle = [-1.28, -3.55, floor+1.64], [.26, .46, floor+1.06], 38
    elif key == "compact":
        eye, target, angle = [.85, -2.95, 1.42], [.10, .45, .62], 37
    elif key == "tiago":
        eye, target, angle = [.92, -1.77, 1.08], [.21, -.10, .72], 44
    elif key == "tabletop":
        eye, target, angle = [1.22, -1.22, 1.13], [.30, 0, .22], 41
    else:
        eye, target, angle = [.91, -1.46, .72], [.25, 0, .33], 31
        if key == "piper":
            target, angle = [.20, 0, .19], 24
    back = np.subtract(eye, target)
    focus = np.linalg.norm(back)
    back /= focus
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    return dict(eye=eye, rotation=np.column_stack((right, np.cross(back, right), back)).ravel().tolist(),
                fovy=angle, focus_m=float(focus), size=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=[*ROBOTS, *SCENES, *VIEWS, "tabletop", "compact", "textured", "modeled"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", default="CPU", choices=["CUDA", "CPU"])
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--samples", type=int, default=384)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    robot, options = setup(args.key)
    with Simulation(robot, **options) as sim:
        sim.step(250)
        view = framing(sim, args.key, [448, 252] if args.preview else [1600, 900])
        name = "robot" if args.key in ROBOTS else "room"
        lightmap.generate(*author_parts(sim.model), sim.data, float(sim.model.geom("floor").pos[2]),
                           args.output, device=args.device, blender=args.blender,
                           samples=2 if args.preview else args.samples, views={name: view},
                           exposure=EXPOSURE.get(args.key, 0.))
        (args.output / f"{name}.png").rename(args.output / f"{args.key}.png")


if __name__ == "__main__":
    main()
