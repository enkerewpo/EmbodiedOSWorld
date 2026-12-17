# Offline rendering

A recording pairs a glTF scene with a pose track. Use offline frames for
visualization and recorded observations for sensor evaluation.

## Render with Blender

For a kitchen recording in `out/run`, install Blender 4.x with glTF and
Cycles on `PATH`, or set `EOW_BLENDER_PYTHON` to Python with `bpy`.

```sh
eosworld run scripts/replay.py --cycles out/run --camera kitchen --stop 101 \
  --stride 40
```

This renders rows 0, 40 and 80. `--stop` is exclusive. Use `--start` to
resume or omit `--stop` to finish. At 1 kHz, stride 40 gives 25 fps.
For [showcase](showcase.md) ticks 0, 40 and 80, select rows 0, 1 and 2.
Replays overwrite `frames/<nine-digit-tick>.png` and reuse the latest
liquid mesh through each tick.

The [script](../scripts/replay.py) clears Blender's startup scene.
Older recordings also support direct background replay.

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python scripts/replay.py -- out/run --camera kitchen --stop 101 \
  --stride 40
```

Default camera `external` uses 1280 × 960. Choose `kitchen`, `wrist` or
`observer` if recorded. Set `--size WIDTH HEIGHT` and `--samples` for
resolution and Cycles samples per pixel.

## Record directly

Use a fresh directory. Closing the exporter finishes the compressed track.

```python
from contextlib import closing
import mujoco as mj
from embodiedosworld.rendering.export import Exporter
from embodiedosworld.scenes.compose import build

model, data = build("panda", cloth=True)
with closing(Exporter(model, "out/drop")) as output:
    output.record(data, 0)
    for tick in range(1, 201):
        mj.mj_step(model, data)
        output.record(data, tick)
```

## Use another renderer

Copy the following files together. Blender replay also needs the script's
[HDR assets](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2), which it downloads once. Source licenses still apply.

| File | Contents |
| --- | --- |
| `scene.gltf` | First sample, nodes, cameras and materials (glTF 2.0) |
| `scene.bin` | Positions, available normals, UVs and triangle indices |
| `poses.jsonl.gz` | One JSON row per recorded tick |
| `liquid/<nine-digit-tick>.npz` | Optional world-space liquid surface |

`Exporter.record(data, tick, liquid=None)` stores integer `tick` and seconds
`time`. Match `bodies` and `flex` keys to node names.

- Replace absolute body transforms `[x,y,z,qw,qx,qy,qz]`, preserving local
  children and the fixed world. `wrist` faces −Z with +Y up.
- Replace world flex vertices in mesh order and recompute two-sided normals.
  Liquid arrays are `vertices`, `faces` and optional `normals`.
- Convert Z-up meters to native glTF with `[x,z,-y]` and `[qx,qz,-qy,qw]`.
  Blender handles this conversion.

Exports omit hidden groups and sites, truncate unlimited axes at ±5 m and
use available material values, planar box textures and indexed mesh UVs.
