# Name inventory

The last section lists the names added for rendering, the full kitchen, liquid and showcases.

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

## Rendering, kitchen, liquid and showcase

No new RPC, Protobuf message, field, service, enum, package or wire version.
The generated bindings are unchanged. Existing bead configurations remain
available for reproducing historical trials.

| Area | Added names or values |
| --- | --- |
| SDK and episodes | `Simulation(..., liquid=...)`, `Simulation.liquid`, `Simulation.on_step` (no-argument callback after each integrated tick, before final forward kinematics), `kitchen="real"` in `Simulation` and `scene.build`, episode keys `kitchen`, `liquid` with `source`, `particles`, `volume_ml`, `backend` (`auto`, `cpu`, `cuda`), `episodes/pour.json` |
| [Fluid](liquid.md) | `embodiedosworld.liquid.Liquid`, `surface`, `Liquid.model`, `data`, `particles`, `volume_ml`, `source`, `backend`, `spacing`, `positions`, `wrenches`, `counts()`, `volumes()`, `mesh()`, `reset()`, `step()`, `close()`, bins `flight` and `spilled`, compiler variable `CXX` |
| Checker | `Predicates.liquid`, `Predicates.volume_ml(container)`, `spilled water`, `volume_at_least container mL`, optional verdict `volumes_ml`. Existing `filled` and `no_spill` now read PBF state when enabled. |
| [Kitchen](kitchen-assets.md) | `kitchen.add_real`, `scripts/fetch_kitchen.py --real`, `fetch_real()`, `scripts/kitchen_assets.json`, `glass`, `cup2`, `bottle2`, `stove`, `microwave`, `freezer`, `stove_door`, `microwave_door`, `sink_spout`, `glass_inside`, `cup_inside`, `cup2_inside`, `mug_inside`, `bowl_inside`, `stove_inside`, `microwave_inside` |
| [Rendering and replay](rendering.md) | `EOW_RENDERER` (`auto`, `classic`, `filament`), `EOW_BLENDER_PYTHON`, `scripts/replay.py --cycles`, `--size WIDTH HEIGHT`, `--camera wrist`, `Exporter.record(..., liquid=...)`, pose key `wrist`, `liquid/<tick>.npz` with `vertices`, `faces`, optional `normals`, `volumes.json` with `tick`, `volumes_ml` |
| [Demos](showcase.md) | `scripts/demo.py --pour` defaults to PBF, explicit `--radius` retains legacy beads. `record.ShowcaseRecorder(sim, output, camera, video_ticks)` with `sample`, `finish`, `scripts/showcase.py`, `main()`, `run(sim, task, recorder, video_ticks)`, `--robot`, `--task pick\|pour\|stack`, `--camera` including `wide`, `--output`, `--video-ticks`, `--particles`, `--backend`. BDDL problems `showcase_pick`, `showcase_pour`, `showcase_stack`. Extra verdict keys `stage_ticks` (markers `grasp`, `lift`, `above_bowl`, `tilt_85`, `tilt_113`, `release`), `end_tick`, `min_glass_clearance_mm`, `min_frame_clearance_mm`, `max_finger_overlap_mm`. |
| Performance | `scripts/bench_kitchen.py`, `--robot`, `--steps`, `--frames`, `--backend`, output `robot`, `mujoco`, `frames`, `steps`, `scene_load_s`, `meshes`, `geoms`, `max_depth_error_m`, `rgb_backend`, `rgb_fps`, `depth_fps`, `liquid`, `particles`, `backend`, `steps_s`, `volumes_ml`, `step_mesh_rgb_fps` |
