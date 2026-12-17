import asyncio
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest

from embodiedosworld import cli, quickstart
from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.downloads import find
from embodiedosworld.episodes import realtime, verdict

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("invalid,success,status", [("", True, 0), ("", False, 1),
                                                  ("worker clock overrun", False, 2)])
def test_verdict(tmp_path, capsys, invalid, success, status):
    result = dict(success=success, invalid=invalid, max_lag_s=.123 if invalid else .05,
                  clock="realtime", events=[dict(task="A", rev=1, final=False, retired_by=2),
                                            dict(task="A", rev=2, final=success or bool(invalid))],
                  violations=[] if success or invalid else [dict(tick=601, forbid=["open", "drawer"])])
    (tmp_path/"result.json").write_text(json.dumps(result), encoding="utf-8")
    (tmp_path/"commands.jsonl").write_text('{"receipt":{"id":"late","state":"expired"}}\n', encoding="utf-8")
    run = verdict.summary(tmp_path)
    assert run["exit_code"] == status and run["ok"] is (status == 0)
    assert [goal["revision"] for goal in run["goals"]] == [2]
    assert run["late_commands"] == ["late"]
    verdict.show(run)
    text = capsys.readouterr().out
    assert f"\n{('PASSED', 'FAILED', 'INVALID')[status]}  " in text
    if status == 1:
        assert run["broken_rules"][0]["seconds"] == .601
        assert "0.60 s" in text and "drawer" in text


def test_help_lists_every_command(capsys):
    assert cli.main([]) == 0
    text = capsys.readouterr().out
    listed = [name for names in cli.GROUPS.values() for name in names]
    with pytest.raises(SystemExit):
        cli.main(["unknown"])
    assert sorted(re.search(r"choose from (.*)\)", capsys.readouterr().err)[1].replace("'", "").split(", ")) == sorted(listed)
    assert all(f"  {name} " in text for name in listed)


def test_a_problem_is_one_json_object(capsys):
    assert cli.main(["serve", "absent.json", "out/absent", "--json"]) == 2
    problem = json.loads(capsys.readouterr().out)
    assert problem["status"] == "error" and "absent.json" in problem["error"]


def test_no_assets_before_probe(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(quickstart.sys, "argv", ["eosworld", "quickstart"])
    def missing_gl():
        raise RuntimeError("no GL")

    monkeypatch.setattr(quickstart, "preflight", missing_gl)
    monkeypatch.setattr(quickstart.subprocess, "run", lambda *a, **k: pytest.fail("started download"))
    assert cli.main() == 2


def test_realtime_producer_propagates_failure():
    def packets():
        yield "hello"
        raise RuntimeError("worker failed")

    stream = realtime.stream(packets())
    assert next(stream) == "hello"
    with pytest.raises(RuntimeError, match="worker failed"):
        next(stream)


def test_adapter_interrupts_inflight_work_and_acks_retries(monkeypatch):
    adapter = runpy.run_path(str(ROOT/"examples/minimal_os/client.py"))
    started, stopped, replies = [], [], []

    async def plan(event):
        started.append(event.task)
        try:
            await asyncio.sleep(.3)
            pytest.fail("superseded model call completed")
        finally:
            stopped.append(event.task)

    class Stream:
        async def __aiter__(self):
            yield pb.Output(hello=pb.Hello(protocol="embodiedosworld.v1", end_tick=2600,
                                          profile=pb.RobotProfile(robot="panda")))
            for seq, event_id, op, task in [(1, 1, "add", "A"), (2, 1, "add", "A"),
                                            (3, 2, "add", "B"), (4, 3, "replace", "A"),
                                            (5, 3, "replace", "A"), (6, 4, "cancel", "B")]:
                event = pb.TaskEvent(event_id=event_id, op=op, task=task, text="lift the orange cup")
                yield pb.Output(header=pb.Header(stream_seq=seq), events=[event])
            yield pb.Output(finished=True)

        async def write(self, reply):
            replies.append(reply)
            await asyncio.sleep(0)

    monkeypatch.setitem(adapter["run"].__globals__, "plan", plan)
    stub = SimpleNamespace(Run=lambda **kwargs: Stream())
    monkeypatch.setattr(adapter["rpc"], "WorldStub", lambda channel: stub)
    asyncio.run(adapter["run"]("127.0.0.1:50051"))
    assert started == stopped == ["A", "B"]
    assert [r.header.stream_seq for r in replies] == list(range(7))
    assert [ack.event_id for r in replies for ack in r.acks] == [1, 1, 2, 3, 3, 4]
    assert [cmd.id for r in replies for cmd in r.commands] == ["reach"]


def test_asset_cache_verifies_each_file(tmp_path, monkeypatch):
    from hashlib import sha256

    fetch = runpy.run_module("embodiedosworld.downloads.fetch_kitchen")["fetch_files"]
    remote, cache = tmp_path/"source", tmp_path/"cache"
    remote.mkdir()
    (remote/"mesh").write_bytes(b"abc")
    files = {"mesh": (3, sha256(b"abc").hexdigest())}
    fetch(cache, remote.as_uri(), files, "Mesh", "a test")
    (remote/"mesh").unlink()
    fetch(cache, remote.as_uri(), files, "Mesh", "a test")
    (cache/"mesh").write_bytes(b"bad")
    (remote/"mesh").write_bytes(b"bad")
    monkeypatch.setattr(fetch.__globals__["time"], "sleep", lambda seconds: None)
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        fetch(cache, remote.as_uri(), files, "Mesh", "a test")
    (remote/"mesh").write_bytes(b"abc")
    fetch(cache, remote.as_uri(), files, "Mesh", "a test")
    assert (cache/"mesh").read_bytes() == b"abc"


def test_a_program_gets_its_own_arguments(tmp_path):
    (tmp_path/"mine.py").write_text("import sys, embodiedosworld; print(sys.argv[1:])")
    ran = subprocess.run([sys.executable, "-m", "embodiedosworld.cli", "run", "mine.py", "--help", "-x"], cwd=tmp_path,
                         capture_output=True, text=True)
    assert ran.stdout.strip() == "['--help', '-x']" and ran.returncode == 0


def test_examples_are_found_from_any_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert find("examples/street/scene.json").is_file()
    (tmp_path/"examples/street").mkdir(parents=True)
    (tmp_path/"examples/street/scene.json").touch()
    assert not find("examples/street/scene.json").is_absolute()
