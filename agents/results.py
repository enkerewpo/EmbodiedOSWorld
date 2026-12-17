"""Results that anybody can check. A file holds what a system told the robot, and a replay scores it again.

    python agents/results.py pack out/my-trial --by your-github-name     # a trial folder to a file in results/
    python agents/results.py check results/claude-code/*.json            # no model and no key needed

The folder comes from agents/local.py, or from `eosworld serve` for a system that speaks gRPC or ROS 2. The latter does not
know who drove the robot, so say it with --system, --kind, --model and --code.
"""
import argparse
from datetime import date
import gzip
import json
from pathlib import Path
import re
import sys

from google.protobuf.json_format import ParseDict
import numpy as np

from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.episodes.episode import Checker, due, load_episode, scene_options
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.record import settle
from embodiedosworld.simulation import Simulation
from worker import EPISODES, EpisodeWorker

RESULTS = EPISODES.parents[1] / "results"
TEST = "v1"
KINDS = ("agent", "vla", "vln", "vlm", "os")
# These only read. Repeating them would change nothing.
READS = ("capture", "depth_point", "state", "status", "wait")
FIELDS = {"schema", "test", "episode", "layout", "system", "system_version", "kind", "model", "code", "by", "date",
          "isolated", "requests", "tokens", "cost_usd", "wall_s", "end_tick", "stopped", "claim", "score", "said", "calls"}


def commands_of(path):
    """Where the commands of a gRPC trial are. They would fill pages in the result file."""
    return path.with_suffix(".commands.jsonl.gz")


def replay(result, commands=None):
    """The verdict and the states of a trial. Each call or command is repeated at its own tick."""
    path = EPISODES / f"{result['episode']}.json"
    if path not in EPISODES.glob("*.json"):
        raise ValueError(f"No episode is called {result['episode']}")
    episode = load_episode(path, layout=result["layout"])
    if result["calls"] is None:
        return repeat(episode, path.parent, commands)
    with Simulation(episode["robot"], **scene_options(episode)) as sim:
        robot = EpisodeWorker(sim, episode, path.parent)
        for call in result["calls"]:
            if not robot.tick <= call["tick"] <= result["end_tick"] <= robot.end:
                raise ValueError(f"The call at tick {call['tick']} is out of order")
            robot.advance(call["tick"]-robot.tick)
            if call["name"] not in READS:
                try:
                    robot.call(call["name"], call["arguments"])
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                    pass  # it was refused in the trial too
        robot.advance(result["end_tick"]-robot.tick)
        return robot.finish(), np.array(robot.trace, "f4")


def repeat(episode, directory, commands):
    """The verdict of a gRPC trial, from its commands and acknowledgments. The order within a tick is that of Trial."""
    with Simulation(episode["robot"], **scene_options(episode)) as sim:
        settle(sim, episode)
        hardware, checker = Hardware(sim, episode, "lockstep"), Checker(sim, episode, directory)
        waiting, faults, trace, rest = list(episode["events"]), [], [], list(reversed(commands))
        for tick in range(episode["end_tick"]+1):
            faults = [e for e in faults if tick < e["until_tick"]]
            for event in due(waiting, tick, hardware.begun):
                checker.event(event)
                if event["op"] == "fault":
                    faults.append(event)
            checker.sample(tick)
            while rest and rest[-1]["tick"] <= tick:
                row = rest.pop()
                if "ack" in row:
                    checker.ack(row["ack"], tick)
                else:
                    hardware.submit(ParseDict(row["command"], pb.Command()), tick, faults)
            hardware.apply(tick, faults)
            if tick % 40 == 0:
                trace.append(sim.data.qpos.copy())
            if tick < episode["end_tick"]:
                sim.step()
        missed = [e["seq"] for e in waiting if e["op"] != "fault"]
        verdict = checker.verdict()
        return dict(worker=verdict, missed=missed, success=verdict["success"] and not missed), np.array(trace, "f4")


def score(verdict):
    """What counts on the scoreboard."""
    orders = [e for e in verdict["worker"]["events"] if e["op"] != "fault"]
    goals = [ok for e in orders if "retired_by" not in e for ok in e.get("predicates", {}).values()]
    return dict(success=verdict["success"], goals=[sum(goals), len(goals)], undelivered=len(verdict["missed"]),
                confirmed_s=[round(e["ack_ticks"]/1000, 1) if "ack_ticks" in e else None for e in orders])


def said(agent, stdout):
    """What the agent wrote and what it did outside the robot's tools, so that a reader can judge the trial."""
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind, part, item = event.get("type"), event.get("part", {}), event.get("item", {})
        if agent == "claude" and kind == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "text":
                    yield "says", block["text"]
                if block["type"] == "tool_use" and not block["name"].startswith("mcp__embodiedosworld"):
                    yield block["name"], json.dumps(block["input"])
        if agent == "opencode" and kind == "text":
            yield "says", part.get("text", "")
        if agent == "opencode" and kind == "tool_use" and not part["tool"].startswith("embodiedosworld"):
            yield part["tool"], json.dumps(part["state"].get("input"))
        if agent == "codex" and kind == "item.completed":
            if item.get("type") == "agent_message":
                yield "says", item["text"]
            if item.get("type") == "command_execution":
                yield "shell", item["command"]


def claim(text):
    """What the agent said about its own result in its last line."""
    last = text.strip().splitlines()[-1] if text.strip() else ""
    return "not done" if "NOT_DONE" in last else "done" if "DONE" in last else None


