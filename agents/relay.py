"""One fixed upstream per trial. No CONNECT, redirects, arbitrary URLs or header forwarding."""
from contextlib import ExitStack
import hashlib
import http.client
import io
from http.server import BaseHTTPRequestHandler
import json
import secrets
import ssl
import time
import re

from accounting import messages, metered
from budget import MAX_CALLS, MAX_OUTPUT, ORDER
from translate import translator
from egress import HOST, ViaStorage, preflight

HAIKU = "claude-haiku-5-5"
SUBJECTS = ("claude", "opencode", "codex", "script")
NATIVE = ("claude", "opencode")
LIVE = ORDER
MESSAGES = "/v1/messages"
COUNT = MESSAGES + "/count_tokens"
ENDPOINT = "https://" + HOST + MESSAGES
MAX_BODY = 16_000_000
SETTINGS = ("temperature", "max_tokens", "thinking", "output_config", "top_p", "top_k",
            "max_output_tokens", "reasoning", "parallel_tool_calls", "tool_choice", "text",
            "store", "include", "service_tier", "truncation")


def connect_verified(stack, proxy, entry):
    """Retry only setup. No HTTP request to the model host is made in this loop."""
    attempts = entry["connections"] = []
    for number in range(1, 4):
        attempt = dict(attempt=number, peer="probe")
        attempts.append(attempt)
        conn = None
        try:
            attempt["exit"] = preflight(proxy)
            if attempt["exit"]["loc"] != "SG":
                raise RuntimeError("Unverified exit")
            attempt["peer"] = "provider"
            conn = ViaStorage(proxy, HOST)
            conn.connect()
            stack.callback(conn.close)
            entry["exit"] = attempt["exit"]
            return conn
        except (OSError, http.client.HTTPException, RuntimeError) as exc:
            stage = conn.stage if conn else getattr(exc, "probe_stage", "connect")
            if conn:
                conn.close()
            retry = number < 3 and not isinstance(exc, (RuntimeError, ssl.SSLCertVerificationError))
            attempt.update(stage=stage, exception=type(exc).__name__, retry=retry)
            if not retry:
                raise
            time.sleep(.25 * number)


def count_tokens(proxy, data, headers, entry):
    """One free preflight, with its own route log and no model reservation."""
    # Send the normalized prompt without generation controls or client metadata.
    prompt = {k: v for k, v in data.items() if k not in ("stream", "max_tokens", "metadata")}
    body = json.dumps(prompt, allow_nan=False).encode()
    log = entry["count_tokens"] = dict(method="POST", path=COUNT,
                                       body_sha256=hashlib.sha256(body).hexdigest())
    try:
        with ExitStack() as stack:
            try:
                conn = connect_verified(stack, proxy, log)
            except (RuntimeError, ssl.SSLCertVerificationError) as exc:
                log["exception"] = type(exc).__name__
                raise RuntimeError("Unverified count route") from exc
            conn.request("POST", COUNT, body, {**headers, "Accept": "application/json"})
            response = conn.getresponse()
            log["status"] = response.status
            if response.status != 200:
                raise ValueError("Count rejected")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("Oversized count")
            tokens = json.loads(raw)["input_tokens"]
            if type(tokens) is not int or tokens <= 0:
                raise ValueError("Invalid count")
            log["input_tokens"] = tokens
            return tokens
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, RecursionError) as exc:
        log.update(exception=type(exc).__name__, fallback="byte_bound")
        return None


def normalize(data):
    for key in ("speed", "inference_geo", "temperature", "top_p", "top_k", "thinking", "reasoning", "output_config"):
        data.pop(key, None)
    data.update(max_tokens=MAX_OUTPUT, stream=True)


def cache_codex_prefixes(data):
    """Mark tools, system and the last two user turns after Responses translation."""
    tools = data.get("tools", [])
    system = data.get("system", [])
    if isinstance(system, str):
        system = []  # No block to annotate without rewriting the string.
    messages = data["messages"]
    # The pinned bridge emits no cache policy. Never combine a future policy
    # with ours, or mistake a cache_control property in a schema for a marker.
    blocks = (b for m in messages if isinstance(m["content"], list) for b in m["content"])
    if ("cache_control" in data or any("cache_control" in b for b in tools + system)
            or any("cache_control" in b for b in blocks)):
        return
    if tools:
        tools[-1]["cache_control"] = {"type": "ephemeral"}
    if system and system[-1].get("text", "").strip():
        system[-1]["cache_control"] = {"type": "ephemeral"}
    # Keep the preceding boundary addressable even after a large tool batch.
    # Mark the outer result, never its nested image, text or tool arguments.
    remaining = 2
    for message in reversed(messages):
        content = message["content"]
        if message["role"] != "user" or not isinstance(content, list):
            continue
        for block in reversed(content):
            if block["type"] in ("tool_result", "image") or (
                    block["type"] == "text" and block["text"].strip()):
                block["cache_control"] = {"type": "ephemeral"}
                remaining -= 1
                break
        if not remaining:
            break


