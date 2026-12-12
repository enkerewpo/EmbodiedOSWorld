# EmbodiedOSWorld

EmbodiedOSWorld gives embodied operating systems the same simulated robot,
household scene and changing instructions. Each system supplies its own
planner, skills and task manager. A MuJoCo worker sends calibrated sensor data,
accepts device commands and checks the consequences against private simulator
state. A completion claim by itself earns no credit.

The included kitchen episode replaces a mug request with a cup lift, cancels a
drawer request during the approach and drops a wrist-camera frame. The worker
checks every millisecond for spills, tipping and prohibited effects, including
effects that disappear before the final frame.

## Run the example

Install Git and [uv](https://docs.astral.sh/uv/). The recorder uses the
`imageio-ffmpeg` wheel and its bundled H.264 encoder.
On Linux with a working EGL driver and OpenGL runtime, set `MUJOCO_GL=egl`
before launching Python. Use a fresh output directory for each trial.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
uv run python -m embodiedosworld.server episodes/changes.json out/example
```

In another terminal, from the same checkout, run the fixed-layout Panda client.

```sh
uv run scripts/client.py
cat out/example/result.json
```

The server exits after one stream. Inspect `out/example/observer.mp4` for the
fixed view. Repeat with a different output directory and `--noop` on the client
for a negative control. For wall-clock pacing, add `--clock realtime` to the
server command. The default `lockstep` pauses at decision boundaries.

Run `uv run pytest -q` for physics, calibration, task, protocol and replay checks.
The integration test starts a local gRPC worker and runs the client as a
separate process. The test requires both base asset fetches and offscreen GL. Fetch the full kitchen below for all checks.

## Textured kitchen and water

For the full [RoboCasa365 kitchen](docs/kitchen-assets.md), fetch the additional
assets once. The controller and the original v1 gRPC schema stay the same.
The optional [liquid solver](docs/liquid.md) compiles at first use with a
C++17 compiler or CUDA toolkit. Linux uses [Filament Vulkan](docs/rendering.md)
for live RGB when available. macOS falls back to classic. Depth always uses
classic MuJoCo. Cycles replay needs Blender 4.x or a separate bpy interpreter.

```sh
uv run scripts/fetch_kitchen.py --real
uv run scripts/showcase.py --robot panda --task pour --particles 5000 --output out/pour-panda
uv run scripts/replay.py --cycles out/pour-panda --start 132 --stop 133 --samples 64
uv run scripts/bench_kitchen.py --robot panda
```

For a Mac CPU run start with `--particles 512 --backend cpu`. See
[showcase commands](docs/showcase.md) for both robots and the other tasks,
[rendering](docs/rendering.md) and [liquid](docs/liquid.md) for measurements and limitations, and
[the private episode](episodes/pour.json) to connect your own controller.
The example client is scripted for `episodes/changes.json` only.

## Measured on an NVIDIA GB10 (Linux aarch64)

Full kitchen scene, `EOW_RENDERER=filament`, `MUJOCO_GL=egl`, CUDA liquid, from `scripts/bench_kitchen.py`.

| Robot | Scene load | RGB 640×480 | Depth | Steps/s, 5k particles | Steps/s, 10k particles |
|---|---:|---:|---:|---:|---:|
| Panda | 0.13 s | 129 fps | 1276 fps | 1859 | 1699 |
| TIAGo | 0.10 s | 184 fps | 2313 fps | 1807 | 1677 |

## Integrate a system

Use [world.proto](src/embodiedosworld/world.proto) and [the client](scripts/client.py)
as the adapter boundary. One ordered bidirectional stream carries device and
task messages. The profile advertises robot limits and camera calibration.
Clients can command joint trajectories, a TCP pose through IK, gripper aperture
and a mobile base twist. Only the private worker sees scene entities, future
events and goal tests. This checkout supplies a loopback transport for trusted
development. A competition deployment needs independent network and filesystem
isolation.

| Guide | Contents |
| --- | --- |
| [Interface and trial files](docs/interface.md) | Handshake, clocks, frames, command windows, faults, scoring and artifacts |
| [Kitchen](docs/kitchen.md) | Fixture travel, movable objects, towel, asset provenance and changes |
| [Tasks](docs/tasks.md) | Five standalone BDDL problems, activity references, bindings and geometric tolerances |
| [Robot models](docs/robots.md) | Hands, actuators, TIAGo base, odometry and contact approximations |
| [Replay](docs/replay.md) | glTF 2.0, per-tick body and flex poses and a Blender Cycles script |
| [Name inventory](docs/names.md) | Modules, classes, RPC, messages, CLI, predicates and formats |

Regenerate the Python bindings after changing the schema.

```sh
uv run python -m grpc_tools.protoc -Isrc --python_out=src --grpc_python_out=src src/embodiedosworld/world.proto
```

## Direct simulation

The trusted Python SDK is useful for building scenes and checking trajectories.
It exposes simulation state and is separate from the submission interface.

```python
from embodiedosworld.camera import point_cloud
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)
    _, rotation = sim.arm.get_tcp_pose()
    x, y, z = sim.robot.station
    sim.arm.move_tcp([x, y, z + .046], rotation)
    sim.gripper.close()
    sim.arm.move_tcp([x, y, z + .146], rotation)
    rgb, depth, K, transform = sim.camera.capture()
    cloud = point_cloud(depth, K, transform)
