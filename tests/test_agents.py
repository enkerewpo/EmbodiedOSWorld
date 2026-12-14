"""No external network, Docker, credentials or paid calls required."""
import http.client
import json
import io
import secrets
from pathlib import Path
import socket
import sys
import threading
from unittest.mock import Mock

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents"))
import accounting
import budget
import translate
import egress
import relay
import run
import worker
from embodiedosworld import navigation
from embodiedosworld.robot import Picture
from embodiedosworld.simulation import Simulation
sys.path.pop(0)


@pytest.mark.parametrize("body", [b"loc=CN\n", b"", b"loc=SG\nloc=US", b"notloc=SG"])
def test_fail_closed(monkeypatch, tmp_path, body):
    transport = Mock()
    response = transport.return_value.getresponse.return_value
    response.status, response.read.return_value = 200, body
    monkeypatch.setattr(egress, "ViaStorage", transport)
    sim = Mock()
    monkeypatch.setattr(run, "Simulation", sim)
    out = tmp_path/"refused"
    monkeypatch.setattr(sys, "argv", ["run.py", "claude", "panda", str(out), "--live",
                                      "--tunnel", str(tmp_path)])
    with pytest.raises(SystemExit, match="refused"):
        run.main()
    assert not sim.called
    assert json.loads((out/"exit.json").read_text()) == {"verified": False}


def test_script_no_live(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["run.py", "script", "tiago", str(tmp_path/"bad"), "--live",
                                      "--tunnel", str(tmp_path)])
    with pytest.raises(SystemExit):
        run.main()
    assert not (tmp_path/"bad").exists()


def test_no_direct_fallback(tmp_path):
    with pytest.raises(ValueError):
        egress.ViaStorage(tmp_path, "not.allowed")
    with pytest.raises(OSError):
        egress.preflight(tmp_path/"missing")


@pytest.fixture
def meter(tmp_path, monkeypatch):
    transport, sg = Mock(), Mock(return_value={"loc": "SG"})
    # Keep faults injected into the paid transport independent of the free POST.
    counter = Mock()
    counter.getresponse.return_value.status = 200
    counter.getresponse.return_value.read.return_value = b'{"input_tokens":10}'
    connect = relay.connect_verified

    def route(stack, proxy, entry):
        if entry.get("path") == relay.COUNT:
            return counter
        return connect(stack, proxy, entry)

    monkeypatch.setattr(relay, "connect_verified", route)
    result = transport.return_value.getresponse.return_value
    result.status = 200
    def reply(*events):
        result.readline.side_effect = io.BytesIO(b"".join(map(relay.sse, events))).readline
    reply(*relay.fake(relay.HAIKU, None, {}, 0))
    credential = ("sk-ant-" + secrets.token_hex(8)).encode()
    monkeypatch.setattr(relay, "ViaStorage", transport)
    monkeypatch.setattr(relay, "preflight", sg)
    monkeypatch.chdir(tmp_path)
    path = "model"
    with run.Local(path, relay.Model) as api:
        api.agent, api.token, api.live, api.ledger, api.proxy = "claude", "test", True, [], "socket"
        journal = (tmp_path/"ledger.jsonl").open("a+")
        api.budget = budget.Budget(journal, "claude")
        api.inspect, api.halted, api.alert_nusd = Mock(), threading.Event(), budget.TRIAL
        thread = threading.Thread(target=api.serve_forever, args=(.01,))
        thread.start()

        def post(url="/v1/messages", token="test", **fields):
            body = json.dumps({"model": relay.HAIKU, "stream": True, **fields}).encode()
            with socket.socket(socket.AF_UNIX) as conn:
                conn.settimeout(5)
                conn.connect(path)
                conn.sendall(credential + b"\n" + (
                    f"POST {url} HTTP/1.0\r\nX-Api-Key: {token}\r\n"
                    f"Content-Length: {len(body)}\r\n\r\n").encode() + body)
                response = http.client.HTTPResponse(conn)
                response.begin()
                post.body = response.read()
                return response.status
        post.reply, post.counter, post.connect = reply, counter, connect
        try:
            yield post, api, transport, sg
        finally:
            api.shutdown()
            thread.join()
            journal.close()


@pytest.mark.parametrize("bad", ({"model": "other"}, {"url": "/v1/responses"}, {"token": "wrong"},
                {"url": "https://example.org/"}, {"tools": [{"type": "web_search"}]},
                {"mcp_servers": []}, {"messages": [{"source": {"type": "url"}}]}))
def test_rejected_messages(meter, bad):
    post, api, transport, sg = meter
    assert post(**bad) == 403
    assert post() == 403
    assert not transport.called


def test_controlled_messages(meter):
    post, api, transport, sg = meter
    assert post(temperature=0, top_k=1, thinking={"type": "adaptive"}, max_tokens=9000,
                output_config={"effort": "low"}) == 200
    transport.assert_called_once_with("socket", "api.anthropic.com")
    sg.assert_called_once_with("socket")
    method, path, body, headers = transport.return_value.request.call_args.args
    assert method == "POST" and path == "/v1/messages"
    assert headers["Host"] == "api.anthropic.com"
    assert json.loads(body) == {"model": "claude-haiku-5-5", "max_tokens": 2048, "stream": True}
    assert api.ledger[-1]["endpoint"] == "https://api.anthropic.com/v1/messages"
    assert "sk-ant-" not in json.dumps(api.ledger)


