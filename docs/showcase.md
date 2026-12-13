# Kitchen demonstrations

Each script starts fresh and uses vessel poses and SDK controls to test
grasping, pouring or stacking. These runs cannot assess a camera policy.

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/showcase.py --robot panda --task pick --kitchen modeled --output out/guide-pick
```

Open `observer.mp4` and check `success` in `result.json`. A failed verdict
returns status 1. Use a fresh directory per take.

## What passes

After 250 ms of settling, `run(sim, task, recorder=None, video_ticks=40)`
acknowledges the task at tick zero. Every predicate must hold for the
last 200 ticks at 1 kHz.

| Take | Required final state |
| --- | --- |
| [pick](../tasks/showcase_pick.bddl) | Both fingers hold the upright mug ≥60 mm above the table. |
| [pour](../tasks/showcase_pour.bddl) | Hold the raised glass. The released upright bowl rests on the table with ≥80% of the water. |
| [stack](../tasks/showcase_stack.bddl) | Release both cups upright, upper on lower, lower on table. Support requires contact and low relative velocity. |

The grasp closes along X. Panda pours toward +Y. TIAGo approaches from
the opposite side after rotating its wrist. Both tilt to 85° then 113°.
Stacking releases `cup` above the 82 mm rim of `cup2`.

## Record and replay

| Filament video | Kitchen | Lift | Pour | Stack |
| --- | --- | --- | --- | --- |
| [Panda](media/panda.mp4) | [Room](media/panda-kitchen.jpg) | [Mug](media/panda-pick.jpg) | [Glass](media/panda-pour.jpg) | [Cups](media/panda-stack.jpg) |
| [TIAGo](media/tiago.mp4) | [Room](media/tiago-kitchen.jpg) | [Mug](media/tiago-pick.jpg) | [Glass](media/tiago-pour.jpg) | [Cups](media/tiago-stack.jpg) |

These [modeled kitchen](modeled-kitchen.md) videos play at simulated speed.
The room photos show an earlier layout. See [pour results](scene-measurements.md#demonstrations).

For 1280 × 720, configure [Filament Vulkan](rendering.md) and
[Blender](modeled-kitchen.md#render), then run all six takes.

```sh
uv run scripts/fetch_render.py
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for robot in panda tiago; do
  uv run python -m scripts.bake_kitchen --robot "$robot" --kitchen modeled
  for task in pick pour stack; do
    uv run scripts/showcase.py --robot "$robot" --task "$task" \
      --kitchen modeled --hd --backend cpu --particles 5000 --output "out/$robot/$task"
  done
done
```

Omit `--kitchen modeled` from both commands for `real`.
Only `pour` uses `--particles` and `--backend` (`auto`, `cpu`, `cuda`)
with 80 mL. `--video-ticks 40` captures 25 fps. Choose `--camera external`
(action), `wide` or `kitchen`. Omitting `--hd` restores 640 × 480 at the
same vertical angle.

For a [Cycles still](replay.md) at the first tilt, convert ticks to sample rows.

```sh
run=out/panda/pour
sample=$(uv run python -c 'import json, sys
print(round(json.load(open(sys.argv[1]))["stage_ticks"]["tilt_85"]/40))' "$run/result.json")
uv run scripts/replay.py --cycles "$run" --camera external \
  --start "$sample" --stop "$((sample + 1))" --samples 32
```

## Geometry diagnostics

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
