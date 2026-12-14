"""Results that anybody can check. A file holds what an agent told the robot, and a replay scores it again.

    python agents/results.py pack out/my-trial --by your-github-name     # a trial folder to a file in results/
    python agents/results.py check results/claude-code/*.json            # no model and no key needed
"""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys

import numpy as np

from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.simulation import Simulation
from worker import EPISODES, EpisodeWorker

RESULTS = EPISODES.parents[1] / "results"
# These only read. Repeating them would change nothing.
READS = ("capture", "depth_point", "state", "status", "wait")
FIELDS = {"schema", "episode", "clock", "agent", "agent_version", "model", "by", "date", "isolated", "requests", "tokens",
          "cost_usd", "wall_s", "end_tick", "stopped", "claim", "score", "said", "calls"}


def replay(result):
    """The verdict and the states of a trial. Each call is repeated at its own tick."""
    path = EPISODES / f"{result['episode']}.json"
    if path not in EPISODES.glob("*.json"):
        raise ValueError(f"No episode is called {result['episode']}")
    episode = load_episode(path)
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


def score(verdict):
    """What counts on the scoreboard."""
    orders = verdict["worker"]["events"]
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


def pack(trial, by):
    """One file for results/ from the folder of a trial."""
    run, frozen = (json.loads((trial/f).read_text(encoding="utf-8")) for f in ("run.json", "frozen.json"))
    if not run["valid"]:
        raise ValueError(f"{trial} is not a valid trial")
    stdout = (trial/"stdout.jsonl").read_text(encoding="utf-8")
    spoken = [dict(kind=kind, text=text[:4000]) for kind, text in said(run["agent"], stdout)]
    version = re.search(r'"claude_code_version":"([\d.]+)"', stdout)
    words = [s["text"] for s in spoken if s["kind"] == "says"]
    result = dict(
        schema="result.v1", episode=frozen["name"], clock=frozen["clock"], agent=run["agent"],
        agent_version=version and version[1], model=run["model"], by=by, date=date.today().isoformat(),
        isolated=run["isolated"], **run["spent"], wall_s=round(run["wall_s"], 1), end_tick=round(1000*run["active_sim_s"]),
        stopped=run["stop_reason"], claim=claim(words[-1] if words else ""), score=None, said=spoken,
        calls=[dict(tick=entry["tick"], name=entry["params"].get("name"), arguments=entry["params"].get("arguments", {}))
               for entry in json.loads((trial/"tools.json").read_text(encoding="utf-8"))])
    result["score"] = score(replay(result)[0])
    folder = RESULTS / re.sub(r"[^\w.]+", "-", f"{result['agent']} {result['model']}".lower())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{result['episode']}-{result['clock']}-{by}-{trial.name}.json"
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False)+"\n", encoding="utf-8")
    return path


def check(path):
    """What is wrong with a result file, or None."""
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("schema") != "result.v1" or set(result) != FIELDS:
        return f"expected result.v1 with the fields {', '.join(sorted(FIELDS))}"
    if result["clock"] not in ("waits", "runs"):
        return "clock is waits or runs"
    if not result["said"] and not result["stopped"]:  # an agent that runs out of time may not have said a word
        return "what the agent said is missing, so nobody can judge the trial"
    found = score(replay(result)[0])
    if found["success"] != result["score"]["success"]:
        return f"the replay gives {found}, the file says {result['score']}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    packing = commands.add_parser("pack", help="make a result file from the folder of a trial")
    packing.add_argument("trial", type=Path)
    packing.add_argument("--by", required=True, help="your GitHub name")
    checking = commands.add_parser("check", help="replay result files and compare the scores")
    checking.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "pack":
        return print(pack(args.trial, args.by))
    problems = {str(path): check(path) for path in args.files}
    for path, problem in problems.items():
        print(path, problem or "ok")
    sys.exit(any(problems.values()))


if __name__ == "__main__":
    main()