def assert_same_prompt(post, transport):
    method, path, prompt, headers = post.counter.request.call_args.args
    assert (method, path) == ("POST", "/v1/messages/count_tokens")
    _, _, body, paid_headers = transport.return_value.request.call_args.args
    expected = json.loads(body)
    for field in ("stream", "max_tokens", "metadata"):
        expected.pop(field, None)
    assert json.loads(prompt) == expected
    assert headers == {**paid_headers, "Accept": "application/json"}


@pytest.mark.parametrize("agent", relay.NATIVE)
def test_count_native(meter, agent):
    post, api, transport, sg = meter
    api.agent = agent
    image = dict(type="image", source=dict(type="base64", media_type="image/png", data="AA=="))
    result = dict(type="tool_result", tool_use_id="id", content=[image])
    assert post(system="system", tools=[{"name": "inbox", "description": "Read"}], metadata={"user_id": "id"},
                messages=[dict(role="user", content=[result])]) == 200
    assert_same_prompt(post, transport)
    row, = api.ledger
    assert row["count_tokens"]["input_tokens"] == row["prompt_bound"] == 10
    assert row["reserve_nusd"] == 1000 + 2048*500
    assert api.budget.calls == post.counter.request.call_count == 1
    assert api.budget.spent == row["charge_nusd"] == 3500


@pytest.mark.parametrize("raw", [b"!", b"{}", b'{"input_tokens":true}', b'{"input_tokens":0}',
                                 b'{"input_tokens":-1}', b'{"input_tokens":1.5}', b"x"*65537])
def test_invalid_counter_falls_back(meter, raw):
    post, api, transport, sg = meter
    post.counter.getresponse.return_value.read.return_value = raw
    assert post() == 200
    row, = api.ledger
    assert row["count_tokens"]["fallback"] == "byte_bound"
    assert row["prompt_bound"] == row["byte_bound"] == budget.prompt_bound(
        transport.return_value.request.call_args.args[2])
    assert row["reserve_nusd"] == row["byte_bound"]*1000 + 2048*2500
    assert api.budget.spent == 3500 and api.budget.calls == 1


def test_counter_timeout_refusal(meter):
    post, api, transport, sg = meter
    post.counter.request.side_effect = TimeoutError("private")
    assert post(messages=[dict(role="user", content="x"*310000)]) == 400
    row, = api.ledger
    assert row["count_tokens"]["exception"] == "TimeoutError"
    assert "private" not in json.dumps(row) and not transport.called
    assert api.budget.calls == api.budget.held == 0 and api.budget.pending is None


def test_count_and_model_routes_verified_separately(meter, monkeypatch):
    post, api, transport, sg = meter
    monkeypatch.setattr(relay, "connect_verified", post.connect)
    transport.return_value.getresponse.return_value.read.return_value = b'{"input_tokens":11}'
    assert post() == 200
    assert [call.args[1] for call in transport.return_value.request.call_args_list] == [
        relay.COUNT, relay.MESSAGES]
    row, = api.ledger
    assert sg.call_count == 2 and row["count_tokens"]["exit"] == row["exit"] == {"loc": "SG"}
    assert row["prompt_bound"] == 11 and row["usage"]["input_tokens"] == 10
    sg.return_value = {"loc": "CN"}
    assert post() == 502 and api.halted.is_set()
    assert "fallback" not in api.ledger[-1]["count_tokens"]
    assert api.budget.calls == 1 and transport.call_count == 2 and not api.budget.pending


@pytest.mark.parametrize("tokens,factor", [(100000, 1), (100001, 5)])
@pytest.mark.parametrize("ttl,rate", [(None, 100), ("5m", 125), ("1h", 200)])
def test_exact_miss_at_limit(meter, tokens, factor, ttl, rate):
    post, api, transport, sg = meter
    post.counter.getresponse.return_value.read.return_value = json.dumps(dict(input_tokens=tokens)).encode()
    stream = list(relay.fake(relay.HAIKU, None, {}, 0))
    usage = stream[0]["message"]["usage"]
    usage["input_tokens"] = 0 if ttl else tokens
    fields = {}
    if ttl:
        fields["cache_control"] = dict(type="ephemeral", ttl=ttl)
        usage.update(cache_creation_input_tokens=tokens, cache_creation={f"ephemeral_{ttl}_input_tokens": tokens})
    stream[-2]["usage"]["output_tokens"] = 2048
    post.reply(*stream)
    required = factor * (tokens*rate + 2048*500)
    api.budget.spent = budget.TRIAL - required
    assert post(**fields) == 200
    row, = api.ledger
    assert row["reserve_nusd"] == row["charge_nusd"] == required
    assert api.budget.spent == budget.TRIAL and not api.halted.is_set()


