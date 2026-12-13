# Events and faults

An [episode](../episodes/changes.json) schedules instructions and device faults in simulation ticks. Inspect the schedule without starting a worker.

```sh
uv run python - <<'PY'
import json
from pathlib import Path
for event in json.loads(Path("episodes/changes.json").read_text())["events"]:
    print(event["tick"], event["op"], event.get("task") or event["device"])
PY
```

Events run in `(tick, seq)` order. The sequence number is the event ID.

| Operation | Effect |
| --- | --- |
| `add` | Start a new task at revision 1. |
| `replace` | Retire `expected_rev` and activate its successor. |
| `cancel` | Retire `expected_rev` and advance the revision. Cleanup and prohibitions still apply. |
| `fault` | Change device behavior for `[tick, until_tick)`. |

The worker repeats public events until acknowledged. Acknowledge each delivery, dispatch once per ID within an episode and epoch. The first acknowledgment must arrive within `Hello.task_ack_limit_ticks` (150 ticks here). `deadline_tick` is the episode end. Retirement leaves queued motion intact.

## Faults

- **Camera outage** (`drop_frames`). An affected `external` or `wrist` image has `valid=false` and empty bytes. No scheduled capture gives an empty image list. The example hides the wrist fault at tick 500 with `sensor_only`, so no acknowledgment is due.
- **TIAGo base delay** (`delay`). Commands submitted during the outage get the longest active `delay_ticks` added to their target. Expiry stays fixed. A queued command can expire before application.

Restoration precedes new faults at the same tick. A public fault identifies the device and mode. The worker keeps duration and delay private. See [checker controls](known-answers.md) for recovery tests.
