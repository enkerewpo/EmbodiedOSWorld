# Recordings

Every episode leaves a directory behind. It contains the score, a video and enough data to replay the run.

## Start with the result

```sh
uv run python -m json.tool out/my-first-run/result.json | less
```

| Field | Meaning |
| --- | --- |
| `success` | The robot passed. |
| `passed`, `active` | How many tasks met their goals, out of those still active at the end. |
| `violations` | Rules that were broken and the tick when it happened, in order. |

[This example](../episodes/changes.result.json) is the result of a passing first episode.

If a run failed, note the tick of the violation. Then look for the same tick in `commands.jsonl` to see what your system had asked for, and in `events.jsonl` to see what it had been told.

## All the files

| File | Contents |
| --- | --- |
| `result.json` | Goals, rules, timings and the verdict |
| `observer.mp4` | A preview video. It shows only some of the steps, so it can miss a short contact. |
| `events.jsonl` | Instructions, acknowledgments and status claims |
| `commands.jsonl` | Your commands and what became of each |
| `sensors.jsonl` | When each image was taken and delivered, and whether it was valid |
| `manifest.json`, `start.npy` | Episode settings, versions, file hashes and the starting state |
| `truth.npz` | Full simulator state at regular intervals |
| `scene.gltf`, `scene.bin`, `poses.jsonl.gz` | Shapes and movement for [replay](replay.md) |
| `volumes.json`, `liquid/` | Water amounts and surfaces, when there is [liquid](liquid.md) |

The gRPC worker records the effective renderer in `result.json` under `rendering`. Keep the renderer and observation settings pinned for a comparison; a renderer name is not proof of pixel equality. Input digests in `manifest.json` use namespaced keys (`code/`, `inputs/`); older recordings used basenames.

To save camera images for training, add `--record-fps 10` to the worker. `--privileged` also saves true object positions and segmentation masks. Your system sees neither. [Collect data](data.md) covers both.
