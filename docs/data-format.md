# Data format and export

[Collect data](data.md) explains how to make a recording. This page describes the files and how to convert them.

## Files in a recording

| `recording.v1` file | Contents |
| --- | --- |
| `episode.json` | Written last. Source, robot, task, seed, camera/joint order, rate, frame count, config and SHA-256, events, revisions, acknowledgments and verdict |
| `samples.npz` | Ticks, joint positions/velocities, gripper, odometry, world poses, controls, goals, instructions, revisions and checker progress |
| `frames/000000.npz`, … | Per camera `_rgb` (uint8 HWC), `_depth` (float32 axial meters), `_valid`, `_K`, `_T_world_camera`. Invalid images contain zeros. |
| `privileged/` | Optional glTF, poses, liquid surfaces and object ID/type masks. Never exported. |

Set integer `--fps` or `--record-fps` (1–1000). [Sampling](../src/embodiedosworld/episodes/collection.py) rounds to the nearest tick, ties up, excluding the deadline. At 30 Hz, 2.6 seconds yield 78 frames (ticks 0, 33, 67, …, 2567). Observations follow events. Labels capture applied controls after interpolation, before integration.

World poses use meters and WXYZ quaternions. Angles use radians. Odometry reports reset-relative XY and yaw. `ctrl` stores actuator setpoints, `joint_target` the endpoint. `tcp_valid` identifies Cartesian goals. Labels default to open width until `gripper_valid`. `gripper_force` is newtons per jaw. `progress` averages active predicates (NaN if none).

## Convert to other formats

The exporter writes LeRobot v3, robomimic HDF5 and RLDS/TFDS.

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
.venv/bin/python scripts/export_data.py out/lifts --format robomimic \
  --output out/hdf5 --verify
uv run --no-project --python 3.12 --with tensorflow==2.22.0 \
  --with tensorflow-datasets==4.9.10 scripts/export_data.py out/lifts \
  --format rlds --output out/rlds --verify
```

- Open `out/hdf5/demo.hdf5` with `SequenceDataset`, `actions`, `dones` and `load_next_obs=False`.
- Open `out/rlds/embodied_os_world/1.0.0` with `tfds.builder_from_directory`. Mask the final action at time-limit truncation (`is_last=true`, `is_terminal=false`).

Neither format guarantees LIBERO action or simulator conventions.