```

The SDK uses world metres and scalar-first quaternions. Joint angles use radians.
Set `blocking=False` and call `sim.step()` to advance asynchronously. The wrist
transform changes with motion. `scripts/calibrate.py` regenerates the home
matrices in [calibration](calibration/). The default scene is the compact
tabletop, with a fixed receiving bowl. The kitchen has a free bowl.

```sh
uv run scripts/demo.py
uv run scripts/demo.py --pour
uv run scripts/demo.py --cloth
uv run scripts/profile_particles.py --steps 2000
uv run scripts/bench.py --robot panda --steps 2000 --frames 5
```

## Historical B1 and B2 measurements

These are local observations on an Apple M3, 8 CPU cores, 16 GB, macOS 27.2.1
arm64, Python 3.12.13 and MuJoCo 4.1.0. GL reported Apple Software Renderer
2.1. The driver warned about missing ARB_clip_control. Tabletop projection and
depth tests passed. The host was heavily loaded. Linux aarch64 and accelerated
EGL were not measured.

### Episode

The [episode](episodes/changes.json) used 400 settling ticks and 2,600 physics
steps with eight particles. The [recorded lockstep verdict](episodes/changes.result.json)
passed one active revision. The two retired revisions are excluded. All four
public events were acknowledged at delivery. The sensor-only fault disabled
the wrist image at tick 500. The next image at tick 1000 was valid. The drawer
was closed at cancellation. No invariant or prohibition failed.

| Run | Active goals | Elapsed wall seconds | Verdict |
| --- | ---: | ---: | --- |
| Scripted lockstep | 1/1 | 27.24 | Passed, first verified at tick 2102 |
| Acknowledgments without motion | 0/1 | 33.27 | Failed, only upright was true |
| Scripted realtime | 1/1 | 61.22 | Invalid, maximum lag 58.62 s |

Timing covers the episode loop after setup and handshake, including sensor,
recording and client work. Each trial simulated 2.6 s. The successful lift
measured 99.87 mm. All three runs had identical start and first sensor hashes.
Reapplying their commands on this build reproduced all 131 saved integration
vectors per run exactly. Each pose track contained 2,601 samples. The observer
video had 26 frames at 640×480. Khronos validation reported zero errors or
warnings for all six kitchen exports. Blender execution remains unverified.

All six robots lifted the cup in the kitchen with measured rises of
99.78–99.91 mm. In separate single builds without particles or rendering,
kitchen construction took 0.235–1.590 s across the six robots, including
1.170 s for Panda. No generic gripper remains. TIAGo uses planar servos and
relative chassis odometry. The fixed arms cannot reach every fixture. The
reference client demonstrates the lift only. The other four problems have
predicate tests and no end-to-end robot solution here.

### Particle profile

The profile holds Panda at home, warms up for 500 steps and takes the median
of three 2,000-step batches. CPU rates use process time. Wall rates vary with
scheduling. The one-minute load averages at launch were 44.07 for B1 and 40.65
for B2. B1 used the original shared hand. The last two rows isolate sleep with
the same B2 hand.

| Tabletop | Wall steps/s | CPU steps/s | Active contacts | Constraint rows |
| --- | ---: | ---: | ---: | ---: |
| B1 empty | 3,299 | 20,137 | 16 | 48 |
| B1 with 48 beads | 538 | 2,688 | 165 | 197 |
| B2 empty | 8,022 | 19,159 | 16 | 50 |
| B2 with 48, forced awake | 1,389 | 2,786 | 165 | 199 |
| B2 with 48, automatic sleep | 18,547 | 27,672 | 0 | 2 |

The B1 contact increase made each solve more expensive. The maximum observed
solver iteration count at the end of each batch was one. A separate 200-step
instrumented sample measured B1 constraint time rising from 12.9 to 216.5 µs
per step and collision time from 26.8 to 131.2 µs. Timer callbacks add overhead.
The particles use translation-only spheres, zero margin and frictionless
single-row contacts. Collision masks retain bead, vessel, table and floor
contacts and exclude robot meshes. A spilled bead can pass through a robot link.

MuJoCo sleeps stationary contact islands in the particle tabletop. The robot
wakes the cup and beads on contact. Other idle objects can sleep too, explaining
the result above the empty rate. The old pour transferred 48 of 48 beads
of radius 5 mm into the bowl. Moving particles still incur solver cost.
Kitchen and cloth scenes stay awake because the checker needs support contacts
that sleep removes. The idle speedup does not apply to active pouring or scored
kitchen episodes. Spheres model granular transfer with no viscosity or surface
tension.

## Downloads and attribution

The [Menagerie fetcher](scripts/fetch_assets.py) pins seven model directories.
Git packs occupied 23,890,113 bytes in the updated sparse checkout. Each directory
contains its upstream LICENSE. The [kitchen fetcher](scripts/fetch_kitchen.py)
uses five base files totaling 75,752 bytes and an optional
[hash-verified mesh and texture subset](docs/kitchen-assets.md). The RoboCasa Team distributes
[code under MIT](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/LICENSE)
and [assets under CC BY 4.0](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license).
See [credits, licenses and modifications](docs/kitchen.md#attribution-and-modifications).
No BEHAVIOR scene assets are required.

For the earlier B2 Mac environment the 46 selected locked wheels total 82,385,028 bytes
and the [BDDL 3.6.0](https://pypi.org/project/bddl/3.6.0/) source archive
adds 2,338,616 bytes. These are distribution sizes from the lockfile for the
installed packages including development dependencies. They exclude build
isolation, interpreter, FFmpeg, metadata and transport overhead.

## License

Apache License 2.0, see [LICENSE](LICENSE). Robot models and kitchen assets keep their upstream licenses, listed above.
