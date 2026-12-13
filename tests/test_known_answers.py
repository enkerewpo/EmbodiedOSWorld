"""Fast CPU-only slice of the same operator trajectories used by check_tasks."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import check_tasks as suite
finally:
    sys.path.pop(0)


def test_matrix_inventory():
    cases = list(suite.matrix())
    assert len({case.key for case in cases}) == len(cases)
    for robot in suite.ROBOTS:
        references = [c for c in cases if c.robot == robot and c.control == "reference"]
        files = {Path(check["final"]).name for c in references
                 for check in suite.episode(c)["checks"] if "final" in check}
        assert files == {path.name for path in (ROOT / "tasks").glob("*.bddl")}
        manifests = {p.stem for p in suite.EPISODES.glob("*.json")
                     if not p.name.endswith(".result.json")}
        assert manifests <= {case.name for case in references}
        for case in references:
            assert any(c.robot == robot and c.name == case.name and c.control != "reference"
                       for c in cases)


@pytest.mark.parametrize("task,robot,control", [
    ("lift_cup", "panda", "reference"),
    ("lift_cup", "panda", "idle"),
    ("lift_cup", "tiago", "undo"),
    ("replace", "tiago", "reference"),
    ("pour_water", "panda", "nested_cup"),
])
def test_known_answer(task, robot, control):
    case = suite.Case(task, robot, control)
    result = suite.run_case(case)
    assert suite.matches(case, result), result
    if control == "nested_cup":
        assert result["particles"] == {"cup": 8, "mug": 0, "bowl": 0}
        assert result["failure"].startswith("(filled bowl water)")


def test_user_wording_covers_matrix():
    for case in suite.matrix():
        if case.control != "reference":
            continue
        messages = [e["text"] for e in suite.episode(case)["events"] if e["op"] != "fault"]
        assert all(" " in t and "_" not in t for t in messages)
        if case.name == "bottom_drawer":
            assert "lower" in messages[0]
        if case.name in ("showcase_stack", "reverse_stack"):
            assert messages == [suite.TASK_TEXT["showcase_stack"]]
            assert all(word in messages[0] for word in ("blue", "pink", "Either"))