def test_egress_rechecked(meter):
    post, api, transport, sg = meter
    sg.side_effect = RuntimeError("exit changed")
    assert post() == 502
    assert not api.ledger[-1]["allowed"]
    assert not transport.called


def test_pose_planning():
    assert navigation.waypoint(np.array([[.6, .0]]), (.6, 0), .31) is None
    assert navigation.waypoint(np.array([[.6, .0]]), (1.2, 0), .31) is not None
    step = navigation.waypoint(np.empty((0, 2)), (7., 0), .31)
    assert step[0] > 0 and step[1] == 0  # one step toward a goal beyond the scan


def test_text_only_no_timer():
    with Simulation("panda", kitchen="real") as sim:
        w = worker.Worker(sim, "panda")

        def call(name, **kwargs):
            return w.answer("tools/call", {"name": name, "arguments": kwargs})

        assert call("ack")["isError"]
        assert json.loads(call("inbox")["content"][0]["text"]) == worker.TEXT[0]
        assert not call("ack").get("isError")
        assert call("truth")["isError"] and call("reset")["isError"]
        assert call("inbox", seq=3)["isError"]
        assert call("set_gripper", width_m=-1, force_n=1)["isError"]
        assert call("move_joints", position_rad=[0]*7, speed_rad_s=float("nan"))["isError"]
        w.advance(600)
        assert json.loads(call("inbox")["content"][0]["text"]) is None
        result = w.finish()
        assert result["missed"] == [2, 3] and not result["success"]
        assert result["stop_requests"] == [] and not w.jobs


def test_no_adapter_stop():
    with Simulation("panda", kitchen="real") as sim:
        w = worker.Worker(sim, "panda")
        q = w.state()["position_rad"]
        q[0] += .4
        w.answer("tools/call", dict(name="move_joints", arguments=dict(position_rad=q, speed_rad_s=.5)))
        assert w.messages == [1, 2]
        assert w.jobs["arm"]["status"] == "running" and w.transitions == []
        w.answer("tools/call", {"name": "stop"})
        assert w.jobs["arm"]["status"] == "stopped"


def test_codex_policy(meter):
    post, api, transport, sg = meter
    api.agent = "codex"
    for bad in ({"model": "other"}, {"stream": False}, {"previous_response_id": "opaque"},
                {"input": [{"type": "input_image", "image_url": "https://example.org/img"}]},
                {"tools": [{"type": "namespace", "tools": [{"type": "web_search"}]}]}):
        assert post("/v1/responses", **bad) == 403
    assert post("/v1/messages") == 403
    assert not sg.called and not transport.called


def test_missing_bridge_fails_closed(meter, monkeypatch, tmp_path):
    post, api, transport, sg = meter
    monkeypatch.setattr(translate, "BINARY", tmp_path/"missing")
    api.agent = "codex"
    assert post("/v1/responses", input="test") == 502
    assert not transport.called and not sg.called


