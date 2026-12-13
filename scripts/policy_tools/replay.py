"""Post-trial analysis on the worker. Never available to the subject."""
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from embodiedosworld.predicates import Predicates
from embodiedosworld.scenes.compose import particle_counts
from .world import World


def replay(directory):
    verdict = json.loads((directory/"verdict.json").read_text())
    task = verdict["task"]
    with tempfile.TemporaryDirectory() as temp:
        world = World(task, Path(temp), robot=verdict["robot"])
        assert world.scene["kitchen"] == verdict["kitchen"] == "modeled"
        pred = Predicates(world.sim)
        samples = []
        data = world.sim.data
        step = world.sim.on_step

        def sample():
            row = dict(tick=world.tick)
            if task == "pour_water":
                row.update(water=particle_counts(data))
            elif task == "stow_bottle":
                row.update(door_fraction=float(pred._opening("fridge_door")),
                           inside=bool(pred.test("inside", "bottle","fridge")),
                           upright=bool(pred.test("upright", "bottle")),
                           grasped=bool(pred.test("grasped", "bottle")),
                           bottle=data.body("bottle").xpos.tolist())
            else:
                a, b = (data.body(k).xpos for k in ("cup","cup2"))
                row.update(xy_error_mm=float(np.linalg.norm((a-b)[:2])*1000),
                           height_difference_mm=float((a-b)[2]*1000))
            samples.append(row)

        def on_step():
            step()
            if world.tick % 100 == 0:
                sample()

        world.sim.on_step = on_step
        sample()
        try:
            for line in (directory/"actions.jsonl").open():
                row = json.loads(line)
                assert row["tick"] == world.tick
                if row["method"] in ("action", "wait"):
                    world.call(row["method"],row["params"])
                assert world.tick == row["end"]
            world.sim.step(min(250,world.end_tick-world.tick))
            sample()
            result = world._trial.checker.verdict()
            assert world.tick == verdict["end_tick"] and all(verdict[k] == v for k,v in result.items())
            assert not world.sim.data.warning.number.any()
            (directory/"replay.json").write_text(json.dumps(dict(
                checker_matched=True, period_ticks=100, samples=samples), indent=2)+"\n")
            print(directory, samples[-1], flush=True)
        finally:
            world._log.close()
            world.sim.on_step = None
            world.sim.close()


if __name__ == "__main__":
    for name in sys.argv[1:]:
        replay(Path(name))
