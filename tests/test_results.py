"""A result counts only if its commands do what it says."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents"))
import results
sys.path.pop(0)

SAVED = ROOT / "tests" / "result.json"  # an agent that tidied two blocks


def altered(tmp_path, **changes):
    path = tmp_path / "result.json"
    path.write_text(json.dumps(json.loads(SAVED.read_text(encoding="utf-8")) | changes), encoding="utf-8")
    return path


def test_replay_confirms_a_result():
    assert results.check(SAVED) is None


def test_a_better_score_is_found_out(tmp_path):
    result = json.loads(SAVED.read_text(encoding="utf-8"))
    assert result["score"]["success"]
    assert "replay" in results.check(altered(tmp_path, calls=result["calls"][:20]))


def test_a_silent_agent_is_not_accepted(tmp_path):
    assert "missing" in results.check(altered(tmp_path, said=[]))


@pytest.mark.parametrize("changes", [dict(episode="../../README"), dict(end_tick=10**9), dict(end_tick=1)])
def test_bad_files_are_refused(tmp_path, changes):
    with pytest.raises(ValueError):
        results.check(altered(tmp_path, **changes))


def test_claims():
    assert [results.claim(t) for t in ("All good.\nDONE", "It failed. NOT_DONE", "Both blocks are in.", "")] == \
        ["done", "not done", None, None]