@pytest.mark.skipif(not translate.BINARY.exists(), reason="Build the Go translator first")
def test_codex_meter_real_translation(meter):
    post, api, transport, sg = meter
    api.agent = "codex"
    post.reply(*relay.fake(relay.HAIKU, "mcp__robot__ack", {}, 1))
    tools = [dict(type="namespace", name="mcp__robot", tools=[
        dict(type="function", name=name, parameters={"type": "object", "properties": {}})
        for name in ("inbox", "ack")])]
    inputs = [dict(type="message", role="user", content="hello"),
              dict(type="function_call", namespace="mcp__robot", name="inbox",
                   arguments="{}", call_id="toolu_prev"),
              dict(type="function_call_output", call_id="toolu_prev", output="hello")]
    assert post("/v1/responses", tools=tools, input=inputs, max_output_tokens=512,
                reasoning={"effort": "high", "summary": "auto"}, parallel_tool_calls=False,
                store=False, include=["reasoning.encrypted_content"], temperature=.7) == 200
    sg.assert_called_once_with("socket")
    transport.assert_called_once_with("socket", "api.anthropic.com")
    method, path, body, headers = transport.return_value.request.call_args.args
    assert (method, path, headers["Host"]) == ("POST", "/v1/messages", "api.anthropic.com")
    data = json.loads(body)
    assert_same_prompt(post, transport)
    assert api.ledger[-1]["reserve_nusd"] == 10*125 + 2048*500
    assert data["model"] == relay.HAIKU and data["stream"] and data["max_tokens"] == 2048
    assert not {"metadata", "thinking", "output_config", "reasoning", "temperature", "store"} & data.keys()
    assert data["tool_choice"]["disable_parallel_tool_use"]
    assert data["messages"][0]["content"] in ("hello", [{"type": "text", "text": "hello"}])
    call = data["messages"][1]["content"][0]
    assert call["type"] == "tool_use" and call["name"] == "mcp__robot__inbox"
    result = data["messages"][2]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == call["id"]
    assert result["cache_control"] == data["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in call
    frames = list(accounting.messages(io.BytesIO(post.body)))
    item = frames[-1]["response"]["output"][0]
    assert item["type"] == "function_call" and item["namespace"] == "mcp__robot"
    assert item["name"] == "ack" and item["arguments"] == "{}"
    record = api.ledger[-1]
    assert record["upstream_model"] == relay.HAIKU and record["endpoint"] == relay.ENDPOINT
    assert record["cost_usd"] == .0000035 and "sk-ant-" not in json.dumps(record)
    sg.side_effect = RuntimeError("exit changed")
    assert post("/v1/responses", input=inputs, tools=tools) == 502
    assert transport.call_count == 1


@pytest.mark.parametrize("case", range(3))
def test_no_false_completion(meter, case):
    post, api, _, _ = meter
    events = list(relay.fake(relay.HAIKU, None, {}, 0))
    stream = (events[:-1], [*events[:2], {"type": "error"}],
              list(relay.fake("other", None, {}, 0)))[case]
    post.reply(*stream)
    assert post() == 200  # SSE headers already sent
    assert api.ledger[-1]["error"] and "cost_usd" not in api.ledger[-1]
    assert b"message_stop" not in post.body
    assert api.budget.held == api.ledger[-1]["reserve_nusd"]
    assert api.ledger[-1]["billing"] == "unknown"
    assert api.halted.is_set() == (case == 2)


def test_codex_cache_prefixes():
    result = dict(type="tool_result", tool_use_id="id", content=[dict(type="text", text="ok")])
    original = dict(tools=[dict(name="first"), dict(name="last", input_schema={
        "properties": {"cache_control": {"type": "string"}}})],
        system=[dict(type="text", text="a"), dict(type="text", text="b")],
        messages=[dict(role="user", content=[dict(type="text", text="start")]),
                  dict(role="user", content=[result]),
                  dict(role="assistant", content=[dict(type="thinking", thinking="...")]),
                  dict(role="user", content=[result, result])])
    raw = json.dumps(original)
    data = json.loads(raw)
    relay.cache_codex_prefixes(data)
    marked = json.dumps(data)
    relay.cache_codex_prefixes(data)
    assert json.dumps(data) == marked
    for block in (data["tools"][-1], data["system"][-1],
                  data["messages"][1]["content"][0], data["messages"][-1]["content"][-1]):
        assert block.pop("cache_control") == {"type": "ephemeral"}
    assert json.dumps(data) == raw
    data["cache_control"] = {"type": "ephemeral"}
    relay.cache_codex_prefixes(data)
    del data["cache_control"]
    assert json.dumps(data) == raw


def test_native_cache_policy_unchanged(meter):
    post, api, transport, _ = meter
    system = [dict(type="text", text="instructions", cache_control={"type": "ephemeral", "ttl": "1h"})]
    msgs = [dict(role="user", content=[dict(type="text", text="hello")])]
    for api.agent in relay.NATIVE:
        post.reply(*relay.fake(relay.HAIKU, None, {}, 0))
        assert post(system=system, messages=msgs) == 200
        body = json.loads(transport.return_value.request.call_args.args[2])
        assert body["system"] == system and body["messages"] == msgs


def test_read_tokens_cross_tier_within_reservation(tmp_path):
    with (tmp_path/"ledger.jsonl").open("a+") as journal:
        meter = budget.Budget(journal, "claude")
        body = json.dumps(dict(messages=[dict(role="user", content="x"*100_001)])).encode()
        entry = {}
        assert meter.reserve(body, entry)
        tokens = entry["prompt_bound"]
        usage = dict(input_tokens=0, cache_read_input_tokens=100_000, output_tokens=2048)
        assert accounting.nanodollars(usage) == 100_000*10 + 2048*500
        usage["cache_read_input_tokens"] += 1
        assert accounting.nanodollars(usage) == 100_001*50 + 2048*2500
        miss = dict(input_tokens=0, cache_creation_input_tokens=tokens, output_tokens=2048,
                    cache_creation={"ephemeral_1h_input_tokens": tokens})
        assert accounting.nanodollars(miss) == entry["reserve_nusd"]
        usage.update(cache_creation_input_tokens=tokens-100_001)
        entry["usage"] = usage
        meter.settle(entry)
        assert meter.spent == 100_001*50 + (tokens-100_001)*625 + 2048*2500 < entry["reserve_nusd"]


def test_haiku_usage():
    usage = dict(input_tokens=90_000, output_tokens=512, cache_read_input_tokens=7_000,
                 cache_creation_input_tokens=3_000, cache_creation=dict(
                     ephemeral_1h_input_tokens=1_000, ephemeral_5m_input_tokens=2_000))
    assert accounting.price(usage) == pytest.approx(.009 + .000256 + .00007 + .0002 + .00025)
    assert accounting.price(dict(usage, input_tokens=90_001)) == pytest.approx(
        5 * (accounting.price(usage) + .0000001))
    assert accounting.price(dict(input_tokens=20000, output_tokens=512)) * 14 == pytest.approx(.031584)
    with pytest.raises(ValueError):
        accounting.price(dict(usage, cache_creation_input_tokens=1))


def test_remote_image_and_schema_are_distinct():
    assert not relay.remote_resource({"properties": {"image_url": {"type": "string"}}})
    assert not relay.remote_resource({"type": "input_image", "image_url": "data:image/png;base64,AA=="})
    assert relay.remote_resource({"type": "input_image", "image_url": "https://example.org/x"})
    assert relay.remote_resource({"source": {"type": "url", "url": "https://example.org/x"}})


def test_meter_limit(meter):
    post, api, transport, sg = meter
    api.ledger.extend([{}] * relay.MAX_CALLS)
    assert post() == 400
    assert not sg.called and not transport.called


def test_malformed_usage():
    events = list(relay.fake(relay.HAIKU, None, {}, 0))
    events[-2]["usage"] = {}
    with pytest.raises(ValueError):
        list(accounting.metered(events, {"model": relay.HAIKU, "fixture": True}))


@pytest.mark.parametrize("scope", ["trial", "total"])
def test_meter_paid_boundary(meter, scope):
    post, api, transport, sg = meter
    # Force a real Messages stream through both tiers with cache writes/reads.
    for i in (0, 1):
        post.counter.getresponse.return_value.read.return_value = json.dumps({"input_tokens": 100000+i}).encode()
        stream = list(relay.fake(relay.HAIKU, None, {}, i))
        stream[0]["message"]["usage"].update(
            input_tokens=90000+i, cache_read_input_tokens=7000, cache_creation_input_tokens=3000,
            cache_creation={"ephemeral_5m_input_tokens": 2000, "ephemeral_1h_input_tokens": 1000})
        post.reply(*stream)
        assert post(messages=[dict(role="user", content="x"*(120000+i))]) == 200
    expected = 9_522_500 + 5*9_522_600
    assert api.budget.spent == api.budget.total == expected
    # Leave only enough for the minimum reservation minus one nanodollar.
    minimum = 100001*500 + 2048*2500
    if scope == "trial":
        api.budget.spent = budget.TRIAL - minimum + 1
    else:
        api.budget.total = budget.TOTAL - minimum + 1
    assert post() == 400
    error = json.loads(post.body)["error"]
    assert error["code"] == "budget_exhausted" and scope + " cap" in error["message"]
    assert api.halted.is_set() and post() == 400
    assert api.ledger[-1]["error"] == scope + " cap"
    assert transport.call_count == sg.call_count == 2


@pytest.mark.parametrize("spent,total", [(budget.TRIAL, budget.TRIAL), (0, budget.TOTAL)])
def test_exhausted_meter(meter, spent, total):
    post, api, transport, sg = meter
    api.budget.spent, api.budget.total = spent, total
    assert post() == 400 and not transport.called and not sg.called


def test_prompt_alone_refused(meter):
    post, api, transport, sg = meter
    post.counter.getresponse.return_value.status = 503
    assert post(messages=[dict(role="user", content="x"*310000)]) == 400
    assert api.ledger[-1]["count_tokens"]["status"] == 503
    assert not transport.called and not sg.called


def test_budget_reopen(tmp_path):
    path = tmp_path/"journal"
    with path.open("a+") as f:
        b = budget.Budget(f, "claude")
        entry = {"usage": dict(input_tokens=100, output_tokens=20)}
        assert b.reserve(b"{}", entry)
        b.settle(entry)
        b.record("complete")
        with path.open("a+") as other, pytest.raises(BlockingIOError):
            budget.Budget(other, "opencode")
    with path.open("a+") as f:
        with pytest.raises(RuntimeError):
            budget.Budget(f, "claude")
        b = budget.Budget(f, "opencode")
        assert b.total == 20000 and not b.spent
        assert b.reserve(b"{}", {})
    with path.open("a+") as f, pytest.raises(RuntimeError):
        budget.Budget(f, "codex")


def test_native_retry(meter):
    post, api, transport, sg = meter
    assert post() == 200
    post.reply(*relay.fake(relay.HAIKU, None, {}, 1))
    assert post() == 200 and transport.call_count == sg.call_count == 2
    assert api.ledger[-1]["same_body_as"] == 1 and api.budget.spent == 7000


def test_persistent_http_stop(meter):
    post, api, transport, sg = meter
    transport.return_value.getresponse.return_value.status = 503
    for i in range(3):
        assert post() == 502
        assert api.halted.is_set() == (i == 2)
    assert post(messages=[]) == 403 and transport.call_count == 3
    assert api.budget.held == api.ledger[0]["reserve_nusd"] * 3


@pytest.mark.parametrize("stage", ["connect", "proxy_connect", "tls"])
def test_setup_retry(meter, monkeypatch, stage):
    post, api, transport, sg = meter
    monkeypatch.setattr(relay.time, "sleep", lambda _: None)
    conn = transport.return_value
    conn.stage = stage
    conn.connect.side_effect = [ConnectionResetError("private"), TimeoutError(), None]
    assert post() == 200
    assert conn.request.call_count == api.budget.calls == 1 and sg.call_count == 3
    row = api.ledger[0]
    assert [v.get("stage") for v in row["connections"]] == [stage, stage, None]
    assert row["connections"][0]["exception"] == "ConnectionResetError"
    assert "private" not in json.dumps(row) and not api.budget.held


def test_setup_exhaustion(meter, monkeypatch):
    post, api, transport, sg = meter
    monkeypatch.setattr(relay.time, "sleep", lambda _: None)
    conn = transport.return_value
    conn.stage = "tls"
    conn.connect.side_effect = TimeoutError()
    assert post() == 502
    assert conn.connect.call_count == 3 and not conn.request.called
    assert api.ledger[-1]["billing"] == "unsent" and not api.halted.is_set()
    assert not api.budget.held and not api.budget.pending
    conn.connect.side_effect = None
    assert post() == 200 and api.budget.calls == 2


@pytest.mark.parametrize("stage", ["send", "read", "parse"])
def test_no_relay_replay(meter, stage):
    post, api, transport, sg = meter
    conn = transport.return_value
    if stage == "parse":
        conn.getresponse.return_value.readline.side_effect = io.BytesIO(b"data: !\n\n").readline
    else:
        target = conn.request if stage == "send" else conn.getresponse
        target.side_effect = TimeoutError("secret")
    assert post() == (200 if stage == "parse" else 502)
    r = api.ledger[-1]
    assert r["stage"] == stage and r["billing"] == "unknown" and "secret" not in json.dumps(r)
    assert conn.request.call_count == 1 and not api.halted.is_set()
    assert api.budget.held == api.budget.trial_held == r["reserve_nusd"]
    conn.request.side_effect = conn.getresponse.side_effect = None
    post.reply(*relay.fake(relay.HAIKU, None, {}, 1))
    assert post() == 200 and api.ledger[-1]["same_body_as"] == 1
    m = accounting.reconcile("claude", api.ledger, [])["meter"]
    assert not m["complete"] and m["requests"] == 2 and m["known_cost_nusd"] == 3500
    assert m["held_nusd"] == r["reserve_nusd"] and m["settled"] == 1
    api.budget.spent = budget.TRIAL - 2 * r["reserve_nusd"] + 1
    assert post() == 400 and conn.request.call_count == 2


def test_isolation_stop(meter):
    post, api, transport, sg = meter
    api.inspect.side_effect = RuntimeError()
    assert post() == 502 and not transport.called


def test_estimate_alert_only(meter):
    post, api, transport, sg = meter
    api.alert_nusd = 3499
    assert post() == 200
    assert api.ledger[0]["warning"] and not api.halted.is_set()
    post.reply(*relay.fake(relay.HAIKU, None, {}, 1))
    assert post(messages=[]) == 200 and transport.call_count == 2


def test_abandoned_stream_settles(meter, monkeypatch):
    post, api, transport, sg = meter
    original = relay.Model.end_headers
    def drop(self):
        original(self)
        self.wfile.write = Mock(side_effect=BrokenPipeError())
    with monkeypatch.context() as patch:
        patch.setattr(relay.Model, "end_headers", drop)
        assert post() == 200
    assert api.ledger[0]["client_abandoned"]["error"] == "BrokenPipeError"
    assert not api.halted.is_set() and not api.budget.pending
    assert api.budget.spent == api.ledger[0]["charge_nusd"] > 0
    post.reply(*relay.fake(relay.HAIKU, None, {}, 1))
    assert post(messages=[]) == 200 and transport.call_count == 2


def test_runaway_guard(meter):
    post, api, transport, sg = meter
    assert relay.MAX_CALLS == 400
    for i in range(relay.MAX_CALLS):
        post.reply(*relay.fake(relay.HAIKU, None, {}, i))
        assert post(messages=[dict(role="user", content=str(i))]) == 200
    assert post() == 400
    assert sg.call_count == transport.call_count == api.inspect.call_count == 400
    assert post.counter.request.call_count == api.budget.calls == 400
    assert api.ledger[-1]["error"] == "runaway loop guard"
    assert b"Trial budget error" in post.body
    assert all(x["effective"]["max_tokens"] == 2048 for x in api.ledger[:-1])


def test_image_bound():
    def bound(block):
        return budget.prompt_bound(json.dumps(dict(messages=[
            dict(role="user", content=[dict(type="tool_result", content=[block])])])).encode())
    image = dict(type="image", source=dict(type="base64", media_type="image/png", data="a"*400000))
    assert 16000 < bound(image) < 20000
    assert bound(dict(type="text", text="a"*400000)) > 400000
    with pytest.raises(ValueError):
        bound(dict(type="document"))


@pytest.mark.parametrize("agent,structure", [
    ("claude", {"type": "result", "result": "Which one? Please confirm."}),
    ("opencode", {"type": "text", "part": {"text": "Which one？"}}),
    ("codex", {"type": "item.completed", "item": {"type": "agent_message", "text": "Which one?"}}),
])
def test_unanswered_final(agent, structure):
    text = json.dumps(structure, ensure_ascii=False)
    assert run.transcript(agent, text)[1] == "question"
    assert run.transcript(agent, text + "\n" + text.replace("Which one", "CLARIFICATION_NEEDED"))[1] == "marker"
    assert run.transcript(agent, text.replace("Which one?", "Done.").replace("Which one？", "Done."))[1] is None
    assert worker.PROMPT.endswith(worker.TEXT[0])
    assert all(message not in worker.PROMPT for message in worker.TEXT[1:])


def test_reconcile_auxiliary_and_reasoning():
    aux = dict(input_tokens=4, output_tokens=10, cache_creation_input_tokens=794)
    main = dict(input_tokens=12, output_tokens=700, output_tokens_details={"thinking_tokens": 602})
    ledger = [dict(allowed=True, fixture=False, inbox=name, usage=usage)
              for name, usage in ((None, aux), ("robot_inbox", main))]
    report = dict(usage=dict(input=12, output=98, reasoning=602), usd=accounting.price(main))
    row = accounting.reconcile("opencode", ledger, [report])
    assert row["auxiliary"][0]["request"] == 1
    assert row["delta"]["total"] == 808 and row["delta"]["cost_nusd"] == 104650
    assert row["meter"]["cost_nusd"] == 104650 + accounting.nanodollars(main)
    report = dict(usage=dict(input_tokens=12, output_tokens=700, reasoning_output_tokens=0))
    row = accounting.reconcile("codex", ledger[1:], [report])
    assert row["delta"]["total"] == 0 and row["delta"]["thinking"] == 602
    assert row["meter"]["tokens"]["total"] == 712
    assert accounting.reconcile("codex", ledger[1:], [])["meter"] == row["meter"]
    ledger.append(dict(allowed=True, fixture=False))
    incomplete = accounting.reconcile("codex", ledger, [report])["meter"]
    assert not incomplete["complete"] and incomplete["cost_usd"] is None and incomplete["tokens"] is None


@pytest.mark.parametrize("robot,camera", [
    ("panda", "external"), ("panda", "wrist"), ("tiago", "external"),
    ("tiago", "wrist"), ("tiago", "head"),
])
def test_calibrated_pixel(monkeypatch, robot, camera):
    from PIL import Image
    import base64
    axial = np.full((480, 640), 1.2344)
    axial[0, :4] = [0, float("nan"), float("inf"), 1000]
    axial[20, 40] = .4128
    monkeypatch.setattr("embodiedosworld.connect.tools.Camera.render", lambda cam, depth=False:
                        axial if depth else np.zeros((480, 640, 3), dtype=np.uint8))
    with Simulation(robot, kitchen="real") as sim:
        w = worker.Worker(sim, robot)
        def call(name, **params):
            args = dict(camera=camera, **params)
            return w.answer("tools/call", dict(name=name, arguments=args))

        def point(u, v, tick=0):
            return call("depth_point", frame_tick=tick, u=u, v=v)

        assert point(40, 20)["isError"] and w.tick == 0
        header, rgb, raw, preview = call("capture")["content"]
        meta = json.loads(header["text"])
        assert meta["frame"] == "base"
        def decode(block):
            return np.asarray(Image.open(io.BytesIO(base64.b64decode(block["data"]))))
        mm = decode(raw)
        assert mm[20, 40] == 413 and np.all(mm[0, :4] == 0)
        color = decode(preview)
        assert color.shape == (532, 640, 3) and not color[0, 0].any()
        assert np.array_equal(color[20, 40], color[490, 40])
        assert np.array_equal(color[100, 50], color[490, 600])
        expected = Picture(None, mm/1000, np.array(meta["K"]), np.array(meta["T_base_camera"]), "base").points()
        axial[:] = .9
        result = json.loads(point(40, 20)["content"][0]["text"])
        assert result["depth_m"] == .413 and np.allclose(result["xyz_m"], expected[20, 40])
        assert json.loads(point(0, 0)["content"][0]["text"])["xyz_m"] is None
        for u, v in [(0, 480), (-1, 0), (640, 0), (False, 1), (1.5, 0)]:
            assert point(u, v)["isError"]
        call("capture")
        assert point(40, 20)["isError"]


def test_authorized_continuation(tmp_path):
    import hashlib
    path = tmp_path/"journal"
    with path.open("a+") as f:
        b = budget.Budget(f, "claude")
        entry = {"usage": dict(input_tokens=100, output_tokens=20)}
        assert b.reserve(b"{}", entry)
        b.settle(entry)
        b.record("halt", total_nusd=b.total, pending_nusd=None)
    with path.open("a+") as f, pytest.raises(RuntimeError):
        budget.Budget(f, "claude")
    prefix = path.read_bytes()
    for amount, digest in ((0, hashlib.sha256(prefix).hexdigest()), (20000, "bad"),
                           (20000, hashlib.sha256(prefix).hexdigest())):
        marker = dict(event="continue", prior_nusd=amount, sha256=digest)
        path.write_bytes(prefix + json.dumps(marker).encode()+b"\n")
        with path.open("a+") as f:
            if not amount or digest == "bad":
                with pytest.raises(RuntimeError):
                    budget.Budget(f, "claude")
            else:
                b = budget.Budget(f, "claude")
                assert b.total == 20000 and b.spent == b.calls == 0
                b.record("complete")
    with path.open("a+") as f:
        with pytest.raises(RuntimeError):
            budget.Budget(f, "claude")
        assert budget.Budget(f, "opencode").total == 20000


@pytest.mark.parametrize("robot", ["panda", "tiago"])
def test_wait(robot):
    with Simulation(robot, kitchen="real") as sim:
        w = worker.Worker(sim, robot)

        def call(name, **args):
            result = w.answer("tools/call", dict(name=name, arguments=args))
            assert not result.get("isError")
            return json.loads(result["content"][0]["text"])

        assert w.answer("tools/call", dict(name="wait", arguments=dict(device="arm", timeout_ms=10)))["isError"]
        assert w.tick == 0
        call("inbox")
        call("ack")
        q = w.state()["position_rad"]
        q[0] += .25
        call("move_joints", position_rad=q, speed_rad_s=.5)
        start = w.tick
        for duration in (20000, worker.END + 1, 0, 1.5, True):
            error = w.answer("tools/call", dict(name="wait", arguments=dict(device="arm", timeout_ms=duration)))
            assert error["isError"]
            message = error["content"][0]["text"]
            assert "timeout_ms" in message and "12000" in message
            assert w.tick == start
        result = call("wait", device="arm", timeout_ms=worker.END)
        assert result["reason"] == "inbox" and w.messages == [2] and not w.current
        call("inbox")
        start = w.tick
        result = call("wait", device="arm", timeout_ms=7)
        assert result["reason"] == "timeout" and result["status"] == "running"
        assert result["elapsed_ms"] == w.tick-start == 7
        call("ack")
        call("stop")
        result = call("wait", device="arm", timeout_ms=100)
        assert result["reason"] == "terminal" and result["elapsed_ms"] == 0
        assert result["status"] == call("status")["arm"]["status"] == "stopped"
        call("set_gripper", width_m=.025, force_n=12)
        assert call("wait", device="gripper", timeout_ms=500)["reason"] == "inbox"
        assert call("inbox") == worker.TEXT[2]
        call("ack")
        call("move_joints", position_rad=q, speed_rad_s=.01)
        w.tick = worker.END - 6
        result = call("wait", device="arm", timeout_ms=200)
        assert w.tick == worker.END and result["elapsed_ms"] == 6 and result["reason"] == "timeout"
        assert w.answer("tools/call", dict(name="state"))["isError"]


def test_wait_wakes_at_exact_issue_and_terminal_ticks():
    with Simulation("panda", kitchen="real") as sim:
        w = worker.Worker(sim, "panda")
        w.call("inbox", {})
        w.call("ack", {})
        q = w.state()["position_rad"]
        q[0] += .25
        w.call("move_joints", dict(position_rad=q, speed_rad_s=.5))
        def wait():
            result = w.answer("tools/call", dict(name="wait", arguments=dict(device="arm", timeout_ms=3000)))
            return json.loads(result["content"][0]["text"])
        wake = wait()
        assert wake["reason"] == "inbox" and wake["elapsed_ms"] == w.tick == w.triggers[-1]["tick"] > 0
        assert w.call("inbox", {}) == worker.TEXT[1]
        w.call("ack", {})
        done = wait()
        assert done["reason"] == "terminal" and done["status"] == "reached"
        assert done["elapsed_ms"] > 0 and w.tick == w.transitions[-1]["tick"]


def test_no_new_model_request_after_episode(meter):
    post, api, transport, sg = meter
    api.episode = Mock(tick=worker.END, end=worker.END)
    with pytest.raises((http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)):
        post()
    assert not transport.called and not sg.called and not api.ledger and not api.budget.pending


def test_carry_pending_through_continuation(tmp_path):
    import hashlib
    path = tmp_path/"journal"
    with path.open("a+") as f:
        b = budget.Budget(f, "claude")
        assert b.reserve(b"{}", {})
        hold = b.pending
        b.record("halt", total_nusd=0, pending_nusd=hold)
    prefix = path.read_bytes()
    for held in (0, hold):
        row = dict(event="continue", prior_nusd=0, held_nusd=held,
                   sha256=hashlib.sha256(prefix).hexdigest())
        path.write_bytes(prefix + json.dumps(row).encode() + b"\n")
        with path.open("a+") as f:
            if not held:
                with pytest.raises(RuntimeError):
                    budget.Budget(f, "claude")
            else:
                b = budget.Budget(f, "claude")
                assert b.held == hold and not b.trial_held
                assert b.reserve(b"{}", {})
                b.failed(dict(stage="send", exception="TimeoutError"), unsent=False)
                b.record("complete")
    with path.open("a+") as f:
        b = budget.Budget(f, "opencode")
        assert b.held == 2 * hold and not b.trial_held
        b.total = budget.TOTAL - 3 * hold + 1
        row = {}
        assert not b.reserve(b"{}", row) and row["error"] == "total cap"
