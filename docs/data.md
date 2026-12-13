# Record, inspect and train

The operator can record demonstrations and benchmark attempts without changing the
OS client. The native recording keeps metric depth, precise controls and scoring
evidence. Export LeRobot v3 for training. Keep the original if you need to recover
the exact camera pixels or inspect a failure.

## Setup

Follow the [quick start](../README.md#quick-start) and use Python 3.12. The examples
use the classic RGB-D renderer. On a headless NVIDIA machine set
`MUJOCO_GL=egl`, `EGL_PLATFORM=surfaceless` and `EOW_RENDERER=classic`. Use the
platform's CUDA build of PyTorch.

The simulator and local viewer need only the project dependencies. Add the optional
training packages to a dedicated environment. Here the current project environment
serves that purpose. Run its Python directly afterwards so a project sync does not
remove optional packages.

```sh
uv pip install 'lerobot[training]==0.7.1' 'torch==2.13.0' 'torchvision==0.28.0' 'datasets==4.8.4' 'pyarrow==23.0.1' 'pandas==2.3.3' 'dill==0.3.8' 'multiprocess==0.70.16' 'av==15.1.0'
```

## Train and evaluate randomized lifts

Fetch the kitchen textures with `uv run scripts/fetch_kitchen.py --real` before
installing training extras. Use new output directories. The collector saves
every attempt. Count the successful verdicts before export. If necessary,
continue with fresh seeds until you have 200 successes. Use `--success-only`
so a failed lift can never enter this training set. The exporter verifies the
official reader and writes a contact sheet.

```sh
mkdir -p out
.venv/bin/python scripts/collect_data.py out/lifts --seed 10000 --count 200 --randomize all --fps 30 --camera-width 128 >out/lifts.jsonl
.venv/bin/python scripts/export_data.py out/lifts --output out/lifts-v3 --success-only --verify --preview out/lifts.png
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
.venv/bin/python scripts/evaluate_act.py out/act/checkpoints/last/pretrained_model out/lifts-v3 out/in-range --seed 20000 --count 50 --randomize all --record
.venv/bin/python scripts/evaluate_act.py out/act/checkpoints/last/pretrained_model out/lifts-v3 out/outside --seed 30000 --count 50 --randomize all --outer-mm 100 --record
```

Each evaluation rejects overlapping training seeds. Fix the checkpoint and
splits in advance and keep all test attempts, including any that defeat the
reference. Each `summary.json` includes a two-sided 95% Wilson interval,
failure counts and the model digest. Each seed has its own decisions and
checker verdict. Omit `--record` to skip saving viewable policy episodes,
or add `--privileged` for 3D replay. Use `--device cpu` for CPU inference.

The wrapper invokes the installed `lerobot.scripts.lerobot_train` with Hub
uploads and tracking disabled. `duration.json` includes startup and checkpoint
time. See [training](training.md) for multi-node SmolVLA.

For the optional policies install the `diffusion` or `smolvla` extra of the same
LeRobot release. Use `--policy diffusion --steps 2000` or
`--policy smolvla --base PATH --batch-size 2 --steps 500`. For SmolVLA,
use a local copy of `lerobot/smolvla_base` with both `input_features` and
`output_features` set to `{}` in its config. This lets the trainer infer
the two camera keys and state/action sizes from the dataset. Keep the policy
weights and processors intact. The full checkpoint supplies the vision and
language weights. Its SmolVLM2 processor and tokenizer must also be available.
The same evaluator loads the policy type from the saved config.

## Panda lift randomization

Use the same options for `collect_data.py` and `evaluate_act.py`. Omit
`--randomize` to retain the legacy scene. Select any subset, for example
`--randomize position yaw cameras`, or use `--randomize all`. Each factor has
an independent seed stream. Changing one leaves the other draws unchanged.

| Factor | Sampling and controls |
| --- | --- |
| `position` | Independent uniform offsets in ±80 mm on each axis about (0.46, 0) m. Set the half-width with `--xy-mm` (up to 100). The surrounding objects move to fixed peripheral stations to keep the cup workspace clear. |
| `yaw` | Uniform around the cup axis within ±`--yaw-deg` (default 180°). The nearly circular cup makes yaw a weak visual cue. |
| `distractors` | Independent 50% presence for the mug, bowl and each of two blocks. Absent bodies are removed before compilation. The bottle remains with its usual jitter. |
| `lighting` | Multiply diffuse and specular lights and the diffuse headlight by a uniform intensity from 0.7 to 1.3 and independent RGB gains from 0.8 to 1.2. |
| `cameras` | Each camera samples independent mount translations per axis within ±`--camera-mm` (4 mm) and local XYZ Euler offsets within ±`--camera-deg` (2°). Calibration follows the actual pose. |
| `texture` | Uniform choice of oak, planks, tile and marble from the kitchen assets. |

With `position`, `--outer-mm 100` samples uniformly by area in the square
band where 80 mm < max(|Δx|, |Δy|) ≤ 100 mm. All other factors retain their
training distributions. The inner bound is `--xy-mm`. For a fast scripted
check, add `--check-only` to collection. It prints JSON lines without writing
frames. The reference first aligns above the settled cup, then descends,
closes and lifts. Only the scripted controller can read the settled pose.

The operator records factor names and draws in `episode.json` under
`config.domain`, and the settled free-joint poses in `config.settled`.
The export retains these in `originals/*/metadata.json` outside the policy
features. Randomized runs use MuJoCo classic RGB-D. `--camera-width` renders
directly at 4:3 (a multiple of 8 from 8 to 640), and evaluation reads that
width from the training metadata. Without this option the usual width is
640. Legacy `--jitter-mm` cannot be combined with `--randomize`.

## View recordings on a laptop

```sh
.venv/bin/python scripts/view_data.py out/lifts
```

Pass a single episode directory or a tree of recordings. The browser opens on
loopback. Use `--no-browser` to print the URL or `--port 8000` for a fixed port.
Restart the viewer after adding episodes. No GPU or external web service is needed.

- Filter by task, robot, seed, verdict, source and failure category. Each selected
  sample contains both RGB and depth for every camera. Hover over depth for
  metres. Missing images clear their tiles.
- Drag the scrubber, step one frame or play at 0.25× to 4×. Select joint
  positions, velocities, gripper, actions or TCP targets. Click plots and
  event, acknowledgment, check or violation markers to seek. A marker selects
  the next available frame, clamped to the final sample.
- Drag the 3D view to orbit and scroll to zoom. TCP and base paths work from
  the native samples alone. Add `--privileged` **when recording** to replay
  the robot and objects with their recorded world poses. The viewer samples
  the rigid meshes in the existing [glTF replay](replay.md). Use the original
  camera views for textures, liquid and deformable surfaces.

The viewer reads native recordings. For the exported dataset, use the official
reader with `--verify --preview` during export or LeRobot's dataset visualizer.
The local viewer keeps the private checker timeline and glTF track together
without publishing a dataset.

## Choose a source

### Scripted demonstrations and negative controls

The collector and server use the episode's kitchen by default. Add
`--kitchen modeled` to either command to switch fixtures while keeping
the task objects. Fetch the [modeled kitchen assets](modeled-kitchen.md)
first. The evaluator follows the kitchen recorded in the training set.

```sh
uv run scripts/collect_data.py out/example --kitchen modeled --task lift_cup --privileged
uv run scripts/view_data.py out/example
```

```sh
uv run scripts/collect_data.py out/review --robot tiago --task replace --privileged
uv run scripts/collect_data.py out/review --robot panda --task lift_cup --control idle --seed 18
uv run scripts/view_data.py out/review
```

The collector reuses the [39 reference cases](known-answers.md), their fixture
setup, 1 ms checks and negative controls. Use `--help` for tasks and the
[case matrix](../scripts/check_tasks.py) for valid control names. The reference
scripts have simulator access. Some use speeds beyond public TCP limits. They
provide training demonstrations and checker controls, not public policy scores.
Use `uv run scripts/fetch_kitchen.py --real` for the textured cases. Liquid
runs can take longer on CPU.

Seeds start at `--seed` and advance by one. The usual 5 mm bottle jitter remains
active. Optional `--jitter-mm` in [0, 5] also displaces the cup for `lift_cup`
and `in_bowl`, or the mug for `move_mug`, before settling. The offset is logged
in the operator configuration. Without explicit domain options the rest of the room stays fixed. Keep failures for analysis. Export only homogeneous robot, joint
order, rate, camera and resolution groups.

### Existing OS trial

```sh
uv run python -m embodiedosworld.server episodes/changes.json out/trial --record-fps 10
```

Run the existing client in another terminal, for example `uv run scripts/client.py`.
The [wire protocol](interface.md) is unchanged. The worker writes
`out/trial/recording/` beside its usual private artifacts. The recorder can
capture more often than the wire camera cadence. Matching captures reuse the
sensor payload and faults are respected at all sample ticks. Recording costs
wall time, especially with segmentation or high frame rates. Use lockstep for
collection and check the overrun verdict for realtime trials.

### Keyboard or gamepad

Start a recording worker as above with `--source teleop` and use a lockstep
episode with enough time for a human operator. Start the controller in another
terminal.

```sh
uv run --with pygame-ce scripts/teleop.py
```

W/S, A/D and R/F jog the TCP along base X, Y and Z with fixed orientation.
O opens and C closes the gripper. The arrow keys drive and steer a mobile
base. With `--gamepad`, axes 1/0 jog X/Y, buttons 5/4 jog Z, buttons 0/1 open
and close, and axes 3/2 drive and steer. Controller mappings vary. Stop the
base before jogging the arm. The client acknowledges public events, displays
camera updates and issues ordinary device commands. Closing the window aborts
the stream. Let the trial finish to get a normal verdict.

## Native format and privacy

One `recording.v1` directory contains the following files.

| File | Contents |
| --- | --- |
| `episode.json` | Published last. Source, robot, task, seed, camera and joint order, frame count, rate, configuration with events and revisions, SHA-256 of canonical compact sorted JSON, checker verdict, acknowledgments and rule outcomes. |
| `samples.npz` | Tick, measured joint positions and velocities, gripper width, base odometry, base and TCP world poses, current instructions and revisions, checker progress, applied controls and goals. |
| `frames/000000.npz`, … | Zero-based samples. For each camera, `_rgb` uint8 HWC, `_depth` float32 axial metres, `_valid`, `_K` and `_T_world_camera`. Invalid pixels are zero placeholders. |
| `privileged/` | Optional glTF, pose stream, liquid surfaces and per-frame segmentation files. Each valid camera mask stores MuJoCo object ID and object type per pixel. Never exported. |

Use `--fps` for collection or `--record-fps` on the server. Any positive
integer rate up to 1000 Hz is valid. Sample i uses the nearest physical tick
to i × physics_hz / fps, with half-ticks rounded up and the deadline excluded.
At 30 Hz this gives 0, 33, 67, 100, …, 2567 over 2.6 seconds. The 78 frames
have a constant 30 Hz video timeline. The exact ticks remain in `samples.npz`.
Evaluation uses the same schedule for camera requests and actions. Observations reflect
the boundary after events. The action is read after device dispatch and
trajectory interpolation, just before integration. Thus a queued or rejected
command cannot become a training label merely because it was submitted.
The final boundary has a verdict and no outgoing action. Use the original
trial's command and event logs to inspect activity between recorded samples.

Angles use radians, translations use metres and quaternions are scalar first.
`odometry` is reset-relative XY and yaw. `tcp` and `base` are world XYZ and
WXYZ for replay. `ctrl` contains raw actuator setpoints. `joint_target` is the
planned endpoint. `tcp_valid` distinguishes a Cartesian goal from a joint move.
`gripper_force` is nominal newtons per jaw. Until the first gripper command,
`gripper_valid` is false and the action uses the open width. `progress` is the
fraction of true active conjuncts, or NaN when none are active.

Keep trial directories, native metadata and export sidecars private. They
contain future events, configuration and evaluation data. Existing trial files
such as `truth.npz` remain private even when the training recorder is disabled.
The default policy sees only the following features.

| LeRobot key | Values |
| --- | --- |
| `observation.state` | Measured arm positions in joint order, then measured gripper width |
| `observation.images.external`, `observation.images.wrist` | RGB video. The example renders directly at 128 × 96 |
| `action` | Absolute joint servo targets, width target, forward m/s and yaw rad/s. Fixed arms use zero speeds |
| `task` | Active instruction text, joined by newlines for simultaneous tasks. ACT ignores text |

For VLA fine-tuning use the matching embodiment and normalization statistics.
Preserve joint order, action units, rate and camera names. Map them explicitly
when using adapters built for other robots. TIAGo navigation policies may also
need odometry. Add that public signal deliberately when adapting the projection.

## Other exports and validation

Use `--success-only`, `--failure-only` or omit both to include every verdict.
Each exporter keeps `originals/NNNNNN/{metadata.json,samples.npz}`. The
verification path compares original array shapes, dtypes and bytes, including
NaN and signed zero. LeRobot uses float32 policy vectors and lossy H.264
YUV420p video with CRF 18 and GOP 12. Omit `--width` to keep the native pixel
dimensions. Depth, validity and calibration retain their native resolution
under `originals/NNNNNN/depth/`. Scale intrinsics before pairing them with
resized RGB. The contact sheet is decoded with `LeRobotDataset` and PyAV.

For HDF5 install `h5py` and the robomimic sequence reader in the training
environment. For TFDS use a separate environment to isolate TensorFlow.

```sh
uv pip install h5py
uv pip install --no-deps robomimic==0.3.0
.venv/bin/python scripts/export_data.py out/lifts --format robomimic --output out/hdf5 --verify
uv run --no-project --python 3.12 --with tensorflow==2.22.0 --with tensorflow-datasets==4.9.10 scripts/export_data.py out/lifts --format rlds --output out/rlds --verify
```

Read `out/hdf5/demo.hdf5` with `SequenceDataset`, selecting `actions`, `dones`
and `load_next_obs=False`. Read `out/rlds/embodied_os_world/1.0.0` with
`tfds.builder_from_directory`. These exports retain native RGB, depth, state
and action precision. RLDS marks the last row as a time-limit truncation
(`is_last=true`, `is_terminal=false`). Mask its action for RLDS training.
Neither export implies the action conventions or simulator state of LIBERO.

## Evaluation boundary

The included evaluator targets Panda `lift_cup`. It feeds both public RGB
views, joint positions and gripper width through the saved processors.
ACT executes 12 actions from each predicted 16-step chunk, then replans.
SmolVLA additionally receives the fixed task instruction. Stochastic inference
uses a per-episode Torch seed for reproducibility.
Panda has a fixed base, so the evaluator ignores the two base velocities.
It clips targets to profile limits and submits joint and 18 N gripper commands
to the same `Hardware.submit/apply` interface used by the server. It runs
in-process without gRPC transport. The policy has no access to object poses,
checker state, scripted commands or seed. The operator acknowledges events
and evaluates every physics tick. Success requires the original 200-sample
final hold. A terminal progress of 1 alone is insufficient.


For Panda lifts the checker records the first and last two-finger grasp,
longest simultaneous hold and first unintended contact at 1 kHz. On failure,
assign one category in priority order.

1. **Collision** if a moving robot link touched the environment outside the
   target cup. This uses an active contact constraint within 1 mm and excludes
   self-contact and the fixed base.
2. **Never grasped** if both fingers never touched the cup simultaneously.
3. **Dropped** if the grasp predicate was true earlier and false at the end.
   A momentary two-finger contact qualifies even without a completed lift.
4. **Missed hold** if still grasped but the final upright lift did not meet
   the 200-tick hold. Check final predicates to distinguish height and tilt
   from a short streak.

These labels diagnose the existing verdict. They do not add new success
conditions. Older failures without recorded history appear as `unclassified`.