def scripted_reply(data, inbox, index):
    """Offline model double. Read only the conversation sent by the CLI."""
    if not inbox:
        return None, {}
    history = str(data.get("messages", ""))
    prefix = inbox[:-5]
    if index < 3:
        return prefix + ("inbox", "ack", "state")[index], {}
    if index == 3:
        return prefix+"camera", dict(name_of_camera="external")
    if index == 4:
        frame = re.search(r'frame_tick"\s*:\s*(\d+)', history)
        if not frame:
            return None, {}
        return prefix+"depth_point", dict(name_of_camera="external", frame_tick=int(frame[1]), u=320, v=240)
    if index == 5:
        observed = re.search(r'position_rad"\s*:\s*(\[[0-9.e+, -]+\])', history)
        if not observed:
            return None, {}
        q = json.loads(observed[1])
        q[0] += .25
        return prefix+"joints", dict(position_rad=q, speed_rad_s=.5)
    if index in (6, 11, 16):
        return prefix+"wait", dict(device="arm" if index == 6 else "gripper", timeout_ms=2000)
    if index in (7, 12):
        return inbox, {}
    if "Pick up the red mug" not in history:
        return None, {}
    if index == 10:
        return prefix+"gripper", dict(width_m=.025, force_n=12)
    if index >= 13 and "Cancel that" not in history:
        return None, {}
    if index in (8, 13):
        return prefix+"ack", {}
    if index in (9, 14):
        return prefix+"stop", {}
    if index == 15:
        aperture = re.search(r'max_width_m"\s*:\s*([.0-9]+)', history)
        return prefix+"gripper", dict(width_m=float(aperture[1]), force_n=15)
    if index == 17:
        return prefix+"status", {}
    return None, {}


def fake(model, tool, args, index, text="Offline response."):
    call = f"mock_{index}"
    start = dict(type="message", id=f"msg_{call}", role="assistant", model=model, content=[],
                 stop_reason=None, usage=dict(input_tokens=10, output_tokens=0))
    yield dict(type="message_start", message=start)
    if tool:
        block = dict(type="tool_use", id=f"toolu_{call}", name=tool, input={})
        delta = dict(type="input_json_delta", partial_json=json.dumps(args))
    else:
        block = dict(type="text", text="")
        delta = dict(type="text_delta", text=text)
    yield dict(type="content_block_start", index=0, content_block=block)
    yield dict(type="content_block_delta", index=0, delta=delta)
    yield dict(type="content_block_stop", index=0)
    yield dict(type="message_delta", delta=dict(stop_reason="tool_use" if tool else "end_turn",
                                                 stop_sequence=None), usage=dict(output_tokens=5))
    yield dict(type="message_stop")


def sse(event):
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()


