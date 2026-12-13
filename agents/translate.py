"""Stateless local Responses → Messages → Responses adapter, one process per POST."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import subprocess
import threading

VERSION = "v8.1.23"
BINARY = Path(__file__).resolve().parents[1] / "out/agents/bridge"


@contextmanager
def translator(entry):
    with BINARY.open("rb") as binary:
        digest = hashlib.file_digest(binary, "sha256").hexdigest()
    with subprocess.Popen([BINARY], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={"GOMAXPROCS": "2"}) as proc:
        timer = threading.Timer(300, proc.kill)
        timer.start()
        try:
            def send(value):
                proc.stdin.write(json.dumps(value, allow_nan=False).encode() + b"\n")
                proc.stdin.flush()

            def receive():
                line = proc.stdout.readline(32 << 20)
                if not line.endswith(b"\n"):
                    raise ValueError("Incomplete translation")
                return json.loads(line)

            def request(value):
                send(value)
                result = receive()
                if result["version"] != VERSION:
                    raise ValueError("Unpinned translator")
                entry.update(translator="CLIProxyAPI " + VERSION, translator_sha256=digest)
                return result["body"]

            def events(event):
                send(event)
                for frame in receive():
                    if frame:
                        yield frame.rstrip("\r\n").encode() + b"\n\n"

            yield request, send, events
        finally:
            timer.cancel()
            proc.kill()
