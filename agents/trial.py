"""Controller. Forward the storage proxy into a private directory on the worker."""
import argparse
import os
from pathlib import Path
import secrets
import shlex
import socket
import subprocess
import tempfile
import threading

from relay import LIVE, SUBJECTS


def sshb(host, script, *opts, **kwargs):
    env = dict(os.environ, SSH_SAFE_OPTS=" ".join(
        ["-o", "ExitOnForwardFailure=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", f"UserKnownHostsFile={Path.home()}/.ssh/known_hosts", *opts]))
    command = ["sshb", host]
    if script is not None:
        command.append(script)
    return subprocess.Popen(command, env=env, **kwargs)


def deliver(listener, storage):
    # ssh stdout goes straight to the connected stream. Never capture or log it.
    with listener.accept()[0] as channel:
        with sshb(storage, """
set +x
f=$HOME/.config/eow-agents/anthropic.key
test -f "$f" && test ! -L "$f" && test -O "$f" && test "$(stat -c %a "$f")" = 600 || exit 1
exec cat "$f"
""", stdout=channel) as source:
            source.wait(timeout=30)


def run(args, root):
    exit_socket = root / "exit"
    key_socket = root / "key"
    # Stream-local forwards, no TCP listener on the controller or worker.
    trial = secrets.token_hex(10)
    remote = f"/tmp/eow-{trial}"
    with sshb(args.worker, f"mkdir -m 700 {remote}") as mkdir:
        if mkdir.wait():
            raise SystemExit("Cannot reserve trial directory")
    tunnel = sshb(args.storage, None, "-L", f"{exit_socket}:127.0.0.1:{args.proxy_port}",
                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        # Remote bash exits on EOF, including if the controller disappears.
        tunnel.stdin.write(b"echo ready\n")
        tunnel.stdin.flush()
        if tunnel.stdout.readline().strip() != b"ready" or not exit_socket.is_socket():
            raise SystemExit("Storage tunnel unavailable")
        opts = ["-R", f"{remote}/exit:{exit_socket}"]
        command = ["env", "PYTHONPATH=src", "EOW_RENDERER=classic", "MUJOCO_GL=egl",
                   "__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json", "LIBGL_ALWAYS_SOFTWARE=1",
                   "GALLIUM_DRIVER=llvmpipe", "LP_NUM_THREADS=2", args.python, "agents/run.py",
                   args.agent, args.robot, args.out, "--tunnel", remote, "--seconds", str(args.seconds),
                   *(["--episode", args.episode, "--clock", args.clock, "--total-usd", str(args.total_usd)]
                     if args.episode else [])]
        with socket.socket(socket.AF_UNIX) as listener:
            if args.fixture_budget:
                command.append("--fixture-budget")
            if args.fixture_question:
                command.append("--fixture-question")
            if args.live or args.check_model:
                listener.bind(str(key_socket))
                listener.listen(1)
                threading.Thread(target=deliver, args=(listener, args.storage), daemon=True).start()
                opts += ["-R", f"{remote}/key:{key_socket}"]
                command.append("--live" if args.live else "--check-model")
            script = f"cd {shlex.quote(args.workdir)}\nexec {shlex.join(command)}"
            with sshb(args.worker, script, *opts) as worker:
                return worker.wait()
    finally:
        tunnel.stdin.close()
        tunnel.wait(timeout=30)
        with sshb(args.worker, f"rm -f {remote}/exit {remote}/key; rmdir {remote}") as cleanup:
            cleanup.wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("agent", choices=SUBJECTS)
    p.add_argument("robot", choices=("panda", "tiago"))
    p.add_argument("out", help="new directory on the worker")
    p.add_argument("--worker", required=True)
    p.add_argument("--storage", required=True)
    p.add_argument("--proxy-port", type=int, required=True, metavar="PORT",
                   help="HTTP CONNECT port on storage loopback")
    p.add_argument("--workdir", required=True, help="worker checkout relative to home or absolute")
    p.add_argument("--python", default="python3")
    p.add_argument("--seconds", type=int, default=3600, choices=range(1, 3601), metavar="1..3600")
    p.add_argument("--episode", help="episode file in the worker's checkout, instead of the trial with the cups")
    p.add_argument("--clock", choices=("waits", "runs"), default="waits", help="what the world does while the model thinks")
    p.add_argument("--total-usd", type=float, default=1, help="spending limit of all trials in the output folder")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--fixture-budget", action="store_true", help="mock a local budget refusal")
    mode.add_argument("--fixture-question", action="store_true", help="mock a final unanswered question")
    mode.add_argument("--check-model", action="store_true", help="script only, free GET /v1/models")
    mode.add_argument("--live", action="store_true", help="authorize paid Anthropic requests")
    args = p.parse_args()
    if not 1 <= args.proxy_port <= 65535:
        p.error("Invalid proxy port")
    if args.check_model and args.agent != "script":
        p.error("Model availability check requires script")
    if args.live and (args.agent not in LIVE or not (args.episode or args.robot == "panda")):
        p.error("Live mode requires a supported CLI, and Panda for the cups")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        raise SystemExit(run(args, Path(tmp)))
