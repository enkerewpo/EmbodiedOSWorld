"""Human-readable summary of a private worker result."""
import json


def report(root):
    path = root/"result.json"
    result = json.loads(path.read_text(encoding="utf-8"))
    invalid = result.get("invalid") or result.get("error")
    lag = result.get("max_lag_s")
    if invalid:
        print(f"INVALID — {invalid}. Do not use this score.")
    else:
        print("VALID —", "PASS" if result["success"] else "FAIL")
    if lag is not None:
        limit = result.get("lag_limit_s", .1)
        suffix = f" (limit {limit*1000:g} ms)" if result["clock"] == "realtime" else " (lockstep)"
        print(f"Max lag {lag*1000:.2f} ms{suffix}")
    if "max_frame_delay_s" in result:
        print(f"Max camera delay {result['max_frame_delay_s']*1000:.2f} ms before transport")
    missed = set()
    with (root/"commands.jsonl").open(encoding="utf-8") as commands:
        for line in commands:
            receipt = json.loads(line).get("receipt", {})
            if receipt.get("state") == "expired":
                missed.add(receipt["id"])
    print("Missed targets", ", ".join(sorted(missed)) or "none")
    violations = result["violations"]
    events = result["events"]
    late = [e["seq"] for e in events if e.get("timely") is False]
    if violations:
        print("First violated rule", json.dumps(violations[0]))
    elif late:
        print("First violated rule — missing or late ACK for event", late[0])
    else:
        print("First violated rule — none")
    for event in events:
        if "final" in event and "retired_by" not in event:
            print(f"Goal {event['task']}@{event['rev']}", "PASS" if event["final"] else "FAIL")
    if (root/"observer.mp4").is_file():
        print("Video ", root/"observer.mp4")
    print("Result", path)
    return 2 if invalid else int(not result["success"])
