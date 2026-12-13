"""Meter raw Anthropic Messages events before any downstream format conversion."""
import json


def nanodollars(usage):
    # Standard global Messages rates in thousandths of a dollar per million.
    # https://platform.claude.com/docs/en/about-claude/pricing
    ordinary = usage["input_tokens"]
    output = usage["output_tokens"]
    reads = usage.get("cache_read_input_tokens", 0)
    writes = usage.get("cache_creation_input_tokens", 0)
    split = usage.get("cache_creation") or {}
    hour = split.get("ephemeral_1h_input_tokens", 0)
    short = split.get("ephemeral_5m_input_tokens", writes - hour)
    if any(type(n) is not int or n < 0 for n in (ordinary, output, reads, writes, hour, short)):
        raise ValueError("Invalid usage")
    if short + hour != writes:
        raise ValueError("Inconsistent cache writes")
    factor = 5 if ordinary + reads + writes > 100_000 else 1
    return factor * (ordinary*100 + output*500 + reads*10 + short*125 + hour*200)


def price(usage):
    return nanodollars(usage) / 1e9


def messages(response):
    """Anthropic SSE over HTTPResponse. Bound each event, including multiline data."""
    parts = []
    remaining = 16 << 20
    while line := response.readline(remaining + 1):
        remaining -= len(line)
        if remaining < 0:
            raise ValueError("Oversized event")
        line = line.rstrip(b"\r\n")
        if line.startswith(b"data:"):
            parts.append(line[5:].lstrip())
        elif not line:
            if parts:
                yield json.loads(b"\n".join(parts))
                parts.clear()
            remaining = 16 << 20


def metered(events, entry):
    usage = {}
    for event in events:
        kind = event["type"]
        if kind == "error":
            raise ValueError("Upstream stream error")
        if kind == "message_start":
            message = event["message"]
            entry["upstream_model"] = message["model"]
            if entry["upstream_model"] != entry["model"] or usage:
                raise ValueError("Unexpected upstream model or repeated start")
            usage.update(message["usage"])
        elif kind == "message_delta":
            # Cumulative counts. Preserve cache details reported only at start.
            if "output_tokens" not in event["usage"]:
                raise ValueError("Missing cumulative output count")
            usage.update(event["usage"])
            entry["stop_reason"] = event["delta"].get("stop_reason")
        elif kind == "message_stop":
            if not entry.get("upstream_model") or not entry.get("stop_reason"):
                raise ValueError("Missing upstream usage")
            estimate = price(usage)
            entry.update(usage=usage, estimated_usd=estimate,
                         cost_usd=0 if entry["fixture"] else estimate)
            yield event
            return
        yield event
    raise ValueError("Missing message_stop")


def tokens(usage, source="messages"):
    """Normalize diagnostic counters. Thinking is always a subset of output."""
    if source == "opencode":
        cache = usage.get("cache", {})
        thinking = usage.get("reasoning")
        return dict(input=usage["input"], read=cache.get("read", 0), write=cache.get("write", 0),
                    output=usage["output"] + (thinking or 0), thinking=thinking)
    if source == "codex":
        read = usage.get("cached_input_tokens", 0)
        write = usage.get("cache_write_input_tokens", 0)
        return dict(input=usage["input_tokens"] - read - write, read=read, write=write,
                    output=usage["output_tokens"], thinking=usage.get("reasoning_output_tokens"))
    return dict(input=usage["input_tokens"], read=usage.get("cache_read_input_tokens", 0),
                write=usage.get("cache_creation_input_tokens", 0), output=usage["output_tokens"],
                thinking=(usage.get("output_tokens_details") or {}).get("thinking_tokens"))


def totals(rows):
    counts = {key: sum(row[key] for row in rows) if all(row[key] is not None for row in rows) else None
              for key in ("input", "read", "write", "output", "thinking")}
    counts["total"] = sum(counts[k] for k in ("input", "read", "write", "output"))
    return counts


def reconcile(agent, ledger, reports):
    """Settle only from upstream usage. Keep native estimates and missing data distinct."""
    calls = [x for x in ledger if x.get("allowed") or x.get("billing") == "unknown"]
    known = [x for x in calls if "usage" in x]
    complete = len(known) == len(calls)
    cost = sum(nanodollars(x["usage"]) for x in known if not x["fixture"])
    meter = dict(requests=len(calls), complete=complete,
                 tokens=totals([tokens(x["usage"]) for x in known]) if complete else None,
                 cost_nusd=cost if complete else None, cost_usd=cost/1e9 if complete else None,
                 known_cost_nusd=cost)
    meter.update(known_tokens=totals([tokens(x["usage"]) for x in known]),
                 held_nusd=sum(x["reserve_nusd"] for x in calls if x.get("billing") == "unknown"),
                 settled=len(known), unsent=sum(x.get("billing") == "unsent" for x in ledger))
    result = dict(source="meter", meter=meter, cli_reports=reports, auxiliary=[], delta=None)
    if not reports or not complete or not calls:
        return result
    try:
        cli = totals([tokens(r["usage"], agent) for r in reports])
        usd = [r.get("usd") for r in reports]
        native = sum(round(n*1e9) for n in usd) if None not in usd else None
    except (KeyError, TypeError, ValueError, OverflowError):
        result["cli_error"] = "unrecognized usage"
        return result
    result.update(cli_tokens=cli, cli_estimate_nusd=native)
    result["delta"] = {k: v-cli[k] if v is not None and cli[k] is not None else None
                       for k, v in meter["tokens"].items()}
    if native is not None and not any(x["fixture"] for x in calls):
        result["delta"]["cost_nusd"] = cost-native
    for i, x in enumerate(calls, 1):
        if agent == "opencode" and not x.get("inbox"):
            result["auxiliary"].append(dict(request=i, tokens=tokens(x["usage"]),
                                            cost_nusd=0 if x["fixture"] else nanodollars(x["usage"])))
    return result
