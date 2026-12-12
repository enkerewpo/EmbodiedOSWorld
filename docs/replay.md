# Offline rendering

The episode recorder writes a self-contained scene and a compressed pose track into the run directory. Copy the following files and any liquid directory together to render on another machine. The renderer needs neither MuJoCo nor the original asset checkout. The source models' licenses still apply to the exported geometry and texture.

| File | Contents |
| --- | --- |
| `scene.gltf` | glTF 2.0 scene at the first sample, with body and geometry nodes, materials and camera nodes |
| `scene.bin` | Vertex positions, normals where available, UV coordinates for textured boxes and triangle indices |
| `poses.jsonl.gz` | One gzip-compressed JSON Lines stream with a row per recorded tick |
| `liquid/<nine-digit-tick>.npz` | Optional sampled world-space liquid vertices, surface normals and triangle indices |

## Render with Blender

Run the [replay script](../scripts/replay.py) in a fresh background Blender process with glTF import and Cycles available. It clears that process's startup scene. Use Blender 4.x on your PATH or set `EOW_BLENDER_PYTHON` to a Python executable with the Blender `bpy` package. The script uses the HDR panorama in [render_assets](../src/embodiedosworld/render_assets/). Keep that directory beside the project when rendering elsewhere.

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 101 --stride 40
```

The equivalent direct invocation works with older recordings too.

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python scripts/replay.py -- out/run --camera kitchen --stop 101 --stride 40
```

This selects sample indices 0, 40 and 80, with an exclusive stop at 101. With one sample every millisecond, a stride of 40 corresponds to 25 frames per simulated second. Omit `--stop` to render through the end. Set `--start` to resume at a particular sample and `--samples` to change Cycles samples per pixel. Output goes to `frames/<nine-digit-tick>.png` under the recording directory. Repeating a selection overwrites those frames. The default camera is `external`. Only kitchen scenes include `kitchen`. New recordings also contain the moving `wrist` camera. Set `--size WIDTH HEIGHT` to override 1280 × 960. Sample indices refer to pose rows, so a showcase recorded at ticks 0, 40 and 80 uses indices 0, 1 and 2. Replay holds the most recent liquid mesh at or before each selected tick.

## Record directly

The same exporter works with a compiled scene outside the episode recorder. Use a fresh directory for each run. Always close the exporter to finish the gzip stream.

```python
from contextlib import closing
import mujoco as mj
from embodiedosworld.export import Exporter
from embodiedosworld.scene import build

model, data = build("panda", cloth=True)
with closing(Exporter(model, "out/drop")) as output:
    output.record(data, 0)
    for tick in range(1, 201):
        mj.mj_step(model, data)
        output.record(data, tick)
```

## Use another renderer

Read each JSON row in order. `tick` is the caller's integer tick and `time` is simulation time in seconds. The keys in `bodies` and `flex` match glTF node names exactly.

- Each body value is an absolute world pose `[x, y, z, qw, qx, qy, qz]` in MuJoCo coordinates. Replace the body transform and keep its children in their local frames. The world body's transform stays fixed.
- Each flex value is an array of world-space XYZ positions in the glTF mesh's vertex order. Replace the positions and recompute surface normals. The towel and cloth are two-sided triangle surfaces with fixed topology.
- The track uses metres and Z up. Blender's glTF importer converts the scene to that basis. For a renderer working in native glTF coordinates, use `[x, z, -y]` and the glTF quaternion `[qx, qz, -qy, qw]`. Apply the same position conversion to flex vertices.

The snapshot includes default-visible MuJoCo geoms and triangular flexes. Hidden collision groups and sites are omitted. The optional `wrist` pose follows the body pose format and uses camera-local −Z forward and +Y up. Infinite planes use a five-metre half-extent along each unlimited axis. Materials use RGBA and available metallic and roughness values, with planar RGB texture mapping for boxes and indexed UVs for textured meshes. Offline lighting and shading differ from the simulator's camera observations. Use the recorded observations for sensor evaluation.
