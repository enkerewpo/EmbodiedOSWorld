#!/usr/bin/env python3
"""robot list | robot NAME '[JSON object]' | robot mcp (stdio)."""
import json
import socket
import sys


def request(method, params):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(60)
        conn.connect("/bridge/robot")
        conn.sendall(json.dumps([method, params]).encode() + b"\n")
        return json.loads(conn.makefile("rb").readline())


def rpc(message):
    method = message["method"]
    if "id" not in message:
        return
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    params = message.get("params", {})
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            version = "2025-06-18"
        reply["result"] = dict(protocolVersion=version, capabilities={"tools": {}},
                               serverInfo={"name": "robot", "version": "1.0.0"})
    elif method == "ping":
        reply["result"] = {}
    elif method in ("tools/list", "tools/call"):
        reply["result"] = request(method, params)
    else:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    return reply


if __name__ == "__main__":
    if sys.argv[1:] == ["mcp"]:
        for line in sys.stdin:
            try:
                result = rpc(json.loads(line))
            except (ValueError, KeyError, TypeError, AttributeError, OSError):
                result = {"jsonrpc": "2.0", "id": None,
                          "error": {"code": -32600, "message": "Invalid request"}}
            if result:
                print(json.dumps(result), flush=True)
    elif sys.argv[1:] == ["list"]:
        print(json.dumps(request("tools/list", {})))
    elif len(sys.argv) in (2, 3):
        result = request("tools/call", {"name": sys.argv[1],
                         "arguments": json.loads(sys.argv[2]) if len(sys.argv) == 3 else {}})
        print(json.dumps(result))
        sys.exit(int(result.get("isError", False)))
    else:
        sys.exit(__doc__)
