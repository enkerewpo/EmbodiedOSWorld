# Scripted demonstrations

Three short scripts pick up a mug, pour water and stack two cups. They read the true positions of the objects, so they show that a task is possible, not that a system can solve it. Use them to check your installation or to make a video.

## Run one

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/showcase.py --robot panda --task pick \
  --kitchen modeled --output out/guide-pick
```

Watch `observer.mp4` in the output directory. `result.json` says whether the task succeeded. Use a new directory each time.

| `--task` | What has to be true at the end |
| --- | --- |
| [`pick`](../tasks/showcase_pick.bddl) | The mug is upright and held at least 6 cm above the table. |
| [`pour`](../tasks/showcase_pour.bddl) | At least 80% of the water is in the bowl. The glass is still held up. |
| [`stack`](../tasks/showcase_stack.bddl) | One cup stands on the other. Both are upright and released. |

`--robot` accepts `panda` or `tiago`.

## Videos

<div class="catalog pair">
<figure class="plate">
<video controls playsinline preload="none" poster="./media/panda-pour.jpg" :src="withBase('/media/panda.mp4')" aria-label="Panda picks, pours and stacks"></video>
<figcaption>Panda</figcaption>
</figure>
<figure class="plate">
<video controls playsinline preload="none" poster="./media/tiago-pour.jpg" :src="withBase('/media/tiago.mp4')" aria-label="TIAGo picks, pours and stacks"></video>
<figcaption>TIAGo</figcaption>
</figure>
</div>

<script setup>
import { withBase } from 'vitepress'
</script>

## Make your own in HD

For 1280 × 720, configure [Filament Vulkan](rendering.md) and
[Blender](modeled-kitchen.md#render), then run all six takes.

```sh
uv run scripts/fetch_render.py
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for robot in panda tiago; do
  uv run python -m scripts.bake_kitchen --robot "$robot" --kitchen modeled
  for task in pick pour stack; do
    uv run scripts/showcase.py --robot "$robot" --task "$task" \
      --kitchen modeled --hd --backend cpu --particles 5000 \
      --output "out/$robot/$task"
  done
done
```

Omit `--kitchen modeled` from both commands for `real`.
Only `pour` uses `--particles` and `--backend` (`auto`, `cpu`, `cuda`)
with 80 mL. `--video-ticks 40` captures 25 fps. Choose `--camera external`
(action), `wide` or `kitchen`. Omitting `--hd` restores 640 × 480 at the
same vertical angle.

### Render one frame with Cycles

For a [Cycles still](replay.md) at the first tilt, convert ticks to sample rows.

```sh
run=out/panda/pour
sample=$(uv run python -c 'import json, sys
ticks = json.load(open(sys.argv[1]))["stage_ticks"]
print(round(ticks["tilt_85"] / 40))' "$run/result.json")
uv run scripts/replay.py --cycles "$run" --camera external \
  --start "$sample" --stop "$((sample + 1))" --samples 32
```

## Grasp and pour measurements

`result.json` also contains these values. They do not affect the result.

| Field | Measurement |
| --- | --- |
| `max_finger_overlap_mm` | Maximum finger penetration into the object across ticks, zero if none |
| `min_glass_clearance_mm` | Minimum visual separation bound across pour ticks with overlapping finger and glass heights |
| `min_frame_clearance_mm` | Same bound over sampled frames |
| `stage_ticks`, `end_tick` | Action and completion ticks |
| `volumes_ml` | Final water distribution |

Contact margins are 0.2 mm for pads and 0.45 mm extra for glass walls.
The clearance test clips finger triangles to the glass height and projects
them against a bounding cylinder along the closing axis. Positive values
confirm separation. Negative values warrant inspection because the glass
tapers. Clearance does not affect scoring.
