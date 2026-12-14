"""One append-only journal per smoke batch. Only the single-threaded meter writes."""
import hashlib
import json
import os

from accounting import nanodollars

TRIAL = 300_000_000
TOTAL = 1_000_000_000
MAX_OUTPUT = 2048
MAX_CALLS = 400  # Emergency loop guard, independent of the spending policy.
ORDER = ("claude", "opencode", "codex")


def prompt_bound(body):
    return byte_bound(json.loads(body), len(body))


def byte_bound(data, size):
    """Budget text by serialized bytes, plus framing and a padded visual-token limit.

    Only discount binary data in actual message image positions. Never discount
    arbitrary text, schemas or tool arguments that happen to look like images.
    """
    bound = size + 8192
    blocks = [b for m in data.get("messages", []) if isinstance(m.get("content"), list)
              for b in m["content"]]
    for block in blocks:
        if block["type"] == "tool_result" and isinstance(block["content"], list):
            blocks.extend(block["content"])
        if block["type"] == "document":
            raise ValueError("Unsupported content")
        if block["type"] == "image":
            src = block["source"]
            if src["type"] != "base64" or not src["media_type"].startswith("image/"):
                raise ValueError("Unsupported image")
            # Anthropic vision caps high-resolution images at 4,784 visual tokens.
            bound += 8192 - len(src["data"])
    return bound + 64 * (len(blocks) + len(data.get("messages", [])) + len(data.get("tools", [])))


def miss_cost(data, tokens):
    """Price the full prompt with zero reads and the most expensive enabled write."""
    if type(tokens) is not int or tokens <= 0:
        raise ValueError("Invalid prompt count")
    usage = dict(input_tokens=tokens, output_tokens=MAX_OUTPUT)
    blocks = [data, *data.get("tools", [])]
    if isinstance(data.get("system"), list):
        blocks.extend(data["system"])
    for message in data.get("messages", []):
        if isinstance(message["content"], list):
            blocks.extend(message["content"])
    for block in blocks:
        if "cache_control" in block:
            usage.update(input_tokens=0, cache_creation_input_tokens=tokens)
            if block["cache_control"].get("ttl", "5m") != "5m":
                usage["cache_creation"] = {"ephemeral_1h_input_tokens": tokens}
                break
    return nanodollars(usage)


class Budget:
    def __init__(self, file, agent, run=None, total=TOTAL):
        """The cups trial runs each agent once, in order. Runs with a name may come in any order, but only once."""
        import fcntl  # not on Windows, where agents/local.py runs without a budget
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.file, self.agent, self.limit = file, agent, total
        file.seek(0)
        lines = file.readlines()
        rows = [json.loads(line) for line in lines]
        # A separately authorized continuation keeps the entire journal, including holds.
        # No automatic restart after a halt, and no resetting the batch balance.
        offset = 0
        self.held = self.total = 0
        pending = None
        for i, row in enumerate(rows):
            event = row["event"]
            if event == "reserve":
                if pending or not 0 < row["reserve_nusd"] <= TRIAL:
                    raise RuntimeError("Invalid reservation")
                pending = row
            elif event in ("charge", "hold", "release"):
                if not pending or (pending["agent"], pending["request"]) != (row["agent"], row["request"]):
                    raise RuntimeError("Unmatched reservation")
                if event == "charge":
                    if not 0 <= row["charge_nusd"] <= pending["reserve_nusd"]:
                        raise RuntimeError("Invalid charge")
                    self.total += row["charge_nusd"]
                elif event == "hold":
                    self.held += pending["reserve_nusd"]
                pending = None
            elif event == "continue":
                prior = rows[i-1]
                amount = pending["reserve_nusd"] if pending else None
                self.held += amount or 0
                if (not i or prior["event"] != "halt" or prior["pending_nusd"] != amount
                        or prior["total_nusd"] != self.total or row["prior_nusd"] != self.total
                        or row.get("held_nusd", 0) != self.held
                        or row["sha256"] != hashlib.sha256("".join(lines[:i]).encode()).hexdigest()):
                    raise RuntimeError("Invalid journal continuation")
                pending = None
                offset = i + 1
        if pending:
            raise RuntimeError("Unresolved reservation")
        started = [r for r in rows[offset:] if r["event"] == "start"]
        previous = [r["agent"] for r in started]
        repeated = run in [r.get("run") for r in started] if run else (
            previous + [agent] != list(ORDER[:len(previous)+1]))
        if (repeated
                or (len(rows) > offset and rows[-1]["event"] != "complete")):
            raise RuntimeError("Duplicate, out-of-order or interrupted batch")
        self.trial_held = 0
        self.spent = self.calls = 0
        self.pending = None
        self.seen = {}
        self.record("start", prior_nusd=self.total, held_nusd=self.held, trial_cap_nusd=TRIAL, total_cap_nusd=total, run=run)

    def record(self, event, **fields):
        self.file.write(json.dumps(dict(event=event, agent=self.agent, **fields)) + "\n")
        self.file.flush()
        os.fsync(self.file.fileno())

    def reserve(self, body, entry, *, counter=None):
        digest = hashlib.sha256(body).hexdigest()
        if self.pending or self.calls >= MAX_CALLS:
            raise ValueError("Unsettled request or runaway loop")
        data = json.loads(body)
        # Validate content before either POST. Keep the original emergency
        # allowance, including its long-context rates, on counter failure.
        fallback = byte_bound(data, len(body))
        count = counter(data) if counter else None
        if count is None:
            tokens, amount = fallback, fallback * 1000 + MAX_OUTPUT * 2500
        else:
            tokens, amount = count, miss_cost(data, count)
        entry.update(byte_bound=fallback, prompt_bound=tokens, reserve_nusd=amount, prior_trial_nusd=self.spent,
                     prior_total_nusd=self.total, held_nusd=self.held, trial_held_nusd=self.trial_held)
        if digest in self.seen:
            entry["same_body_as"] = self.seen[digest]
        if self.spent + self.trial_held + amount > TRIAL or self.total + self.held + amount > self.limit:
            entry["error"] = "trial cap" if self.spent + self.trial_held + amount > TRIAL else "total cap"
            return False
        self.calls += 1
        self.seen[digest] = self.calls
        self.pending = amount
        self.record("reserve", request=self.calls, reserve_nusd=amount)
        return True

    def failed(self, entry, *, unsent):
        """Close this attempt. A new client request always needs a new reservation."""
        if not self.pending:
            raise RuntimeError("Missing reservation")
        if not unsent:
            self.held += self.pending
            self.trial_held += self.pending
        entry["billing"] = "unsent" if unsent else "unknown"
        self.record("release" if unsent else "hold", request=self.calls,
                    reserve_nusd=self.pending, held_nusd=self.held,
                    stage=entry["stage"], exception=entry["exception"])
        self.pending = None

    def settle(self, entry):
        usage = entry["usage"]
        amount = nanodollars(usage)
        self.total += amount
        self.spent += amount
        entry.update(charge_nusd=amount, trial_nusd=self.spent, total_nusd=self.total)
        self.record("charge", request=self.calls, charge_nusd=amount,
                    trial_nusd=self.spent, total_nusd=self.total)
        if (amount > self.pending or usage["output_tokens"] > MAX_OUTPUT
                or self.spent + self.trial_held > TRIAL or self.total + self.held > self.limit):
            raise ValueError("Usage exceeded reservation")
        self.pending = None
