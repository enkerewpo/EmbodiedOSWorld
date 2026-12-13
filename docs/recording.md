# Recording

Each scored episode writes a trial directory. Start with the verdict, then follow command IDs and ticks through the logs. After the [two-terminal example](connect.md#run-a-pair), run

```sh
uv run python - <<'PY'
import json
from pathlib import Path
trial = Path("out/my-first-run")
result = json.loads((trial / "result.json").read_text())
print(result["success"], result["passed"], result["active"])
PY
```

Expect `True 1 1`. The [reference verdict](../episodes/changes.result.json) shows the same active goal.

## Trial files

| File | Contents |
| --- | --- |
| `manifest.json`, `start.npy` | Effective episode, epoch, handshake, MuJoCo version, input and model hashes, settled integration state |
| `events.jsonl` | Events, deliveries, acknowledgments, claims, restorations |
| `commands.jsonl` | Commands and receipts in Protobuf JSON |
| `sensors.jsonl` | Frame hashes, validity, capture and delivery ticks |
| `truth.npz` | `tick` and `integration` at trace intervals and the final tick |
| `observer.mp4` | H.264 preview sampled every `video_ticks` |
| `scene.gltf`, `scene.bin`, `poses.jsonl.gz` | [Replay](replay.md) geometry and per-tick transforms |
| `volumes.json`, `liquid/<tick>.npz` | Optional volume traces and surface meshes for [liquid](liquid.md) playback |
| `result.json` | `verdict.v1` with goals, event outcomes, violations, timings and hashes |

JSON Lines logs pair ticks with monotonic nanoseconds. Sampled traces and video can miss brief contacts. To save images alongside transitions, add `--record-fps 10` to the worker. `--privileged` includes private poses and segmentation in [training data](data.md). Neither flag changes the client stream.
