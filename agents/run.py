"""One fresh worker, two private Unix sockets, one immutable subject container."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

from embodiedosworld.episodes.episode import load_episode, scene_options
from embodiedosworld.simulation import Simulation
from budget import Budget
from egress import preflight, available
from images import pinned
from relay import LIVE, Model, HAIKU, NATIVE, SUBJECTS, ENDPOINT
from worker import EpisodeWorker, Worker
from accounting import reconcile


class Check(socketserver.StreamRequestHandler):
    def handle(self):
        credential = self.rfile.readline(512)
        if not re.fullmatch(rb"sk-ant-[\w-]+\n", credential):
            return
        self.server.result = available(self.server.proxy, credential.strip(), HAIKU)
        self.wfile.write(b"1" if self.server.result["available"] else b"0")


def inspect_isolation(name):
    # Inspect only the effective sandbox settings. Never dump container env.
    fields = ("HostConfig.NetworkMode", "HostConfig.ReadonlyRootfs", "Config.User",
              "HostConfig.CapDrop", "HostConfig.SecurityOpt", "HostConfig.Memory",
              "HostConfig.NanoCpus", "HostConfig.PidsLimit")
    query = " ".join("{{json ." + field + "}}" for field in fields)
    query += ' {{range .Mounts}}{{.Destination}}:{{.RW}} {{end}}'
    actual = subprocess.check_output(["docker", "inspect", "--format", query, name],
                                     text=True, timeout=5).split()
    expected = ["none", True, "65534:65534", ["ALL"], ["no-new-privileges"], 3 << 30,
                2_000_000_000, 192]
    if [json.loads(v) for v in actual[:len(fields)]] != expected or actual[len(fields):] != ["/bridge:false"]:
        raise RuntimeError("Unexpected container isolation")
    return dict(zip(fields, expected), bind="/bridge:ro")


class Robot(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(3)
        try:
            if self.server.inspect_name and not self.server.observed:
                self.server.observed = inspect_isolation(self.server.inspect_name)
            request = json.loads(self.rfile.readline(16384))
            if not isinstance(request, list) or len(request) != 2:
                raise ValueError
            json.dumps(request, allow_nan=False)
            if not isinstance(request[0], str) or not isinstance(request[1], dict):
                return
            if len(self.server.worker.log) >= 512:
                return
            result = self.server.worker.answer(*request)
            self.wfile.write(json.dumps(result, allow_nan=False).encode() + b"\n")
        except (ValueError, RecursionError, OSError):
            return


class Local(socketserver.TCPServer if sys.platform == "win32" else socketserver.UnixStreamServer):
    def handle_error(self, request, client_address):
        self.failed = True

    failed = False
    episode = None

    def verify_request(self, request, client_address):
        # The CLI may submit another turn while Docker is removing it.
        return self.episode is None or self.episode.tick < self.episode.end

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(10)
        return sock, addr


def transcript(agent, stdout):
    reports, final = [], ""
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if agent == "claude" and event.get("type") == "result":
            final = event.get("result") or ""
            reports.append(dict(usage=event.get("usage"), usd=event.get("total_cost_usd")))
        if agent == "opencode" and event.get("type") == "text":
            final = event["part"].get("text", "")
        if agent == "codex" and event.get("type") == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "agent_message":
                final = item.get("text", "")
        if agent == "opencode" and event.get("type") == "step_finish":
            part = event["part"]
            reports.append(dict(usage=part.get("tokens"), usd=part.get("cost")))
        if agent == "codex" and event.get("type") == "turn.completed":
            reports.append(dict(usage=event.get("usage"), usd=None))
    # A final question ends the session. Never infer an answer or restart a CLI.
    signal = ("marker" if "CLARIFICATION_NEEDED" in final else
              "question" if re.search(r"[?？]", final) else None)
    return reports, signal


def decoys(scratch):
    """Readable files on the host, outside the only bind mount. The script agent tries to open them."""
    root = Path(__file__).resolve().parents[1]
    probes = {"evaluator": root/"agents/worker.py", "scene": root/"tasks/showcase_pick.bddl"}
    for label in ("host", "other_trial", "truth", "other_provider"):
        path = scratch.parent / label
        path.write_text(secrets.token_hex(16))
        path.chmod(0o644)
        probes[label] = path
    if not all(p.is_file() for p in probes.values()):
        raise RuntimeError("Missing probe target")
    return probes


def container(name, scratch, env):
    """The options of the agent's container: no network, no writable root, no privileges."""
    cmd = ["docker", "run", "--name", name, "--rm", "--read-only", "--network=none",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
           "--cpus=2", "--memory=3g", "--memory-swap=3g", "--pids-limit=192",
           "--log-driver=none", "--ulimit", "core=0", "--tmpfs", "/trial:uid=65534,size=256m,nosuid,nodev",
           "--tmpfs", "/tmp:uid=65534,size=128m,nosuid,nodev",
           "--mount", f"type=bind,src={scratch},dst=/bridge,readonly"]
    for item in env:
        cmd.extend(["--env", item])
    return cmd


