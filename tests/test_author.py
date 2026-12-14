import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from embodiedosworld import author
from embodiedosworld.scenes import files
from embodiedosworld.episodes.episode import load_episode

STUDIO = Path(__file__).parents[1]/"examples/studio"


def write(tmp_path, change):
    scene = json.loads((STUDIO/"scene.json").read_text(encoding="utf-8"))
    change(scene)
    path = tmp_path/"scene.json"
    path.write_text(json.dumps(scene), encoding="utf-8")
    return path


def entry(scene, name):
    return next(e for e in scene["blocks"] if e.get("name") == name)


def test_example_is_clean_and_solvable():
    report = author.check(STUDIO/"scene.json", task=STUDIO/"tidy.bddl")
    assert report["ok"], report
    assert {"block.n.01_1", "block.n.01_2", "basket.n.01_1", "sideboard.n.01_1"} <= set(report["names"])
    assert any("block.n.01_1" in note and "can be grasped" in note for note in report["notes"])
    result = author.attempt(STUDIO/"scene.json", STUDIO/"tidy.bddl", STUDIO/"solve.py")
    assert result["ok"], result


def test_doing_nothing_does_not_pass(tmp_path):
    idle = tmp_path/"idle.py"
    idle.write_text("def solve(sim, where):\n    sim.step(100)\n", encoding="utf-8")
    result = author.attempt(STUDIO/"scene.json", STUDIO/"tidy.bddl", idle)
    assert not result["ok"] and not all(result["goal"].values())


@pytest.mark.parametrize("change, message", [
    (lambda s: entry(s, "sofa.n.01_1").update(at=[1.5, -2.5]), "sofa.n.01_1 overlaps a wall"),
    (lambda s: entry(s, "sofa.n.01_1").update(block="couch"), "unknown block 'couch'"),
    (lambda s: entry(s, "sofa.n.01_1").update(parts={"drawer": "cabinet.n.01_7"}), "sofa has no part 'drawer'"),
    (lambda s: entry(s, "block.n.01_1").update(at=[1, 0]), "is off table.n.02_1"),
    (lambda s: entry(s, "block.n.01_1").update(on="sofa.n.01_9"), "nothing can stand on 'sofa.n.01_9'"),
    (lambda s: entry(s, "block.n.01_1").update(options={"color": "pink"}), "unknown color 'pink'"),
    (lambda s: entry(s, "block.n.01_2").update(name="block.n.01_1"), "already taken"),
    (lambda s: entry(s, "block.n.01_2").update(at=[.05, -.22]), "start inside each other"),
])
def test_mistakes_are_named(tmp_path, change, message):
    report = author.check(write(tmp_path, change))
    assert not report["ok"]
    assert any(message in problem for problem in report["problems"]), report["problems"]


def test_task_is_checked_against_the_scene(tmp_path):
    text = (STUDIO/"tidy.bddl").read_text(encoding="utf-8")
    met = tmp_path/"met.bddl"
    met.write_text(text[:text.index("(:goal")]+"(:goal (ontop ?mug.n.04_1 ?table.n.02_1))\n)\n", encoding="utf-8")
    problems = author.check(STUDIO/"scene.json", task=met)["problems"]
    assert any("already met" in p for p in problems), problems
    absent = tmp_path/"absent.bddl"
    absent.write_text(text.replace("mug.n.04", "cup.n.01"), encoding="utf-8")
    problems = author.check(STUDIO/"scene.json", task=absent)["problems"]
    assert any("cup.n.01_1 not in the scene" in p for p in problems), problems


@pytest.mark.parametrize("base", files.BASES)
@pytest.mark.parametrize("robot", ["panda", "tiago"])
def test_objects_can_be_added_to_every_built_in_room(tmp_path, base, robot):
    path = tmp_path/"scene.json"
    path.write_text(json.dumps(dict(schema="scene.v1", base=base, blocks=[
        dict(block="mug", name="mug.n.04_1", on="table.n.02_1", at=[0, -.05])])), encoding="utf-8")
    report = author.check(path, robot)
    assert report["ok"], report


def test_episode_carries_its_scene(tmp_path):
    output = STUDIO/"episode.json"
    saved = output.read_text(encoding="utf-8")
    text = json.loads(saved)["events"][0]["text"]
    author.episode(STUDIO/"scene.json", STUDIO/"tidy.bddl", text, tmp_path/"episode.json")
    assert load_episode(tmp_path/"episode.json")["scene"] == json.loads((STUDIO/"scene.json").read_text(encoding="utf-8"))
    assert load_episode(output)["scene"]["schema"] == "scene.v1"


def test_command_prints_json():
    out = subprocess.run([sys.executable, "-m", "embodiedosworld.cli", "assets"],
                         capture_output=True, text=True, check=True).stdout
    listed = json.loads(out)["blocks"]
    assert {"elevator", "sofa", "mug"} <= {name for category in listed.values() for name in category}


@pytest.mark.parametrize("page", ["index", "blocks", "author"])
def test_scenes_in_the_documentation_work(tmp_path, page):
    text = (STUDIO.parents[1]/"docs"/f"{page}.md").read_text(encoding="utf-8")
    example = next(block for block in re.findall(r"```json\n(\{.*?)```", text, re.S) if '"blocks"' in block)
    path = tmp_path/"scene.json"
    path.write_text(json.dumps({"schema": "scene.v1", "ground": "paving"} | json.loads(example)
                               if page == "index" else json.loads(example)), encoding="utf-8")
    report = author.check(path)
    assert report["ok"], report
