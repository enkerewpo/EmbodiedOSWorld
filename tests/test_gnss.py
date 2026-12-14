from pathlib import Path

import numpy as np
import pytest

from embodiedosworld.scenes import files
from embodiedosworld.episodes.episode import load_episode
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.simulation import Simulation

EPISODE = Path(__file__).parents[1]/"episodes/changes.json"
SCENE = dict(schema="scene.v1", ground="paving", gnss=dict(latitude=51.4779, longitude=0., altitude=46.),
             blocks=[dict(block="pallet_rack", name="rack", at=[0, 1.2])])


@pytest.fixture
def sim():
    with Simulation("tiago", scene=SCENE) as sim:
        yield sim


def listen(sim, seconds):
    """Errors in meters and fixes of every epoch while the robot stands still."""
    errors, fixes = [], []
    for _ in range(int(10*seconds)):
        sim.step(100)
        seen = sim.gnss.read()
        fixes.append(seen["fix"])
        if seen["fix"] != "none":
            at = sim.gnss.to_scene(seen["latitude"], seen["longitude"], seen["altitude_m"])
            errors.append(np.linalg.norm((at-sim.gnss.antenna())[:2]))
    return np.array(errors), fixes


def test_open_sky_gives_an_rtk_fix(sim):
    errors, fixes = listen(sim, 10)
    assert fixes[0] == "float" and fixes[-1] == "fixed"
    assert errors[fixes.index("fixed"):].max() < .03 < errors[0]


def test_losing_corrections_costs_the_fix_and_returns_later(sim):
    listen(sim, 10)
    sim.gnss.corrections_from = sim.data.time+12.5
    errors, fixes = listen(sim, 12)
    assert fixes[0] == "fixed" and fixes[-1] == "single" and errors[-1] > .03
    assert listen(sim, 10)[1][-1] == "fixed"


def test_no_position_under_a_roof(tmp_path):
    (tmp_path/"roof.py").write_text("""from embodiedosworld.blocks import Block


class Roof(Block):
    size = (40., 40., 3.)

    def build(self, a):
        a.box("concrete", (0, 0, 2.9), (40., 40., .2))
""", encoding="utf-8")
    roof = dict(block=str(tmp_path/"roof.py"), name="roof", at=[0, 0])
    with Simulation("tiago", scene=dict(SCENE, blocks=[roof])) as sim:
        assert len(sim.gnss.visible()[0]) < 4
        assert sim.gnss.read()["fix"] == "none"


def test_fault_on_the_wire(sim):
    cfg = load_episode(EPISODE)
    cfg.update(robot="tiago", scene=files.read(SCENE), checks=[])
    cfg.pop("legacy_objects", None)
    jam = dict(seq=1, tick=100, op="fault", device="gnss", mode="jam", until_tick=500, visibility="sensor_only")
    cfg["events"] = [jam]
    hw, fixes = Hardware(sim, cfg, "lockstep"), []
    for tick in range(1000):
        faults = [jam] if jam["tick"] <= tick < jam["until_tick"] else []
        hw.apply(tick, faults)
        if tick % 100 == 50:
            fixes.append(hw.sensors(tick, faults).gnss.fix)
        sim.step()
    assert fixes == ["float"]*2+["none"]*4+["float"]*4


def test_position_must_be_on_earth():
    with pytest.raises(ValueError, match="latitude"):
        files.read(dict(SCENE, gnss=dict(latitude=120, longitude=0)))