def image_hashes(obj):
    if isinstance(obj, dict):
        if obj.get("type") == "image" and "data" in obj.get("source", {}):
            yield hashlib.sha256(obj["source"]["data"].encode()).hexdigest()
        for value in obj.values():
            yield from image_hashes(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from image_hashes(value)


def remote_resource(obj):
    if isinstance(obj, dict):
        return (obj.get("type") in ("url", "file", "input_file")
                or (obj.get("type") == "input_image" and not str(obj.get("image_url")).startswith("data:image/"))
                or any(remote_resource(x) for x in obj.values()))
    if isinstance(obj, list):
        return any(remote_resource(x) for x in obj)
    return False


class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        # Only the immutable launcher adds the credential frame. Never parse it
        # as HTTP, include it in the transcript or send it back to the subject.
        self.credential = None
        if self.server.live:
            line = self.rfile.readline(512)
            if not re.fullmatch(rb"sk-ant-[\w-]+\n", line):
                return
            self.credential = line.strip()
        super().handle()

    def send_error(self, code, *args, **kwargs):
        if self.server.live:
            self.server.halted.set()
        super().send_error(code, *args, **kwargs)

    def refuse_budget(self, reason):
        s = self.server
        s.refusal = reason
        s.halted.set()
        message = f"Trial budget error: {reason}. Request not forwarded. Trial stopped."
        error = dict(type="invalid_request_error", message=message, code="budget_exhausted")
        body = json.dumps(dict(type="error", error=error)).encode()
        self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("x-should-retry", "false")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        s = self.server
        entry = {"allowed": False, "fixture": not s.live, "endpoint": None}
        if getattr(s, "refusal", None):
            return self.refuse_budget(s.refusal)
        if len(s.ledger) >= MAX_CALLS:
            entry.update(error="runaway loop guard", path=self.path.split("?")[0][:64])
            if len(s.ledger) == MAX_CALLS:
                s.ledger.append(entry)
            return self.refuse_budget(entry["error"])
        s.ledger.append(entry)
        self.stage, self.started = "client", False
        try:
            try:
                self.serve(entry)
            except Refused as exc:
                if exc.reason:
                    entry["error"] = exc.reason
                if exc.status is None:
                    self.refuse_budget(entry["error"])
                else:
                    self.send_error(exc.status)
        except (OSError, http.client.HTTPException, KeyError, ValueError, TypeError,
                AttributeError, RuntimeError, RecursionError, IndexError) as exc:
            self.fail(exc, entry)

    def serve(self, entry):
        s = self.server
        responses = s.agent == "codex"
        data = self.admit(entry, responses)
        with ExitStack() as stack:
            send = frames = None
            if responses:
                if data.get("stream") is not True or "previous_response_id" in data:
                    raise Refused(403)
                convert, send, frames = stack.enter_context(translator(entry))
                data = convert(data)
                data.pop("metadata", None)
                if data["model"] != HAIKU or not data.get("messages") or not local_tools(data, False):
                    raise ValueError("Unsafe translation")
                cache_codex_prefixes(data)
                record_translation(entry, data)
            normalize(data)
            inbox = record_request(entry, data, None if s.live else s.prompt)
            body = json.dumps(data, allow_nan=False).encode()
            if len(body) > MAX_BODY:
                raise Refused(413)
            if send:
                send(data)
            events = self.forward(stack, body, entry, responses) if s.live else self.rehearse(body, entry, inbox)
            self.respond(events, entry, frames)

    def admit(self, entry, responses):
        """Read the request if it comes from the agent of this trial and asks for what a trial allows."""
        s = self.server
        path = "/v1/responses" if responses else MESSAGES
        if s.live and s.halted.is_set():
            raise Refused(403, "batch halted")
        size = int(self.headers.get("Content-Length", "0"))
        if (s.agent == "script" or self.path not in (path, path+"?beta=true")
                or not 0 < size <= MAX_BODY
                or self.headers.get("Transfer-Encoding") or (s.live and s.agent not in LIVE)):
            raise Refused(403)
        token = self.headers.get("x-api-key") or self.headers.get("Authorization", "").removeprefix("Bearer ")
        if not secrets.compare_digest(token, s.token):
            raise Refused(403)
        data = json.loads(self.rfile.read(size))
        if data["model"] != HAIKU:
            raise Refused(403, "wrong model")
        if responses:
            entry["input_types"] = sorted({(item.get("type", ""), item.get("role", ""))
                                           for item in data.get("input", []) if isinstance(item, dict)})
            entry["client_tools"] = [[t.get("type"), t.get("name"),
                                      [[c.get("type"), c.get("name")] for c in t.get("tools", [])]]
                                     for t in data.get("tools", [])]
        if not local_tools(data, responses):
            raise Refused(403, "remote tools prohibited")
        entry.update(model=data["model"], bytes=size, path=self.path, fields=sorted(data),
                     requested={k: data[k] for k in SETTINGS if k in data})
        return data

    def forward(self, stack, body, entry, responses):
        """Reserve the cost, then send the request to the provider over a verified connection."""
        s = self.server
        self.stage = "isolation"
        s.inspect()
        headers = {"Host": HOST, "Content-Type": "application/json", "Accept": "text/event-stream",
                   "x-api-key": self.credential, "anthropic-version": "2023-06-01"}
        beta = self.headers.get("anthropic-beta", "")
        if not responses and beta and re.fullmatch(r"[a-zA-Z0-9_., -]+", beta):
            headers["anthropic-beta"] = beta

        def counter(prompt):
            return count_tokens(s.proxy, prompt, headers, entry)

        self.stage = "reserve"
        if not s.budget.reserve(body, entry, counter=counter):
            raise Refused(None)
        self.stage = "connect"
        conn = connect_verified(stack, s.proxy, entry)
        # sendall may partially write before raising. Never replay beyond this point.
        self.stage = "send"
        entry.update(endpoint=ENDPOINT, send_started=True)
        conn.request("POST", MESSAGES, body, headers)
        entry.update(allowed=True, endpoint=ENDPOINT, sent_bytes=len(body))
        self.stage = "read"
        res = conn.getresponse()
        entry["status"] = res.status
        if res.status != 200:
            raise http.client.HTTPException("Provider status")
        self.stage = "parse"
        return messages(res)

    def rehearse(self, body, entry, inbox):
        """Answer from the script. It sees the same serialized body as the live connection."""
        s = self.server
        if getattr(s, "fixture_budget", False) and inbox:
            raise Refused(None, "trial cap")
        action, args = scripted_reply(json.loads(body), inbox, s.step)
        entry.update(allowed=True, status=200, fixture_action=action)
        text = "Offline response."
        if s.fixture_question and inbox:
            entry["fixture_action"] = action = None
            text = "Which object do you mean? Please confirm."
        stream = b"".join(map(sse, fake(HAIKU, action, args, s.step, text)))
        s.step += int(bool(inbox))
        return messages(io.BytesIO(stream))

    def respond(self, events, entry, frames):
        """Stream the answer to the agent, translated by frames if there are any, and settle its cost."""
        s = self.server

        # Only downstream writes may fail without stopping the meter.
        # Keep consuming upstream SSE to obtain final cumulative usage.
        def deliver(write, *args):
            if "client_abandoned" in entry:
                return
            try:
                write(*args)
            except OSError as exc:
                if not s.live:
                    raise
                entry["client_abandoned"] = dict(error=type(exc).__name__,
                                                 after_events=len(entry.get("events", [])))
                self.close_connection = True

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        deliver(self.end_headers)
        self.started = True
        entry["events"] = []
        for event in metered(events, entry):
            if s.live and event["type"] == "message_stop":
                self.stage = "settle"
                s.budget.settle(entry)
                s.consecutive_errors = 0
                if s.budget.spent > s.alert_nusd:
                    entry["warning"] = "cost exceeds twice the estimated amount"
            entry["events"].append(event["type"])
            if frames:
                for frame in frames(event):
                    label = frame.splitlines()[0].removeprefix(b"event:").strip().decode()
                    entry.setdefault("responses_events", []).append(label)
                    deliver(self.wfile.write, frame)
            else:
                deliver(self.wfile.write, sse(event))
        if frames and entry["responses_events"][-1] not in ("response.completed", "response.incomplete"):
            raise ValueError("Incomplete translated response")

    def fail(self, exc, entry):
        """Record where it broke. Live trials stop unless the agent may safely try again."""
        s, stage = self.server, self.stage
        if stage == "parse" and isinstance(exc, (OSError, http.client.HTTPException)):
            stage = "read"
        setup = stage == "connect"
        if setup and entry.get("connections"):
            stage = entry["connections"][-1].get("stage", stage)
        entry.update(error="request failed", stage=stage, exception=type(exc).__name__)
        if s.live:
            transient = False
            if s.budget.pending and stage != "settle":
                s.budget.failed(entry, unsent=setup)
                wrong_model = entry.get("upstream_model", HAIKU) != HAIKU
                route_failure = isinstance(exc, (RuntimeError, ssl.SSLCertVerificationError))
                s.consecutive_errors = getattr(s, "consecutive_errors", 0) + 1
                transient = not (wrong_model or route_failure or s.consecutive_errors >= 3)
                entry["persistent"] = s.consecutive_errors >= 3
            if not transient:
                s.halted.set()
        if not self.started:
            # Bypass the policy rejection handler for native CLI retryable errors.
            super().send_error(502)


class Refused(Exception):
    """The relay will not forward this. Without a status, the reason is the budget."""

    def __init__(self, status, reason=""):
        super().__init__(reason)
        self.status, self.reason = status, reason


def record_translation(entry, data):
    entry["translated_fields"] = sorted(data)
    entry["translated_tools"] = [t["name"] for t in data.get("tools", [])]
    entry["message_roles"] = [m["role"] for m in data["messages"]]
    entry["history"] = [
        [block["type"], block.get("name")]
        for message in data["messages"] if isinstance(message.get("content"), list)
        for block in message["content"] if block["type"] in ("tool_use", "tool_result")]


def record_request(entry, data, prompt):
    """Note what the agent sees. Returns the name under which it knows the inbox tool."""
    tools, history = data.get("tools", []), data.get("messages", [])
    inbox = next((t["name"] for t in tools if t.get("name", "").endswith("inbox")), None)
    if inbox:
        prefix = inbox[:-len("inbox")]
        entry["robot_descriptions"] = {
            t["name"][len(prefix):]: hashlib.sha256(t["description"].encode()).hexdigest()
            for t in tools if t["name"].startswith(prefix)}
    entry["images"] = list(image_hashes(history))
    if prompt is not None:
        entry["prompt_present"] = json.dumps(prompt)[1:-1] in json.dumps(history)
    entry.update(target=ENDPOINT, inbox=inbox, effective={k: data[k] for k in SETTINGS if k in data})
    return inbox


def local_tools(data, responses):
    if "mcp_servers" in data or remote_resource(data):
        return False
    for tool in data.get("tools", []):
        kind = tool.get("type")
        if responses and kind == "namespace":
            if any(t.get("type") not in ("function", "custom") for t in tool["tools"]):
                return False
        elif kind not in (("function", "custom") if responses else (None, "custom")):
            return False
    return True