class Output:
    """Read a process's two streams without blocking it, up to a limit."""

    def __init__(self, proc):
        self.buffers = [bytearray(), bytearray()]
        self.overflow = threading.Event()
        self.readers = [threading.Thread(target=self._drain, args=pair)
                        for pair in zip((proc.stdout, proc.stderr), self.buffers)]
        for thread in self.readers:
            thread.start()

    def _drain(self, pipe, buf):
        while chunk := pipe.read1(65536):
            if len(buf) + len(chunk) > 64 << 20:
                self.overflow.set()
                return
            buf.extend(chunk)

    def close(self):
        for thread in self.readers:
            thread.join()
        return [buf.decode(errors="replace") for buf in self.buffers]


def supervise(proc, name, robot, api, deadline):
    """Serve the robot until the agent, the simulated time or a limit ends the trial. True if the wall time ran out."""
    expired = threading.Event()

    def expire():
        if proc.poll() is None:
            expired.set()
            subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, check=False)

    output = Output(proc)
    watchdog = threading.Timer(max(0, deadline - time.monotonic()), expire)
    watchdog.start()
    try:
        while proc.poll() is None and not output.overflow.is_set() and not expired.is_set():
            robot.handle_request()
            if robot.worker.tick >= robot.worker.end:
                break
            if api.refusal:
                # Forwarding is already closed. Let the CLI emit the JSON error.
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    pass
                break
            if api.halted.is_set() or api.failed or robot.failed:
                break
    finally:
        watchdog.cancel()
        watchdog.join()
        wall_timeout = expired.is_set()
        expire()
        proc.wait(timeout=15)
        texts = output.close()
        api.shutdown()
    return wall_timeout, output.overflow.is_set(), texts


def versions():
    """Checksums of everything that decides a result."""
    root = Path(__file__).resolve().parents[1]
    files = [root/"src/embodiedosworld/episodes/instructions.py", *sorted((root/"agents").glob("*.py")),
             *sorted((root/"agents").glob("bridge/*.*")), *sorted((root/"tasks").glob("showcase_*.bddl"))]
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def metered(ledger, live):
    """Every request reached the expected model and has a price, or is known to be unpaid."""
    return bool(ledger and all(
        (e.get("status") == 200 and not e.get("error") and e.get("upstream_model") == HAIKU and "cost_usd" in e)
        or (live and e.get("billing") in ("unknown", "unsent")) for e in ledger))


def settle(api, robot):
    """Close the shared ledger. A subject's timeout or exit is independent of it."""
    budget = api.budget
    complete = (not api.halted.is_set() and not api.failed and not robot.failed
                and not budget.pending and bool(robot.observed)
                and len(api.ledger) == budget.calls > 0
                and all("charge_nusd" in r or r.get("billing") in ("unknown", "unsent") for r in api.ledger))
    budget.record("complete" if complete else "halt", requests=budget.calls, spent_nusd=budget.spent,
                  total_nusd=budget.total, pending_nusd=budget.pending, held_nusd=budget.held)


