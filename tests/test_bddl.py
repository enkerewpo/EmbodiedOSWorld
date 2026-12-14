"""Exercise the installed BEHAVIOR parser on every shipped problem, unmodified."""
import json
from pathlib import Path

import bddl
from bddl.parsing import parse_domain, parse_predicates, parse_problem, scan_tokens
import pytest

from embodiedosworld.predicates import load_task, Predicates

ROOT = Path(__file__).parents[1]
TASKS = ROOT / "tasks"
DATA = Path(bddl.__file__).parent / "generated_data"
DOMAIN = ROOT / "src/embodiedosworld/domain_embodiedosworld.bddl"


def test_domain_matches_behavior_signatures():
    _, header, requirements, declarations = scan_tokens(filename=DOMAIN)
    assert header == ["domain", "embodiedosworld"]
    _, supported, _, _, behavior = parse_domain("omnigibson")
    assert requirements == [":requirements", *supported]
    assert declarations[0] == ":predicates"
    local = parse_predicates(declarations[1:])
    assert len(local) == len(declarations) - 1
    assert local.keys() - behavior.keys() == {
        "close", "in", "in_region", "upright", "lifted", "no_spill", "state",
    }
    for name in local.keys() & behavior.keys():
        assert len(local[name]) == len(behavior[name]), name


@pytest.fixture(scope="module")
def synsets():
    return set(json.loads((DATA / "propagated_annots_canonical.json").read_text(encoding="utf-8"))) | {"agent.n.01"}


@pytest.mark.parametrize("path", sorted(TASKS.rglob("*.bddl")), ids=lambda path: path.stem)
def test_official_parser(path, synsets):
    name, objects, initial, goals = parse_problem(
        path.stem, 0, "embodiedosworld", predefined_problem=path.read_text(encoding="utf-8"))
    assert name == path.stem + "-0"
    assert objects.keys() <= synsets
    assert ["ontop", "agent.n.01_1", "floor.n.01_1"] in initial
    for category, instances in objects.items():
        assert instances == [f"{category}_{i+1}" for i in range(len(instances))]
    task = load_task(path)
    assert len(task.goals) == len(goals) > 0
    assert len(task.initial) + len(task.rooms) == len(initial)
    assert set(task.rooms.values()) <= set((DATA / "allowed_room_types.csv").read_text(encoding="utf-8").splitlines())
    assert all(key != value for key, value in task.bindings.items())


def test_gripper_and_legacy_labels(tmp_path):
    path = tmp_path / "grasp.bddl"
    path.write_text("""(define (problem grasp-0) (:domain embodiedosworld)
        (:objects agent.n.01_1 - agent.n.01 cup.n.01_1 - cup.n.01)
        (:init (not (touching agent.n.01_1 cup.n.01_1)))
        (:goal (grasped ?agent.n.01_1 ?cup.n.01_1)))""", encoding="utf-8")
    standard = load_task(path)
    path.write_text("""(define (problem grasp) (:domain kitchen)
        (:objects cup - cup.n.01) (:init (released cup)) (:goal (grasped cup)))""", encoding="utf-8")
    legacy = load_task(path)
    reader = object.__new__(Predicates)
    reader.fingers = ("left", "right")
    for fingers in (set(), {"left"}, {"left", "right"}):
        reader._touching = lambda item, finger: item == "cup" and finger in fingers
        assert standard.checks(reader, initial=True) == legacy.checks(reader, initial=True) == {
            "(released cup)": not fingers}
        assert standard.checks(reader) == legacy.checks(reader) == {"(grasped cup)": len(fingers) == 2}


@pytest.mark.parametrize("domain,goal", [
    ("omnigibson", "(grasped ?cup.n.01_1)"),
    ("omnigibson", "(upright ?cup.n.01_1)"),
    ("embodiedosworld", "(grasped ?cup.n.01_1)"),
    ("embodiedosworld", "(filled ?cup.n.01_1)"),
    ("embodiedosworld", "(released ?cup.n.01_1)"),
    ("embodiedosworld", "(closed ?cup.n.01_1)"),
    ("unknown", "(open ?cup.n.01_1)"),
])
def test_domain_boundaries(tmp_path, domain, goal):
    path = tmp_path / "invalid.bddl"
    path.write_text(f"""(define (problem invalid) (:domain {domain})
        (:objects cup.n.01_1 - cup.n.01) (:init) (:goal {goal}))""", encoding="utf-8")
    with pytest.raises(ValueError):
        load_task(path)


def test_legacy_binding_key():
    path = TASKS / "open_drawer.bddl"
    key = "cabinet.n.01_1"
    current = load_task(path, {key: "drawer_bottom"})
    assert current.bindings[key] == "drawer_bottom"
    assert current.bindings == load_task(path, {"drawer_top": "drawer_bottom"}).bindings
    with pytest.raises(ValueError, match="duplicate"):
        load_task(path, {key: "drawer_top", "drawer_top": "drawer_bottom"})


def test_unmodified_behavior_pouring_problem():
    source = Path(bddl.__file__).parent / "activity_definitions/pouring_water_in_a_glass/problem0.bddl"
    goal = load_task(source, {"water_glass.n.02_1": "bowl", "countertop.n.01_1": "table"})
    reader = object.__new__(Predicates)
    facts = {("ontop", "bowl", "table")}
    reader.test = lambda *atom: atom in facts
    assert goal.checks(reader) == {
        "(ontop ?water_glass.n.02_1 ?countertop.n.01_1)": True,
        "(filled ?water_glass.n.02_1 ?water.n.06_1)": False,
    }
    facts.add(("filled", "bowl", "water"))
    assert goal(reader)
