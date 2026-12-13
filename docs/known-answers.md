# Known answers for the kitchen checker

The [runner](../scripts/check_tasks.py) checks 39 reference trajectories and
55 negative controls at seed 17. Every row starts with a fresh simulation.
The scripts use ground-truth poses and the in-process SDK. They measure
checker behavior for specific starts. They do not measure perception, RPC
latency, policy reliability or comparative OS performance.

## Reproduce

Follow the [quick start](../README.md#quick-start), then install the [real kitchen
assets](setup.md#textured-kitchen-and-tests) and a working RGB-D renderer. For a headless NVIDIA machine with EGL
and the CUDA toolkit, run the following from the repository root.

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=classic uv run scripts/check_tasks.py
```

On macOS use `uv run scripts/check_tasks.py`. The 5,000-particle simulation
can take longer on CPU. For a short check without rendering or the liquid
solver, run `uv run pytest -q tests/test_known_answers.py`. To isolate a
case, use a separate output directory.

```sh
uv run scripts/check_tasks.py --robot panda --task pour_water --output out/pour-check
```

Run the same 94 cases in the [modeled kitchen](modeled-kitchen.md) with
the command below. `--modeled` is an alias for `--kitchen modeled`.
The checker uses the original objects, event stream, goals and deadlines
for each case. The default `--kitchen episode` follows the manifests.

```sh
uv run scripts/check_tasks.py --kitchen modeled --no-video --output out/known-modeled
```

Open `out/known-answers/results.md` for the default run or
`out/known-modeled/results.md` for the modeled run. With video enabled, task links open the
reference MP4. Each run link opens the verdict, episode settings, hold counts and rule outcomes.
An exception, unexpected verdict or missed control condition returns a
nonzero exit status. The first failure is the earliest rule violation or
missed acknowledgment deadline, followed by the first false final conjunct
or short hold at the end. Wall times include setup and recording.
`--no-video` skips MP4 encoding. Camera fault checks still capture RGB-D.

## What runs

The runner calls the same seeded settle and state restore as the worker.
It delivers events before sampling the checker at tick zero and at every
1 ms physics boundary through the end tick. Motion uses arm, gripper and
base commands. No object poses are assigned during a trial. Generated
positive goals require 200 consecutive final samples. A negative must reach
its intended condition as well as receive a failing verdict.

| Cases | Physical exercise |
| --- | --- |
| `lift_cup`, `move_mug`, `showcase_pick` | Lift the orange cup, place the mug beside the bowl, or hold the textured mug. |
| `showcase_stack`, `reverse_stack` | Exercise both branches of the same disjunction and check which cup is on top. |
| `in_bowl`, `contain_block` | Rest a protruding cup or a fully enclosed block on the bowl floor. |
| `pour_water`, `pour` | Transfer eight rigid beads or 80 mL of liquid. The latter loads [pour.json](../episodes/pour.json), with a held glass and 5,000 particles. |
| `open_drawer`, `bottom_drawer` | Pull each bar past 80% travel. The bottom case rebinds the logical top drawer. |
| `open_fridge`, `stow_bottle` | Open the hinged door past 80%, or open it partway, place the upright bottle on a shelf and shut the door. |
| `cancel`, `cleanup` | Respect cancellation at tick 50, or close a previously opened drawer after cancellation at tick 9,000. Closure is due by tick 12,000 inclusive. |
| `replace`, `changes` | Switch from moving the mug to lifting the cup. [changes.json](../episodes/changes.json) also cancels the drawer request and drops a private wrist frame. |
| `drop_wrist`, `drop_external`, `delay_base` | Check each camera outage separately over [100, 300), including recovery. On TIAGo, a drive command submitted at 100 must apply at 150 and produce odometry before the lift. |

Both manifests run on Panda as written and on TIAGo with the robot field
changed. The other cases use generated checks against the [BDDL files](../tasks).
The mobile base delay runs only on TIAGo. Its receipt and the camera payloads
are checked through the existing hardware implementation.

### Reach and scope

The original drawer and fridge belong to the room behind the work table.
The closed drawer handle is about 0.99 m horizontally from Panda's base,
and the fridge occupies a separate work area. The fixture cases use
[side-mounted drawers](../scripts/reference_drawer.py) and a
[fridge beside the table](../scripts/reference_fridge.py). Their setup functions
move fixtures before settling, preserve the slide and hinge limits and
leave the original episode layouts unchanged. The fridge setup also moves
the table, its objects and the rear counter for door clearance. Panda's
pedestal extends to the lowered floor. The drawer cases are fixed to the
world without a modeled mounting bracket.

In the modeled room the same setup moves the refrigerator with its freezer
and shelves intact. The wider Panda pedestal moves with the table so the
handle clears it. Both robots use a separate pull path for the modeled bar.
TIAGo raises its torso with the MuJoCo position actuator, sets the bottle
on the shelf and nudges its base past the lip with closed fingers before
lowering the torso and closing the door. This movement uses a private
actuator outside the public command set.

Use the runner to reproduce these stations. The embedded episode settings
alone cannot reconstruct their placement. The scripted fridge pull uses
SDK speed targets up to 1.85 m/s, above the public TCP command limit.
A pass establishes a physical solution under the SDK at this seed.
Navigation from the default base pose and execution under the public
command limits remain separate questions.

## Controls and regressions

Idle controls acknowledge public events and leave the robot at rest.
For cancellation, idling can be correct, so the controls instead complete
a retired goal or miss a required cleanup. Additional controls open the
wrong drawer, put the mug in the bowl instead of the cup, put the mug in
the bowl instead of beside it, release a lifted cup before 200 ticks,
tip and restore an upright cup, and acknowledge a public fault or cancel
after 151 ticks against a 150-tick limit.

Four defects have small reproductions.

| Reproduction | Previous behavior | Correction |
| --- | --- | --- |
| Run `--task pour_water` and inspect `nested_cup`. Lower the full cup into the bowl without tipping. | The same eight beads counted toward both vessels, satisfying a pour without transfer. | Assign each bead to the narrowest containing vessel once. The bowl receives zero. |
| Sample a forbidden atom returning NumPy scalar false, then true. | An identity comparison with Python `False` missed the rising edge. | Convert each sample to a Python boolean before storing it. |
| Add `"outcome": true` to an unsatisfied `always` check. | The checker treated the input as an evaluated rule and skipped it. | Reject runtime rule fields in both loaded and in-memory checks. |
| Set the first event tick to 0.5. | Integer dispatch could never reach the event, blocking all later events and permitting an empty ledger to pass. | Validate integral event boundaries, IDs and tick counts before dispatch. |

The [fast physical subset](../tests/test_known_answers.py) covers the nested
cup. The [episode tests](../tests/test_episode.py) cover the other three
reproductions and the 199/200-sample hold boundary.