def save(result, trial, commands=None):
    result["score"] = score(replay(result, commands)[0])
    folder = RESULTS / re.sub(r"[^\w.]+", "-", f"{result['system']} {result['model'] or ''}".lower()).strip("-")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{result['episode']}-{result['layout']}-{result['by']}-{trial.name}.json"
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    if commands:
        # Without a time stamp, so that the same trial gives the same file.
        commands_of(path).write_bytes(gzip.compress(
            "".join(json.dumps(row)+"\n" for row in commands).encode(), mtime=0))
    return path


def pack_served(trial, by, system, kind, model, code):
    """A file for results/ from the folder of `eosworld serve`."""
    if not (system and kind and code):
        raise ValueError("Say what drove the robot with --system, --kind and --code")
    episode, result = (json.loads((trial/f).read_text(encoding="utf-8")) for f in ("manifest.json", "result.json"))
    if problem := result.get("invalid") or result.get("error"):
        raise ValueError(f"{trial} is not a valid trial: {problem}")
    episode, layout = episode["episode"], episode["episode"].get("layout", 1)
    name = next((p.stem for p in sorted(EPISODES.glob("*.json")) if load_episode(p, layout=layout) == episode), None)
    if name is None:
        raise ValueError(f"{trial} did not run an episode of the scoreboard, or the episode was changed")
    if result["clock"] != episode["clock"]:
        raise ValueError(f"{name} runs with --clock {episode['clock']}")
    rows = [json.loads(line) for file in ("events", "commands")
            for line in (trial/f"{file}.jsonl").read_text(encoding="utf-8").splitlines()]
    commands = sorted(({k: row[k] for k in ("tick", "ack", "command") if k in row}
                       for row in rows if "ack" in row or "command" in row), key=lambda row: row["tick"])
    return save(dict(
        schema="result.v2", test=TEST, episode=name, layout=layout, system=system, system_version=None, kind=kind,
        model=model, code=code, by=by, date=date.today().isoformat(), isolated=False, requests=None, tokens=None,
        cost_usd=None, wall_s=round(result["elapsed_s"], 1), end_tick=episode["end_tick"], stopped=None, claim=None,
        score=None, said=[], calls=None), trial, commands)


def pack(trial, by, kind="agent", code=None):
    """A file for results/ from the folder of agents/local.py or agents/run.py."""
    run, frozen = (json.loads((trial/f).read_text(encoding="utf-8")) for f in ("run.json", "frozen.json"))
    if not run["valid"]:
        raise ValueError(f"{trial} is not a valid trial")
    stdout = (trial/"stdout.jsonl").read_text(encoding="utf-8")
    spoken = [dict(kind=kind, text=text[:4000]) for kind, text in said(run["agent"], stdout)]
    version = re.search(r'"claude_code_version":"([\d.]+)"', stdout)
    words = [s["text"] for s in spoken if s["kind"] == "says"]
    result = dict(
        schema="result.v2", test=TEST, episode=frozen["name"], layout=frozen["layout"], system=run["agent"],
        system_version=version and version[1], kind=kind, model=run["model"], code=code, by=by,
        date=date.today().isoformat(),
        isolated=run["isolated"], **run["spent"], wall_s=round(run["wall_s"], 1), end_tick=round(1000*run["active_sim_s"]),
        stopped=run["stop_reason"], claim=claim(words[-1] if words else ""), score=None, said=spoken,
        calls=[dict(tick=entry["tick"], name=entry["params"].get("name"), arguments=entry["params"].get("arguments", {}))
               for entry in json.loads((trial/"tools.json").read_text(encoding="utf-8"))])
    return save(result, trial)


def check(path):
    """What is wrong with a result file, or None."""
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("schema") != "result.v2" or set(result) != FIELDS:
        return f"expected result.v2 with the fields {', '.join(sorted(FIELDS))}"
    if result["test"] != TEST or result["kind"] not in KINDS:
        return f"expected test {TEST} and a kind out of {', '.join(KINDS)}"
    # An agent that runs out of time may not have said a word.
    if not result["said"] and not result["stopped"] and not result["code"]:
        return "what the system said is missing, and so is a link to its code. Nobody can judge the trial"
    commands = None
    if result["calls"] is None:
        with gzip.open(commands_of(path), "rt", encoding="utf-8") as file:
            commands = [json.loads(line) for line in file]
    found = score(replay(result, commands)[0])
    if found["success"] != result["score"]["success"]:
        return f"the replay gives {found}, the file says {result['score']}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    packing = commands.add_parser("pack", help="make a result file from the folder of a trial")
    packing.add_argument("trial", type=Path)
    packing.add_argument("--by", required=True, help="your GitHub name")
    packing.add_argument("--kind", choices=KINDS, help="what sort of system it is")
    packing.add_argument("--system", help="its name, for a trial of `eosworld serve`")
    packing.add_argument("--model", help="the model in it, if there is one")
    packing.add_argument("--code", help="a link to its code and settings")
    checking = commands.add_parser("check", help="replay result files and compare the scores")
    checking.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "pack":
        if (args.trial/"run.json").exists():
            return print(pack(args.trial, args.by, args.kind or "agent", args.code))
        return print(pack_served(args.trial, args.by, args.system, args.kind, args.model, args.code))
    problems = {str(path): check(path) for path in args.files}
    for path, problem in problems.items():
        print(path, problem or "ok")
    sys.exit(any(problems.values()))


if __name__ == "__main__":
    main()