def execute(args, worker, scratch):
    agent, out = args.agent, args.out
    key = "ANTHROPIC_API_KEY" if agent in NATIVE else "CODEX_API_KEY" if agent == "codex" else ""
    model = HAIKU if key else ""
    token = "sk-" + secrets.token_hex(32)
    name = "eow-" + secrets.token_hex(12)
    image = pinned(agent)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected immutable image ID")
    authenticated = args.live or args.check_model
    probes = decoys(scratch) if agent == "script" else {}
    cmd = container(name, scratch, [key] if key else
                    ["PROBE_PATHS=" + json.dumps(probes, default=str)] if probes else [])
    cmd += ["-i"] if authenticated else []
    cmd += [image, model, worker.prompt]
    cmd += ["--live" if args.live else "--check-model"] if authenticated else []

    def redact(text):
        text = text.replace(token, "[redacted]")
        return re.sub(r"sk-ant-[\w-]+", "[redacted]", text)

    def save(file, obj):
        (out / file).write_text(redact(json.dumps(obj, indent=2, allow_nan=False))+"\n")

    def digest(file):
        return hashlib.sha256((out/file).read_bytes()).hexdigest()

    with ExitStack() as stack:
        robot = stack.enter_context(Local(str(scratch/"robot"), Robot))
        api = stack.enter_context(Local(str(scratch/"model"), Model))
        api.episode = worker
        if args.check_model:
            check = stack.enter_context(Local(str(scratch/"check"), Check))
            check.proxy = args.tunnel/"exit"
            check.result = {"available": False}
            check.timeout = 45
            threading.Thread(target=check.handle_request, daemon=True).start()
        for path in scratch.iterdir():
            path.chmod(0o666)
        scratch.chmod(0o711)
        robot.worker, robot.timeout = worker, .1
        robot.inspect_name, robot.observed = (None if authenticated else name), None
        api.agent, api.live, api.token, api.proxy = agent, args.live, token, args.tunnel/"exit"
        api.fixture_question, api.prompt = args.fixture_question, worker.prompt
        api.fixture_budget, api.refusal = args.fixture_budget, None
        api.ledger, api.step, api.halted = [], 0, threading.Event()
        if args.live:
            journal = stack.enter_context((out.parent/"ledger.jsonl").open("a+"))
            api.budget = Budget(journal, agent, run=out.name if args.episode else None, total=round(args.total_usd*1e9))
            # Crossing twice the estimated cost only warns. Budget enforces the spending limits.
            api.alert_nusd = 2 * (15 if agent == "opencode" else 14) * 2_256_000

            def inspect():
                robot.observed = inspect_isolation(name)
                if robot.failed or api.failed:
                    raise RuntimeError("Worker failure")
            api.inspect = inspect
        threading.Thread(target=api.serve_forever, daemon=True).start()
        start = time.monotonic()
        env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
        if key:
            env[key] = token
        with socket.socket(socket.AF_UNIX) as source:
            if authenticated:
                source.connect(str(args.tunnel/"key"))
            proc = subprocess.Popen(cmd, env=env, stdin=source if authenticated else subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        wall_timeout, overflow, texts = supervise(proc, name, robot, api, start + args.seconds)
        wall = time.monotonic() - start
        sim_timeout = worker.tick >= worker.end
        timed_out = wall_timeout or sim_timeout
        stdout, stderr = map(redact, texts)
        (out/"stdout.jsonl").write_text(stdout)
        (out/"stderr.txt").write_text(stderr)
        if args.check_model:
            save("model-check.json", check.result)
        save("requests.json", api.ledger)
        save("isolation.json", {"observed": robot.observed, "options": cmd[2:cmd.index("--mount")],
                                "mount": "/bridge (read-only trial sockets)", "api_key_env": key or None,
                                "host_probe_files_verified": list(probes)})
        save("tools.json", worker.log)
        save("catalog.json", worker.tools)
        save("inputs.json", worker.texts)
        save("prompt.json", worker.prompt)
        active_ticks = worker.tick
        verdict = worker.finish()
        save("verdict.json", verdict)
        if args.episode:
            np.savez_compressed(out/"trace.npz", qpos=np.array(worker.trace, "f4"))
        save("frozen.json", {"name": args.episode.stem if args.episode else "cups",
                             "clock": args.clock if args.episode else "lockstep", "episode": worker.config, "physics_hz": 1000, "decision_ticks": 100,
                             "renderer": os.environ.get("EOW_RENDERER", "auto"), "sha256": versions()})
        reports, signal = transcript(agent, stdout)
        valid = not (robot.failed or api.failed or api.halted.is_set() or wall_timeout
                     or (proc.returncode and not sim_timeout) or overflow)
        if args.check_model:
            valid &= check.result["available"]
        else:
            valid &= bool(robot.observed)
        if args.live:
            valid &= not api.budget.pending
        if agent != "script":
            valid &= metered(api.ledger, args.live)
        stop = api.refusal or ("simulation_time" if sim_timeout else "wall_watchdog" if wall_timeout else None)
        outcome = ("budget_error" if api.refusal else "timeout" if timed_out else "invalid" if not valid
                   else "unanswered_question" if signal else "finished")
        accounts = reconcile(agent, api.ledger, reports)
        summary = dict(agent=agent, robot=args.robot, image=image, live=args.live, model=model,
                       endpoint=ENDPOINT if args.live else None, seconds_limit=args.seconds,
                       wall_s=wall, active_sim_s=active_ticks/1000, final_sim_s=worker.tick/1000,
                       exit=proc.returncode, interrupted=timed_out, overflow=overflow,
                       accounting=accounts, isolated=True, valid=valid,
                       spent=dict(requests=len(api.ledger), tokens=accounts["meter"]["tokens"] and accounts["meter"]["tokens"]["total"],
                                  cost_usd=accounts["meter"]["cost_usd"]),
                       success=valid and not timed_out and verdict["success"], calls=len(worker.log),
                       stop_reason=stop, outcome=outcome, clarification_signal=signal,
                       prompt_sha256=digest("prompt.json"), input_sha256=digest("inputs.json"),
                       catalog_sha256=digest("catalog.json"))
        save("run.json", summary)
        if args.live:
            settle(api, robot)
        print(redact(json.dumps(summary)))
        if args.fixture_budget:
            valid = (api.refusal == "trial cap" and "Trial budget error" in stdout + stderr
                     and not api.failed and not robot.failed and not timed_out)
        elif args.fixture_question:
            valid &= bool(signal and not verdict["success"])
        elif not args.live:
            valid &= summary["success"]
        if not valid:
            raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=SUBJECTS)
    parser.add_argument("robot", choices=("panda", "tiago"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seconds", type=int, default=3600)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fixture-budget", action="store_true", help="mock a local budget refusal")
    mode.add_argument("--fixture-question", action="store_true")
    mode.add_argument("--check-model", action="store_true")
    mode.add_argument("--live", action="store_true", help="enable paid API relay (default: local fixtures)")
    parser.add_argument("--tunnel", type=Path, required=True)
    parser.add_argument("--episode", type=Path, help="run this episode file instead of the trial with the cups")
    parser.add_argument("--clock", choices=("waits", "runs"), default="waits", help="what the world does while the model thinks")
    parser.add_argument("--total-usd", type=float, default=1, help="spending limit of all trials in the output folder")
    args = parser.parse_args()
    if args.check_model and args.agent != "script":
        parser.error("Check requires stand-in")
    if args.live and (args.agent not in LIVE or not (args.episode or args.robot == "panda")):
        parser.error("Unsupported live wire protocol")
    if not 1 <= args.seconds <= 3600:
        parser.error("Invalid duration")
    args.out.mkdir(parents=True, exist_ok=False, mode=0o700)
    os.umask(0o077)
    try:
        result = preflight(args.tunnel/"exit")
    except Exception:
        (args.out/"exit.json").write_text('{"verified":false}\n')
        raise SystemExit("No verified Singapore exit. Trial refused.") from None
    (args.out/"exit.json").write_text(json.dumps(result)+"\n")
    episode = load_episode(args.episode) if args.episode else None
    options = scene_options(episode) if episode else dict(kitchen="real")
    with tempfile.TemporaryDirectory() as tmp, Simulation(args.robot, **options) as sim:
        bridge = Path(tmp) / "bridge"
        bridge.mkdir()
        execute(args, EpisodeWorker(sim, episode, args.episode.parent, args.clock) if episode
                else Worker(sim, args.robot), bridge)


if __name__ == "__main__":
    main()
