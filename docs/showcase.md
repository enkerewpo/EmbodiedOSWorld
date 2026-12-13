# Kitchen demonstrations

Each robot has three independent takes. Each take starts from a fresh
simulation. The script reads the initial vessel
positions and uses the SDK's Cartesian arm controller and gripper. MuJoCo
contacts carry and release the objects. The scripts assume the provided
layout and home poses. They use simulator state and do not measure policy
performance from camera input.

| Filament video | Kitchen | Lift | Pour | Stack |
| --- | --- | --- | --- | --- |
| [Panda](media/panda.mp4) | [Room](media/panda-kitchen.jpg) | [Mug](media/panda-pick.jpg) | [Glass](media/panda-pour.jpg) | [Cups](media/panda-stack.jpg) |
| [TIAGo](media/tiago.mp4) | [Room](media/tiago-kitchen.jpg) | [Mug](media/tiago-pick.jpg) | [Glass](media/tiago-pour.jpg) | [Cups](media/tiago-stack.jpg) |

The 1280 × 720 stills and videos use the [modeled kitchen](modeled-kitchen.md)
and the Filament quality preset.
The room views, action stills and videos share the same daylight settings,
baked indirect lighting, appliance reflections and refraction pass.
Both pours started with 80 mL in 5,000 particles. The checker measured
80 mL in Panda’s bowl and 79.984 mL in TIAGo’s, with 0.016 mL spilled.
The recordings used CPU liquid simulation and software Vulkan. Playback
is at simulated speed and does not measure renderer throughput.

## Record and replay

Fetch the assets once, then use a fresh output directory for each take.
The following recipe uses [Filament Vulkan](rendering.md) and a local lighting bake.

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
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

Omit `--kitchen modeled` from both commands to use the default `real` room.
Both use the textured task vessels. The chosen kitchen is recorded in
`result.json`.

Use `--backend cuda` for CUDA liquid simulation. The solver defaults to `auto`.
Only `pour` uses the solver and `--particles`. The initial volume is 80 mL.
The `external` camera frames the action by default. Use `--camera wide`
for the original external view or `--camera kitchen` for a room view.
`--video-ticks 40` gives 25 frames per simulated second at 1 kHz.
The HD observer uses the same scene and vertical field of view as sensor
RGB, with a wider horizontal field of view. Omit `--hd` for 640 × 480.
The camera choice does not change the trajectory.

The recorder writes `observer.mp4`, `result.json` and the
[replay files](replay.md). For example, to render a Cycles still near
the first tilt, convert its tick to the nearest saved sample index.

```sh
run=out/panda/pour
sample=$(uv run python -c 'import json, sys
print(round(json.load(open(sys.argv[1]))["stage_ticks"]["tilt_85"]/40))' "$run/result.json")
uv run scripts/replay.py --cycles "$run" --camera external \
  --start "$sample" --stop "$((sample + 1))" --samples 32
```

## What passes

After 250 ms of settling, `run(sim, task, recorder=None, video_ticks=40)`
adds and acknowledges one task at tick zero. The episode `Checker` evaluates
the BDDL predicates every millisecond. Every final goal must hold throughout
the last 200 ticks. The command exits with status 1 on a failed verdict.

| Take | Required final state |
| --- | --- |
| [pick](../tasks/showcase_pick.bddl) | Both fingers grasp the upright mug, with at least 60 mm clearance above the table. |
| [pour](../tasks/showcase_pour.bddl) | The raised glass stays grasped. The upright, released bowl rests on the table and contains at least 80% of the water. |
| [stack](../tasks/showcase_stack.bddl) | The released, upright upper cup rests on the released, upright lower cup, which rests on the table. Support checks include contact and relative velocity. |

The hands close across world X, away from the mug handle. Panda pours
toward positive Y. TIAGo turns the wrist before grasping and approaches the
opposite side of the bowl to stay within its joint limits. Its pour camera
looks from positive Y for a clear view past the wrist. Both tilt to 85°
and then 113°. For stacking, the gripper releases `cup` just above the
82 mm rim of `cup2`, then retracts.

## Geometry diagnostics

The Panda pad visual mesh extends 0.084 mm beyond its collision boxes.
The PAL pad extends to 218.75 mm along the finger and is 50 mm wide.
The collision pad covers this extent, and the two robots use a 0.2 mm
box contact margin to accommodate soft contact compression. The glass wall
panels have an additional 0.45 mm contact margin. This engages the pads
early during closure, without moving the liquid boundary or the glass foot.

The following fields supplement the task verdict. All distances are in mm.

| Field | Measurement |
| --- | --- |
| `max_finger_overlap_mm` | Largest negative contact distance in magnitude between a finger and the manipulated object over all ticks, zero if none. |
| `min_glass_clearance_mm` | Minimum lower bound on visual separation over all pour ticks where the visible finger and glass height intervals overlap. |
| `min_frame_clearance_mm` | Same bound over sampled frames. |
| `stage_ticks`, `end_tick` | Tick indices for grasp, lift, any subsequent actions and completion. |
| `volumes_ml` | Water distribution at the end of the pour in mL. |

The clearance check encloses the visible glass in a cylinder using its mesh
radius and height. It clips the finger triangles to that height interval,
including intersections at the rim and bottom. It then projects them onto
the closing axis perpendicular to the glass axis. A positive bound certifies
separation. A negative bound calls for inspection because the cylinder also
encloses empty space around a tapered glass. Projecting the entire PAL shank
would count geometry above the rim. This diagnostic is independent of the
BDDL score.
