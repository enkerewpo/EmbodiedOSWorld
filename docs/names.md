# B2 name inventory

The wire schema and trial files are the integration boundary. Python simulator
and evaluator symbols below are listed separately for review.

## Packages and Python symbols

| Module in `embodiedosworld` | Names |
| --- | --- |
| `robots` | `Robot`, `ROBOTS` |
| `tools` | `BASE_JOINTS`, `install`, `initialize` |
| `scene` | `build`, `particle_counts` |
| `kitchen` | `add` |
| `camera` | `Camera` with `K`, `distortion`, `T_world_camera`, `T_base_camera`, `capture`, `render`. Also `point_cloud` |
| `sdk` | `Simulation` with `step`, `close`, `arm`, `gripper`, `base`, `camera`, `wrist`, `model`, `data`, `robot` |
| `sdk` | `Arm.get_joint_positions`, `get_tcp_pose`, `move_joints`, `move_tcp` |
| `sdk` | `Gripper.get_width`, `max_width`, `set_width`, `open`, `close` |
| `sdk` | `Base.set_velocity`, `stop`, `get_odometry`, `reset_odometry`, `max_linear`, `max_angular` |
| `predicates` | `load_task`, callable `Task` with `checks` and `get_predicate_class`, `Predicates.test` |
| `episode` | `load_episode`, `Checker.event`, `ack`, `sample`, `verdict` |
| `hardware` | `PROTOCOL`, `Hardware.sensors`, `submit`, `apply` |
| `record` | `integration`, `settle`, `Recorder.log`, `sample`, `finish` |
| `export` | `Exporter.record`, `close` |
| `server` | `World.Run`, `serve`, `main` |
| `world_pb2`, `world_pb2_grpc` | Generated messages, `WorldStub`, `WorldServicer`, `add_WorldServicer_to_server`, `World` |

The package and distribution are `embodiedosworld`. The project name is
EmbodiedOSWorld. Environment variables are `EMBODIEDOSWORLD_ASSETS` for
Menagerie and `EMBODIEDOSWORLD_KITCHEN` for the kitchen subset.

## Wire names

The Protobuf package is `embodiedosworld.v1`. The sole RPC is
`/embodiedosworld.v1.World/Run`, from a stream of `Input` to a stream of
`Output`. The [schema](../src/embodiedosworld/world.proto) defines all fields.

| Purpose | Messages |
| --- | --- |
| Envelopes and handshake | `Input`, `Output`, `Header`, `Hello`, `Ready` |
| Profile | `RobotProfile`, `Joint`, `Calibration` |
| Sensors | `SensorFrame`, `Image`, `Odometry`, `Pose` |
| Control | `Command`, `JointTarget`, `TcpTarget`, `Gripper`, `Twist`, `Receipt` |
| Tasks | `TaskEvent`, `Ack`, `TaskStatus` |

Operations are `add`, `replace`, `cancel`, `fault`. Fault modes are
`drop_frames` and `delay`. See [protocol semantics](interface.md) for
`sensor_only`, states and revision rules.

## CLI and formats

Run the Python entries with `uv run` in a checkout.

| Entry point | Options or arguments |
| --- | --- |
| `scripts/fetch_assets.py`, `scripts/fetch_kitchen.py`, `scripts/calibrate.py` | No arguments |
| `scripts/demo.py` | `--robot`, `--pour`, `--cloth`, `--particles`, `--radius` |
| `scripts/bench.py` | `--steps`, `--frames`, `--robot`, `--particles`, `--radius` |
| `scripts/profile_particles.py` | `--steps` |
| `python -m embodiedosworld.server` | `episode output [--port PORT] [--clock lockstep\|realtime]` |
| `scripts/client.py` | `--address`, `--noop` |
| `blender --background --factory-startup --python-exit-code 1 --python scripts/replay.py --` | `directory`, `--camera`, `--start`, `--stop`, `--stride`, `--samples` |

- [Robot names](robots.md) are `panda`, `ur5e`, `gen3`, `xarm7`, `piper`, `tiago`.
  Cameras are `external`, `wrist` and the private `kitchen`. Home calibration
  files use JSON-compatible YAML. Demos write PNGs.
- [Kitchen](kitchen.md) entities include `table`, `floor`, `cup`, `mug`,
  `bowl`, `block0`, `block1`, `bottle`, `towel`, `dropN`, `fridge`,
  `fridge_door`, `cabinet`, `cabinet_left`, `cabinet_right`, `drawer_top`,
  `drawer_bottom`, `counter`, `sink` and the documented `*_inside` sites.
  The optional tabletop flex is `cloth`. Planar joints are `base_x`, `base_y`,
  `base_yaw`.
- [BDDL problems](tasks.md) in the `kitchen` domain are `lift_cup`, `move_mug`,
  `open_drawer`, `stow_bottle` and `pour_water`. Grounded predicates are
  `ontop`, `inside`, `nextto`, `open`, `closed`, `grasped`, `released`,
  `upright`, `filled`, `touching`, `lifted`, `no_spill`.
- [Episode and evidence](interface.md) use `episode.v1` JSON, `verdict.v1`
  JSON, `manifest.json`, `start.npy`, `events.jsonl`, `commands.jsonl`,
  `sensors.jsonl`, `truth.npz`, `result.json`, `observer.mp4`,
  `scene.gltf`, `scene.bin`, `poses.jsonl.gz` and optional replay PNGs.
