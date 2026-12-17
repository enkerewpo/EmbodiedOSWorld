"""Let any agent on this computer try an episode. Nothing to set up, and the model is the one your agent uses.

    eosworld run agents/local.py tidy out/tidy-1 --agent claude --model claude-haiku-5-5
    eosworld run agents/local.py tidy.change out/tidy.change-2 --layout 2 --agent claude --model claude-haiku-5-5

`--agent` knows claude, opencode and codex. For another one, write its command after `--`, with {prompt} where the
instruction goes. It finds the robot through `eosworld mcp`, `eosworld call` or `Robot()`.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.simulation import Simulation
from results import said
from run import Local, Output, Robot, transcript
from worker import EPISODES, EpisodeWorker


def command(agent, model, prompt):
    """The agent with the robot's tools. It gets no file or shell tools, because the answers lie on this disk."""
    command = [shutil.which("eosworld") or str(Path(sys.executable).with_name("eosworld")), "mcp"]
    if agent == "claude":
        servers = {"mcpServers": {"embodiedosworld": {"command": command[0], "args": command[1:]}}}
        return ["claude", "-p", "--verbose", "--output-format", "stream-json", "--model", model, "--strict-mcp-config",
                "--mcp-config", json.dumps(servers), "--setting-sources", "", "--permission-mode", "dontAsk",
                "--tools", "", "--allowedTools", "mcp__embodiedosworld", "--no-session-persistence", "--", prompt]
    if agent == "opencode":
        os.environ["OPENCODE_CONFIG_CONTENT"] = json.dumps({
            "mcp": {"embodiedosworld": {"type": "local", "command": command}},
            "permission": {"*": "deny", "embodiedosworld_*": "allow"}})
        return ["opencode", "run", "--format", "json", "--model", model, "--", prompt]
    server = "mcp_servers.embodiedosworld"
    return ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--json", "--sandbox", "read-only", "--model", model,
            "-c", f"{server}.command={json.dumps(command[0])}", "-c", f'{server}.args=["mcp"]',
            "-c", f'{server}.default_tools_approval_mode="approve"', "--", prompt]


def spent(agent, stdout):
    """Requests, tokens and dollars as far as the agent reports them."""
    reports, _ = transcript(agent, stdout)
    usage = [r["usage"] or {} for r in reports]
    prices = [r["usd"] for r in reports if r["usd"] is not None]
    turns = {json.loads(line)["message"]["id"] for line in stdout.splitlines() if '"type":"assistant"' in line}
    return dict(requests=len(turns) or None, cost_usd=round(sum(prices), 6) if prices else None,
                tokens=sum(v for u in usage for k, v in u.items() if k.endswith("tokens") and isinstance(v, int)) or None)


def main():
    # Split by hand, because Python 3.12.3, which Ubuntu has, reads a late "--" differently.
    split = sys.argv.index("--") if "--" in sys.argv else len(sys.argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     usage="%(prog)s episode out --agent NAME --model NAME [options] [-- COMMAND ...]")
    parser.add_argument("episode", choices=sorted(p.stem for p in EPISODES.glob("*.json")))
    parser.add_argument("out", type=Path, help="a new folder")
    parser.add_argument("--agent", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--layout", type=int, default=1, help="which of the three layouts of the scene")
    parser.add_argument("--seconds", type=int, default=3600, help="longest real time")
    parser.add_argument("--window", action="store_true", help="watch the robot in a window")
    args = parser.parse_args(sys.argv[1:split])
    own = sys.argv[split + 1:]
    args.out.mkdir(parents=True)
    os.environ["EOW_RENDERER"] = "classic"  # every agent sees the same pictures, whatever the computer
    path = EPISODES / f"{args.episode}.json"
    episode = load_episode(path, layout=args.layout)

    def save(file, value):
        (args.out/file).write_text(json.dumps(value, indent=2)+"\n", encoding="utf-8")

    windows = sys.platform == "win32"
    # The agent may still hold its folder for a moment on Windows.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=windows) as tmp, \
            Simulation(episode["robot"], **scene_options(episode)) as sim, \
            Local(("127.0.0.1", 0) if windows else str(Path(tmp)/"robot"), Robot) as robot:
        if args.window:
            sim.open_window()
        robot.worker = worker = EpisodeWorker(sim, episode, path.parent)
        robot.timeout, robot.inspect_name, robot.observed = .1, None, None
        line = ([part.replace("{prompt}", worker.prompt) for part in own] or
                command(args.agent, args.model, worker.prompt))
        line[0] = shutil.which(line[0]) or line[0]
        trial = "{}:{}".format(*robot.server_address) if windows else robot.server_address
        desk = Path(tmp)/"desk"
        desk.mkdir()
        start = time.monotonic()
        with subprocess.Popen(line, cwd=desk, env=os.environ | {"EOW_TRIAL": trial},
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
            output = Output(proc)
            while proc.poll() is None and worker.tick < worker.end and time.monotonic() < start + args.seconds:
                robot.handle_request()
                if sim.window:
                    sim.window.idle()
            stopped = None if proc.poll() is not None else "simulation_time" if worker.tick >= worker.end else "wall_watchdog"
            proc.terminate()
            stdout, stderr = output.close()
        wall, ticks = time.monotonic()-start, worker.tick
        verdict = worker.finish()
        np.savez_compressed(args.out/"trace.npz", qpos=np.array(worker.trace, "f4"))
        (args.out/"stdout.jsonl").write_text(stdout, encoding="utf-8")
        (args.out/"stderr.txt").write_text(stderr, encoding="utf-8")
        save("tools.json", worker.log)
        save("verdict.json", verdict)
        save("frozen.json", dict(name=args.episode, layout=args.layout))
        valid = not robot.failed and stopped != "wall_watchdog" and bool(worker.log) and (stopped or proc.returncode == 0)
        save("run.json", dict(agent=args.agent, model=args.model, isolated=False, spent=spent(args.agent, stdout), wall_s=wall,
                              active_sim_s=ticks/1000, stop_reason=stopped, valid=bool(valid), success=verdict["success"]))
    print(json.dumps(dict(valid=bool(valid), success=verdict["success"], simulated_s=ticks/1000, calls=len(worker.log))))
    if not valid:
        words = [text for kind, text in said(args.agent, stdout) if kind == "says"]
        sys.exit(f"The agent stopped with code {proc.returncode}. {words[-1] if words else stderr[-500:]}")


if __name__ == "__main__":
    main()
