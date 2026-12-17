"""The robot's tools over MCP, or one at a time in a shell. `eosworld mcp`, `eosworld tools` and `eosworld call` end up here.

In a trial the agent has this file and robot.py, not the simulator, so nothing else of the package is imported.
"""
import base64
import json
import os
from pathlib import Path
from queue import Empty, Queue
import sys
import tempfile
from threading import Thread

from ..robot import request, running

VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
USAGE = "eosworld mcp | eosworld tools | eosworld call TOOL ['{\"argument\": value}']"


def reply(message, ask):
    """The answer to one JSON-RPC message, or None. `ask` takes the MCP method and its parameters."""
    if "id" not in message:
        return None
    method, params = message["method"], message.get("params", {})
    answer = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        version = params.get("protocolVersion")
        answer["result"] = dict(protocolVersion=version if version in VERSIONS else VERSIONS[2],
                                capabilities={"tools": {}},
                                serverInfo={"name": "embodiedosworld", "version": "1.0.0"})
    elif method == "ping":
        answer["result"] = {}
    elif method in ("tools/list", "tools/call"):
        answer["result"] = ask(method, params)
    else:
        answer["error"] = {"code": -32601, "message": "Method not found"}
    return answer


def _waiting(lines, idle):
    arrived = Queue()

    def read():
        for line in lines:
            arrived.put(line)
        arrived.put(None)

    Thread(target=read, daemon=True).start()
    while True:
        try:
            line = arrived.get(timeout=.03)
        except Empty:
            idle()
            continue
        if line is None:
            return
        yield line


def serve(ask=request, output=sys.stdout, idle=None):
    """Answer an MCP client on standard input until it hangs up. `idle` runs again and again while nothing is asked."""
    lines = getattr(sys.stdin, "buffer", sys.stdin)  # bytes, because Windows would not read UTF-8
    for line in _waiting(lines, idle) if idle else lines:
        try:
            answer = reply(json.loads(line), ask)
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            answer = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        if answer:
            print(json.dumps(answer), file=output, flush=True)


def _shown(result):
    """What a tool returned, for a shell. Pictures become files, because nobody can read them as text."""
    text, *images = result["content"]
    value = json.loads(text["text"])
    if images:
        folder = Path(tempfile.gettempdir())/f"eow-pictures-{os.getuid() if hasattr(os, 'getuid') else 0}"
        folder.mkdir(exist_ok=True)
        value.pop("order")
        for kind, image in zip(("rgb", "depth_mm", "depth_preview"), images):
            path = folder/f"{value['frame_tick']:06d}-{kind}.png"
            path.write_bytes(base64.b64decode(image["data"]))
            value[f"{kind}_file"] = str(path)
    return value


def _problem(text, code=2):
    print(f"ERROR  {text}", file=sys.stderr)
    sys.exit(code)


def main(args=None):
    """The command for a robot that already runs. It is all there is inside a trial."""
    args = sys.argv[1:] if args is None else args
    if args not in (["mcp"], ["tools"]) and not (args[:1] == ["call"] and len(args) in (2, 3)):
        _problem(USAGE)
    if not running():
        _problem("No robot is running here. Start one with `eosworld robot panda` in another terminal")
    if args == ["mcp"]:
        return serve()
    try:
        arguments = json.loads(args[2]) if args[2:] else {}
    except ValueError:
        _problem(f"The arguments are not JSON: {args[2]}")
    try:
        if args == ["tools"]:
            return print(json.dumps(request("tools/list", {})))
        result = request("tools/call", dict(name=args[1], arguments=arguments))
    except OSError as error:
        _problem(f"The robot does not answer. {error}")
    value = _shown(result)
    if result.get("isError"):
        _problem(value, 1)
    print(json.dumps(value))
