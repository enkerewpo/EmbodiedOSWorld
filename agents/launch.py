"""Unprivileged container entry point. All remote transport goes through trial sockets."""
import ctypes
import json
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import threading

MCP = ["/usr/local/bin/eosworld", "mcp"]
API = "http://127.0.0.1:8172"


class Forward(socketserver.StreamRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as upstream:
            upstream.connect("/bridge/model")
            if self.server.live:
                upstream.sendall(os.environ["TRIAL_CREDENTIAL"].encode() + b"\n")

            def copy(src, dest):
                try:
                    while data := src.recv(65536):
                        dest.sendall(data)
                    dest.shutdown(socket.SHUT_WR)
                except OSError:
                    pass

            threading.Thread(target=copy, args=(self.connection, upstream), daemon=True).start()
            copy(upstream, self.connection)


def command(agent, model, prompt):
    """Agents may write and run programs. The container around them has no network and nothing to steal."""
    if agent == "script":
        return ["script", prompt]
    if agent == "claude":
        os.environ.update(ANTHROPIC_BASE_URL=API, ANTHROPIC_DEFAULT_HAIKU_MODEL=model,
                          CLAUDE_CODE_MAX_OUTPUT_TOKENS="2048", MAX_THINKING_TOKENS="0",
                          CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        config = {"mcpServers": {"embodiedosworld": {"command": MCP[0], "args": MCP[1:]}}}
        return ["claude", "-p", "--verbose", "--output-format", "stream-json",
                "--model", model, "--strict-mcp-config", "--mcp-config", json.dumps(config),
                "--permission-mode", "dontAsk", "--allowedTools", "mcp__embodiedosworld,Bash,Read,Write,Edit",
                "--tools", "Bash,Read,Write,Edit", "--no-session-persistence", "--max-budget-usd", "1", "--", prompt]
    if agent == "opencode":
        config = {"enabled_providers": ["anthropic"], "autoupdate": False,
                  "provider": {"anthropic": {"options": {"baseURL": API + "/v1"}}},
                  "mcp": {"embodiedosworld": {"type": "local", "command": MCP}},
                  "permission": {"*": "deny", "embodiedosworld_*": "allow", "bash": "allow", "read": "allow", "edit": "allow"}}
        os.environ.update(OPENCODE_CONFIG_CONTENT=json.dumps(config),
                          OPENCODE_DISABLE_MODELS_FETCH="true", OPENCODE_DISABLE_AUTOUPDATE="true")
        return ["opencode", "run", "--format", "json",
                "--model", "anthropic/" + model, "--", prompt]
    os.environ["CODEX_HOME"] = "/trial"
    Path("config.toml").write_text(f"""
approval_policy = "never"
web_search = "disabled"
model_provider = "trial"
[model_providers.trial]
name = "Trial"
base_url = "{API}/v1"
env_key = "CODEX_API_KEY"
wire_api = "responses"
[mcp_servers.embodiedosworld]
default_tools_approval_mode = "approve"
command = "{MCP[0]}"
args = ["mcp"]
required = true
""")
    return ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--json",
            "--sandbox", "danger-full-access", "--model", model, "--", prompt]


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("127.0.0.1", 8172), Forward) as server:
        server.live = "--live" in sys.argv
        check = "--check-model" in sys.argv
        if server.live or check:
            if ctypes.CDLL(None).prctl(4, 0, 0, 0, 0) != 0:
                sys.exit("Cannot protect credential")
            secret = sys.stdin.buffer.read(512).strip()
            if not secret.startswith(b"sk-ant-"):
                sys.exit("Missing trial credential")
            os.environ["TRIAL_CREDENTIAL"] = secret.decode("ascii")
        if check:
            # The stand-in itself gets no key and no authenticated model route.
            with socket.socket(socket.AF_UNIX) as probe:
                probe.settimeout(50)
                probe.connect("/bridge/check")
                probe.sendall(os.environ.pop("TRIAL_CREDENTIAL").encode() + b"\n")
                del secret
                if probe.recv(1) != b"1":
                    sys.exit("Required model unavailable")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cmd = command(os.environ["AGENT"], *sys.argv[1:3])
        env = {k: v for k, v in os.environ.items() if k != "TRIAL_CREDENTIAL"}
        sys.exit(subprocess.call(cmd, env=env, stdin=subprocess.DEVNULL))
