# Record and inspect a trial

Record RGB-D observations, applied controls and verdicts to inspect an embodied AI operating system’s decisions or train policies.

After the [quick start](../README.md#quick-start), [fetch the other robots](setup.md#more-examples). Compare a TIAGo demonstration with a failed Panda lift.

```sh
uv run scripts/collect_data.py out/review --robot tiago --task replace --privileged
uv run scripts/collect_data.py out/review --robot panda --task lift_cup --control idle --seed 18
uv run scripts/view_data.py out/review
```

- Filter by task, robot, seed, source, verdict or failure. Step through frames or play at 0.25–4×. Hover for depth in metres. Missing images clear their tiles. Click plots or timeline markers to seek.
- Drag to orbit and scroll to zoom. Native samples show base and tool paths. Add `--privileged` when recording for [3D replay](replay.md). Inspect textures, liquids and deformable surfaces in the camera views.

View native episodes or directory trees without a GPU. Restart after adding episodes. `--no-browser` prints the URL. `--port 8000` fixes the port.

## Record an OS client

```sh
uv run python -m embodiedosworld.server episodes/changes.json out/trial --record-fps 10
```

Run your [client](interface.md) in another terminal, for example `uv run scripts/client.py`. Inspect `out/trial/recording/`. Recording can exceed the wire frame rate while reusing matching images and respecting faults. Prefer lockstep. Check realtime overruns, especially with segmentation or high rates.

For human control, add `--source teleop` to a long lockstep trial. Run this client instead.

```sh
uv run --with pygame-ce scripts/teleop.py
```

| Motion | Keyboard | `--gamepad` (mapping varies) |
| --- | --- | --- |
| Jog tool along base X/Y/Z, orientation fixed | W/S, A/D, R/F | Axes 1/0, buttons 5/4 for Z |
| Open/close | O/C | Buttons 0/1 |
| Drive/steer | Arrows | Axes 3/2 |

Stop before jogging the arm. The client displays cameras and acknowledges events. Closing early aborts the stream.

## Scripted demonstrations

The [39 reference cases](known-answers.md) and [negative controls](../scripts/check_tasks.py) use 1 ms checks. Scripts can read settled poses and exceed public TCP speed limits. Score policies separately.

To change fixtures without changing objects, fetch the [modeled kitchen](modeled-kitchen.md). Both collector and server accept `--kitchen modeled`.

```sh
uv run scripts/collect_data.py out/example --kitchen modeled --task lift_cup --privileged
uv run scripts/view_data.py out/example
```

The episode sets the default kitchen. Seeds advance from `--seed`. Bottle jitter remains 5 mm. Without randomization, `--jitter-mm` (0–5) also offsets the cup (`lift_cup`, `in_bowl`) or mug (`move_mug`) before settling.

## Setup

For textured cases run `uv run scripts/fetch_kitchen.py --real` first. Headless NVIDIA settings are `MUJOCO_GL=egl`, `EGL_PLATFORM=surfaceless` and `EOW_RENDERER=classic`.

Install LeRobot in a dedicated Python 3.12 project environment with CUDA-compatible PyTorch. Run Python directly afterward so project sync cannot remove extras.

```sh
uv pip install 'lerobot[training]==0.7.1' 'torch==2.13.0' 'torchvision==0.28.0' 'datasets==4.8.4' 'pyarrow==23.0.1' 'pandas==2.3.3' 'dill==0.3.8' 'multiprocess==0.70.16' 'av==15.1.0'
```

## Train and evaluate randomized lifts

Collect Panda `lift_cup` attempts with kitchen textures in fresh directories. `--check-only` skips rendering and recording.

```sh
mkdir -p out
.venv/bin/python scripts/collect_data.py out/lifts --seed 10000 --count 200 --randomize all --fps 30 --camera-width 128 >out/lifts.jsonl
.venv/bin/python scripts/view_data.py out/lifts
```

Count successes in the JSON lines. Continue with fresh seeds and logs until 200 succeed. Keep failures, export successes and inspect the official reader’s contact sheet.

```sh
.venv/bin/python scripts/export_data.py out/lifts --output out/lifts-v3 --success-only --verify --preview out/lifts.png
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

Preselect the checkpoint and splits. Evaluation rejects training seeds and reuses kitchen, camera width and rate. Retain every attempt, including reference failures.

```sh
.venv/bin/python scripts/evaluate_act.py out/act/checkpoints/last/pretrained_model out/lifts-v3 out/in-range --seed 20000 --count 50 --randomize all --record
.venv/bin/python scripts/evaluate_act.py out/act/checkpoints/last/pretrained_model out/lifts-v3 out/outside --seed 30000 --count 50 --randomize all --outer-mm 100 --record
```

Inspect per-seed decisions and verdicts. `summary.json` reports model digest, failures and a two-sided 95% Wilson interval. Omit `--record` to skip recordings. Use `--privileged` for replay or `--device cpu` for CPU inference. See [training and scoring](training.md).

### Panda lift randomization

Collection and evaluation accept `--randomize all` or independent factors such as `--randomize position yaw cameras`. Omit `--randomize` for the legacy scene. Classic RGB-D uses 4:3 images (`--camera-width` 8–640, multiples of 8, default 640).

| Factor | Uniform draws |
| --- | --- |
| `position` | ±80 mm per axis around (0.46, 0) m. Set `--xy-mm` up to 100. Other objects move to the periphery. |
| `yaw` | ±180° (`--yaw-deg`) around the nearly circular cup |
| `distractors` | Independent 50% presence for mug, bowl and two blocks |
| `lighting` | Intensity 0.7–1.3 and independent RGB gains 0.8–1.2 for diffuse, specular and diffuse headlight |
| `cameras` | Per mount and axis ±4 mm (`--camera-mm`), local XYZ ±2° (`--camera-deg`). Calibration follows pose. |
| `texture` | Oak, planks, tile or marble |

With `position`, `--outer-mm 100` samples uniformly by area between the training square and a square of half-width 100 mm. Other distributions stay fixed. See `config.domain` for draws and `config.settled` for poses.

## Native format and privacy

**Keep trials (including `truth.npz`), metadata and export sidecars private.** They reveal future events and scoring.

| `recording.v1` file | Contents |
| --- | --- |
| `episode.json` | Written last. Source, robot, task, seed, camera/joint order, rate, frame count, config and SHA-256, events, revisions, acknowledgments and verdict |
| `samples.npz` | Ticks, joint positions/velocities, gripper, odometry, world poses, controls, goals, instructions, revisions and checker progress |
| `frames/000000.npz`, … | Per camera `_rgb` (uint8 HWC), `_depth` (float32 axial metres), `_valid`, `_K`, `_T_world_camera`. Invalid images contain zeros. |
| `privileged/` | Optional glTF, poses, liquid surfaces and object ID/type masks. Never exported. |

Set integer `--fps` or `--record-fps` (1–1000). [Sampling](../src/embodiedosworld/collection.py) rounds to the nearest tick, ties up, excluding the deadline. At 30 Hz, 2.6 seconds yield 78 frames (ticks 0, 33, 67, …, 2567). Observations follow events. Labels capture applied controls after interpolation, before integration.

World poses use metres and WXYZ quaternions. Angles use radians. Odometry reports reset-relative XY and yaw. `ctrl` stores actuator setpoints, `joint_target` the endpoint. `tcp_valid` identifies Cartesian goals. Labels default to open width until `gripper_valid`. `gripper_force` is newtons per jaw. `progress` averages active predicates (NaN if none).

## Export formats

Group by robot, joint order, rate, cameras and resolution. Select `--success-only`, `--failure-only` or all by default. `--verify` checks reader output, metadata and exact sample bytes in `originals/NNNNNN/{metadata.json,samples.npz}`.

| LeRobot v3 feature | Policy input or target |
| --- | --- |
| `observation.state` | Measured joint radians then gripper width (m) |
| `observation.images.external`, `observation.images.wrist` | RGB, here 128 × 96 |
| `action` | Absolute joint servo targets, width target, forward m/s and yaw rad/s (both zero on fixed bases) |
| `task` | Active instructions separated by newlines. ACT ignores text. |

LeRobot uses float32 vectors and lossy H.264 (YUV420p, CRF 18, GOP 12). Keep native files for exact pixels. `--width` resizes RGB only. Scale intrinsics when pairing with native depth, validity and calibration in `originals/NNNNNN/depth/`.

robomimic and TFDS preserve RGB, depth, state and action precision. Isolate TFDS.

```sh
uv pip install h5py
uv pip install --no-deps robomimic==0.3.0
.venv/bin/python scripts/export_data.py out/lifts --format robomimic --output out/hdf5 --verify
uv run --no-project --python 3.12 --with tensorflow==2.22.0 --with tensorflow-datasets==4.9.10 scripts/export_data.py out/lifts --format rlds --output out/rlds --verify
```

- Open `out/hdf5/demo.hdf5` with `SequenceDataset`, `actions`, `dones` and `load_next_obs=False`.
- Open `out/rlds/embodied_os_world/1.0.0` with `tfds.builder_from_directory`. Mask the final action at time-limit truncation (`is_last=true`, `is_terminal=false`).

Neither format guarantees LIBERO action or simulator conventions.
