"""Time the actual device camera schedules without a client, recorder or sleep."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from embodiedosworld.cli import add_scene_arguments
from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.record import settle
from embodiedosworld.sdk import Simulation


def measure(episode, seconds, kitchen="episode", *, scene=None):
    cfg = load_episode(episode, modeled=kitchen == "modeled", scene=scene)
    with Simulation(cfg["robot"], **scene_options(cfg)) as sim:
        hw = Hardware(sim, cfg, "lockstep")
        settle(sim, cfg)
        hw.sensors(0, [])
        assert sim._renderer.filament
        frames = 0
        start = perf_counter()
        for tick in range(seconds*cfg["physics_hz"]):
            if tick % cfg["camera_ticks"] == 0 or tick % cfg["decision_ticks"] == 0:
                frames += len(hw.sensors(tick, []).images)
            hw.apply(tick)
            sim.step()
        wall = perf_counter()-start
        assert not sim.data.warning.number.any()
        room = dict(scene=cfg["scene"]) if "scene" in cfg else dict(kitchen=cfg.get("kitchen", True))
        return dict(episode=episode.name, **room,
                    seconds=seconds, wall_s=wall, rtf=seconds/wall,
                    hz=cfg["physics_hz"]/cfg["camera_ticks"], frames=frames,
                    liquid=sim.liquid.backend if sim.liquid else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=2)
    add_scene_arguments(parser)
    args = parser.parse_args()
    result = measure(args.episode, args.seconds, args.kitchen, scene=args.scene)
    args.output.write_text(json.dumps(result, indent=2))
    print(result)
