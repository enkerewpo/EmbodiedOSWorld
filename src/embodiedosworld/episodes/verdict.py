"""What happened in a finished episode, for people and for programs."""
import json
import os
from pathlib import Path

from .. import console

FILES = {
    "observer.mp4": "Video of the whole run, seen from the room",
    "result.json": "Score: every goal, every rule and when it was broken",
    "events.jsonl": "What the robot was told, and when",
    "commands.jsonl": "What your system asked the robot to do, and what became of it",
    "sensors.jsonl": "When each camera picture was taken and delivered",
    "manifest.json": "Settings, versions and checksums, to repeat the run",
    "scene.gltf": "The scene and its movement, for replay in Blender. Needs scene.bin and poses.jsonl.gz",
    "truth.npz": "True state of the simulation over time",
    "recording": "Camera pictures and actions, for training",
}
FAULTS = dict(drop_frames="camera stops sending pictures")
OPS = dict(add="Task {task}", replace="Task {task} changes", cancel="Task {task} canceled")


def _names(atom):
    return " ".join(atom) if isinstance(atom, list) else str(atom)


def _broken(rule):
    for key, words in (("forbid", "This was forbidden"), ("require", "This was required"), ("always", "This must always hold")):
        if key in rule:
            return f"{words}: {_names(rule[key])}"
    return json.dumps(rule)


def summary(root):
    """The result of the recording in the folder `root`, with the exit code of the command."""
    root = Path(root)
    result = json.loads((root/"result.json").read_text(encoding="utf-8"))
    manifest = root/"manifest.json"
    cfg = json.loads(manifest.read_text(encoding="utf-8"))["episode"] if manifest.exists() else {}
    hz = cfg.get("physics_hz", 1000)
    plan = {event["seq"]: event for event in cfg.get("events", ())}
    timeline, goals = [], []
    for event in result["events"]:
        planned = plan.get(event.get("seq"), {})
        text = planned.get("text", "")
        if event.get("op") == "fault":
            what = f"The {event['device']} {FAULTS.get(event['mode'], 'has the fault '+event['mode'])}"
            text = f"This lasts until {event['until_tick']/hz:.2f} s."
        else:
            what = OPS.get(event.get("op"), str(event.get("op"))).format(task=event.get("task"))
        timeline.append(dict(seconds=event.get("tick", 0)/hz, what=what, text=text))
        if "final" in event and "retired_by" not in event:
            goals.append(dict(task=event["task"], revision=event["rev"], seconds=event.get("tick", 0)/hz, text=text, met=event["final"],
                              missing=[name for name, ok in event.get("predicates", {}).items() if not ok]))
    with (root/"commands.jsonl").open(encoding="utf-8") as commands:
        receipts = [json.loads(line).get("receipt", {}) for line in commands]
    broken = [dict(seconds=rule["tick"]/hz, rule=_broken(rule)) for rule in result["violations"]]
    broken += [dict(seconds=event["tick"]/hz, rule=f"Instruction {event['seq']} was not acknowledged in time")
               for event in result["events"] if event.get("timely") is False]
    invalid = result.get("invalid") or result.get("error")
    status = "invalid" if invalid else "passed" if result["success"] else "failed"
    out = dict(ok=status == "passed", status=status, reason=invalid, goals=goals, broken_rules=broken,
               late_commands=sorted({r["id"] for r in receipts if r.get("state") == "expired"}),
               timeline=timeline, clock=result.get("clock"))
    if result.get("clock") == "realtime" and "max_lag_s" in result:
        out.update(max_lag_ms=round(result["max_lag_s"]*1000, 2), lag_limit_ms=result.get("lag_limit_s", .1)*1000)
    out.update(files={name: dict(path=str(root/name), what=what) for name, what in FILES.items() if (root/name).exists()},
               exit_code=dict(passed=0, failed=1, invalid=2)[status])
    return out


def show(run):
    """Print a summary for people."""
    if run["timeline"]:
        console.say("\nWhat happened", "bold")
        console.rows([(f"{e['seconds']:6.2f} s", f"{e['what']}. {e['text']}" if e["text"] else e["what"])
                      for e in run["timeline"]])
    console.say("\nResult", "bold")
    good, bad = "green", "red"
    table = [("met" if g["met"] else "not met", f"Task {g['task']}, as given at {g['seconds']:.2f} s"
              + (f". Missing: {', '.join(g['missing'])}" if g["missing"] else ""), good if g["met"] else bad)
             for g in run["goals"]]
    table += [(f"broken at {rule['seconds']:.2f} s", rule["rule"], bad) for rule in run["broken_rules"]]
    if not run["broken_rules"]:
        table.append(("rules", "None was broken", good))
    if run["late_commands"]:
        table.append(("too late", f"Commands that came after their time: {', '.join(run['late_commands'])}", "yellow"))
    if "max_lag_ms" in run:
        table.append(("timing", f"At most {run['max_lag_ms']:g} ms late, {run['lag_limit_ms']:g} ms allowed"))
    console.rows(table)
    headline = dict(passed=("PASSED", "The robot met every goal and broke no rule.", "bold green"),
                    failed=("FAILED", "The test ran correctly, but the robot did not do what was asked.", "bold red"),
                    invalid=("INVALID", f"The test itself went wrong: {run['reason']}. Do not use this score.", "bold yellow"))
    word, text, style = headline[run["status"]]
    console.say(f"\n{word}  {text}", style)
    folder = os.path.commonpath([Path(file["path"]).parent for file in run["files"].values()])
    console.say(f"\nFiles in {folder}", "bold")
    console.rows([(os.path.relpath(file["path"], folder), file["what"], "cyan") for file in run["files"].values()])
