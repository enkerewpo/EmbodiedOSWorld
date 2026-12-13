import json
from pathlib import Path
import subprocess
import sys

import pytest

from embodiedosworld import author
from embodiedosworld.scenes import files
from embodiedosworld.episodes.episode import load_episode
from embodiedosworld.sdk import Simulation

STUDIO = Path(__file__).parents[1]/"examples/studio"


def write(tmp_path, change):
    scene = json.loads((STUDIO/"scene.json").read_text())
    change(scene)
    path = tmp_path/"scene.json"
    path.write_text(json.dumps(scene))
    return path


def test_example_is_clean_and_solvable():
    report = author.check(STUDIO/"scene.json", task=STUDIO/"tidy.bddl")
    assert report["ok"], report
    assert {"block.n.01_1", "block.n.01_2", "basket.n.01_1", "sideboard.n.01_1"} <= set(report["names"])
    assert any("block.n.01_1" in note and "can be grasped" in note for note in report["notes"])
    result = author.attempt(STUDIO/"scene.json", STUDIO/"tidy.bddl", STUDIO/"solve.py")
    assert result["ok"], result


def test_doing_nothing_does_not_pass(tmp_path):
    idle = tmp_path/"idle.py"
    idle.write_text("def solve(sim, where):\n    sim.step(100)\n")
    result = author.attempt(STUDIO/"scene.json", STUDIO/"tidy.bddl", idle)
    assert not result["ok"] and not all(result["goal"].values())


@pytest.mark.parametrize("change, message", [
    (lambda s: s["furniture"][1].update(at=[1.5, -2.5]), "sofa.n.01_1 overlaps a wall"),
    (lambda s: s["furniture"][1].update(asset="couch"), "unknown asset 'couch'"),
    (lambda s: s["objects"][0].update(at=[1, 0]), "is off table.n.02_1"),
    (lambda s: s["objects"][0].update(on="sofa.n.01_9"), "nothing can stand on 'sofa.n.01_9'"),
    (lambda s: s["objects"][1].update(name="block.n.01_1"), "already taken"),
    (lambda s: s["objects"][1].update(at=[.05, -.22]), "start inside each other"),
])
def test_mistakes_are_named(tmp_path, change, message):
    report = author.check(write(tmp_path, change))
    assert not report["ok"]
    assert any(message in problem for problem in report["problems"]), report["problems"]


def test_task_is_checked_against_the_scene(tmp_path):
    text = (STUDIO/"tidy.bddl").read_text()
    met = tmp_path/"met.bddl"
    met.write_text(text[:text.index("(:goal")]+"(:goal (ontop ?mug.n.04_1 ?table.n.02_1))\n)\n")
    problems = author.check(STUDIO/"scene.json", task=met)["problems"]
    assert any("already met" in p for p in problems), problems
    absent = tmp_path/"absent.bddl"
    absent.write_text(text.replace("mug.n.04", "cup.n.01"))
    problems = author.check(STUDIO/"scene.json", task=absent)["problems"]
    assert any("cup.n.01_1 not in the scene" in p for p in problems), problems


@pytest.mark.parametrize("base", files.BASES)
@pytest.mark.parametrize("robot", ["panda", "tiago"])
def test_objects_can_be_added_to_every_built_in_room(tmp_path, base, robot):
    path = tmp_path/"scene.json"
    path.write_text(json.dumps(dict(schema="scene.v1", base=base, objects=[
        dict(asset="mug", name="mug.n.04_1", on="table.n.02_1", at=[0, -.05])])))
    report = author.check(path, robot)
    assert report["ok"], report


def test_every_asset_builds():
    for name in files.FURNITURE:
        scene = dict(schema="scene.v1", room=dict(x=[-4, 4], y=[-4, 4]), furniture=[dict(asset=name, at=[2.5, 2])])
        Simulation("panda", scene=scene).close()
    for name in files.ITEMS:
        scene = dict(schema="scene.v1", room=dict(x=[-4, 4], y=[-4, 4]),
                     objects=[dict(asset=name, name="thing.n.01_1", on="table.n.02_1", at=[0, 0])])
        Simulation("panda", scene=scene).close()


def test_episode_carries_its_scene(tmp_path):
    output = STUDIO/"episode.json"
    saved = output.read_text()
    text = json.loads(saved)["events"][0]["text"]
    author.episode(STUDIO/"scene.json", STUDIO/"tidy.bddl", text, tmp_path/"episode.json")
    assert load_episode(tmp_path/"episode.json")["scene"] == json.loads((STUDIO/"scene.json").read_text())
    assert load_episode(output)["scene"]["schema"] == "scene.v1"


def test_command_prints_json():
    out = subprocess.run([sys.executable, "-m", "embodiedosworld.author", "assets"],
                         capture_output=True, text=True, check=True).stdout
    assert set(json.loads(out)["objects"]) == set(files.ITEMS)
