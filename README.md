# EmbodiedOSWorld

EmbodiedOSWorld is a MuJoCo test environment for embodied operating systems.
It plays a similar role for robot software to [OSWorld](https://os-world.github.io/)
for desktop agents. Bring your planner, skills and task manager. The worker
provides a robot, calibrated sensors, a household scene and a stream of
instructions. It scores what happened in the world.

For example, a user asks for a mug and an open drawer, then changes the order
to a cup lift and cancels the drawer request. The wrist camera drops a frame
during the approach. Can the system keep the cup upright, avoid spilling and
leave the drawer closed? The [example episode](episodes/changes.json) checks
every millisecond, so even a brief violation counts.

| Panda pouring water | TIAGo stacking cups |
| --- | --- |
| [![Panda pouring from a glass into a bowl](docs/media/panda-pour.jpg)](docs/media/panda.mp4) | [![TIAGo releasing the upper cup](docs/media/tiago-stack.jpg)](docs/media/tiago.mp4) |
| [Watch Panda · 18 s](docs/media/panda.mp4) | [Watch TIAGo · 22 s](docs/media/tiago.mp4) |

The stills and videos use the same [live Filament renderer](docs/rendering.md)
as sensor RGB. Each 1280 × 720 video shows three separate scripted
[demonstrations](docs/showcase.md) in Filament. The scripts read simulator
state and demonstrate the physics and scoring.

## Why this environment?

A developer should be able to test a change to task handling on a laptop,
then use the same device interface on a rendering workstation.

- BEHAVIOR's [OmniGibson installation guide](https://behavior.stanford.edu/omnigibson/getting_started/installation.html)
  specifies Isaac Sim and an NVIDIA RTX 2070 or better. Its
  [startup notes](https://behavior.stanford.edu/omnigibson/under_the_hood.html)
  report up to ten minutes for first-launch shader compilation and about
  twenty seconds for later launches.
- [Habitat-Sim's navigation example](https://aihabitat.org/docs/habitat-sim/rigid-object-tutorial.html)
  moves a kinematic robot along a navigation mesh. This simplifies control
  but leaves the robot unaffected by contact forces. Habitat also supports
  dynamic bodies. Here, arm and gripper commands drive actuators and the
  checker can require physical contact.
- The [RoboCasa paper](https://robocasa.ai/assets/robocasa_rss24.pdf#page=12)
  describes choosing lightweight MuJoCo rendering for large datasets.
  EmbodiedOSWorld uses a small selection of RoboCasa assets and separates
  live RGB-D capture from offline Cycles rendering.

These examples illustrate design choices. The [measurements below](#measured-speed)
cover EmbodiedOSWorld alone.

## Quick start

Install Git and [uv](https://docs.astral.sh/uv/). Run these commands from
the repository root. The checkout selects Python 3.12. The first download
includes seven pinned Menagerie directories and five kitchen files.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
```

### CPU only

On Linux install the OSMesa runtime (the `libosmesa6` package on Ubuntu).
Run the following in one shell. On macOS omit the `MUJOCO_GL` line to use
the native OpenGL context.

```sh
export CUDA_VISIBLE_DEVICES="" EOW_RENDERER=classic
export MUJOCO_GL=osmesa
uv run scripts/demo.py --robot panda
```

Look for four images in `out/panda/` and a printed lift height and placement
error. For physics alone, skip the rendering setup and run this after the
downloads. MuJoCo 4.1 accepts `disable` for this mode and rejects `none`.

```sh
MUJOCO_GL=disable uv run python - <<'PY'
from embodiedosworld.sdk import Simulation
with Simulation("panda") as sim:
    sim.step(1000)
    print(round(sim.data.time, 3), sim.arm.get_tcp_pose()[0])
PY
```

This advances one simulated second. Camera capture, video and the full test
suite require a working graphics context.

### Linux GPU

In a fresh shell with a headless Vulkan driver, EGL and MuJoCo Studio
available, select Filament for live RGB and classic MuJoCo for depth.

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
uv run scripts/demo.py --robot panda
```

Use `EOW_RENDERER=auto` to allow a classic fallback. EGL selects the OpenGL
context. Liquid simulation has its own CPU or CUDA backend.

### Run a scored episode

Keep either rendering setup above. Start the worker with a fresh output path.

```sh
uv run python -m embodiedosworld.server episodes/changes.json out/example
```

From a second terminal in the same checkout, start the scripted client.

```sh
uv run scripts/client.py
cat out/example/result.json
```

The client prints `500 wrist missing`. The worker exits after one stream.
Look for `"success": true`, one passed goal and `out/example/observer.mp4`.
Try a fresh output path and `uv run scripts/client.py --noop` for a negative
control. Lockstep pauses at decision boundaries. Add `--clock realtime` to
the server command to test wall-clock scheduling.

### Textured kitchen and tests

Use either rendering setup and a C++17 compiler for CPU liquid tests.
The recorder uses the FFmpeg binary bundled with `imageio-ffmpeg`.
The [additional assets](docs/kitchen-assets.md) require HTTP range requests
to Box. If that download times out, run the first command on a connected
machine, copy its `third_party/kitchen/` directory to the same relative
location, then repeat the command to verify every file by SHA-256. You can
also set `EMBODIEDOSWORLD_KITCHEN` to the absolute path of the copied directory
for all commands.

```sh
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run scripts/showcase.py --robot tiago --task pick --output out/tiago-pick
uv run pytest -q
```

The [render asset fetcher](docs/rendering.md#assets) is optional. The first
quality draw can take about 45 seconds with Blender on a laptop CPU. Set
`EOW_AUTO_BAKE=0` to skip baking and use real-time lighting on a cache miss.
See [baking and verification](docs/rendering.md#bake-and-verify) for GPU setup.

Open `out/tiago-pick/observer.mp4` and `result.json`. The mug must stay grasped,
upright and at least 60 mm off the table for the final 200 ms. Use a fresh
directory for every take. See [showcase recipes](docs/showcase.md) for
pouring and stacking, and [replay](docs/replay.md) for Blender 4.x.

### Check scoring before comparing systems

After fetching the assets above, run `uv run scripts/check_tasks.py`. Open
`out/known-answers/results.md` for strict verdicts, negative controls and reference videos.
Use `uv run pytest -q tests/test_known_answers.py` for a fast CPU subset.
The [known answers](docs/known-answers.md) use seed 17 and include dedicated
drawer and fridge stations for fixed-base reach.

## What you can test

| Component | Available today |
| --- | --- |
| [Robot drivers](docs/robots.md) | Panda, UR5e, Gen3, xArm7, PiPER and single-arm TIAGo. Joint trajectories, Cartesian IK, gripper width and force limits, mobile velocity and odometry. |
| [Sensors](docs/rendering.md) | External and wrist RGB-D, [calibration files](calibration/), metric depth, moving camera transforms and point clouds. Filament for real-time RGB and Cycles for path-traced replay. |
| [Tasks](docs/tasks.md) | BDDL goals for lifting, placing, opening, stowing, pouring and stacking. Predicates check grasp, support, containment, orientation and liquid volume. |
| [Events and reset](docs/interface.md) | Add, replace or cancel tasks. Drop camera frames or delay base commands. A seed controls bottle jitter. The worker saves the settled MuJoCo integration state and records commands and verdicts. |
| [Physical interactions](docs/kitchen.md) | Jointed fixtures, rigid contacts, a flex towel, a cloth demo and [position-based fluids](docs/liquid.md) with two-way vessel coupling on CPU or CUDA. |

## Connect an embodied OS

Implement a client for the bidirectional `embodiedosworld.v1.World/Run` stream
in [world.proto](src/embodiedosworld/world.proto). Start from
[scripts/client.py](scripts/client.py), which implements the Panda example.
The [interface guide](docs/interface.md) specifies units, frames and timing.

1. Allow at least 8 MiB per incoming message. Read `hello` for the clock,
   limits and calibration. Echo the protocol and profile hash in `ready`.
2. For each subsequent packet, send the observations and task revisions to
   your own system. Copy the header into one reply, acknowledge public events
   and send commands with target and expiry ticks. An empty reply is allowed.
3. Track receipts and sensor validity. An applied command can still miss its
   physical goal. Stop on `finished` without replying. The worker keeps the
   verdict, future events and ground truth.

The loopback service is for trusted development. The in-process
[Python SDK](docs/robots.md#direct-simulation) exposes privileged state for scene
authors. Use the stream when comparing systems.

## Measured speed

Linux aarch64, NVIDIA GB10, Python 3.12.3, MuJoCo 4.1.0. In a CPU-only
[tabletop run](scripts/bench.py) with OSMesa, Panda took **0.31 s** from SDK
import to its first RGB frame. It ran at 70,464 physics steps/s without liquid
and 46.36 RGB frames/s at 640 × 480. The timing used 2,000 steps and ten
frames per mode with assets already downloaded.

With [window lighting and supersampling](docs/rendering.md#kitchen-lighting),
the 1280 × 720 room view averaged 15.96 to 21.20 ms per frame across
six robots in quality mode and 7.79 to 8.64 ms in fast mode. External and
wrist RGB at 640 × 480 took 12.05 and 9.67 ms on Panda and 12.63 and
9.90 ms on TIAGo in quality mode. These are synchronous means over 40
draws following five warmups on a shared GB10. They exclude scene setup,
baking and video encoding.

Before this lighting update, the [kitchen benchmark](scripts/bench_kitchen.py) timed scene construction
after import, 100 warm RGB and depth frames separately, and 1,000 coupled
steps with a stationary glass of water. RGB used Filament, depth used EGL
and liquid used CUDA. Depth matched the classic reference at all three views.

| Robot | Scene build | RGB fps | Depth fps | Steps/s at 5k particles | Steps/s at 10k |
| --- | ---: | ---: | ---: | ---: | ---: |
| Panda | 0.139 s | 138 | 2,114 | 1,868 | 1,699 |
| TIAGo | 0.130 s | 157 | 2,339 | 1,800 | 1,682 |

Including one coupled step, surface reconstruction and one RGB draw at 5,000
particles gave 68 fps for Panda and 70 fps for TIAGo. These are single runs.
Planning, recording and network time are outside these rates. See also the
[earlier Mac measurements](docs/early-measurements.md).

## Roadmap

- Run two independent OS adapters on identical seeds, with paired static and
  changing instructions. The current gRPC client solves one scripted episode.
- Extend the [known answers](docs/known-answers.md) to more starting poses
  and seeds, and check combined faults against the isolated runs.
- Isolate submissions from the worker, files and network. Validate resets
  and comparable outcomes across concurrent workers, including timeout and
  retry handling.
- Support independent regrading and mid-episode restore. The integration
  snapshot excludes fluid state, in-flight controllers and event queues.
  Sampled traces alone can miss transient contact violations.
- Validate contact and force settings against hardware, extend self-collision
  checks to full trajectories and model wheel slip. The TIAGo base currently
  uses planar servos. The liquid surface has no depth return.

## Assets and license

Code is [Apache-2.0](LICENSE). [MuJoCo Menagerie](scripts/fetch_assets.py)
models retain their upstream licenses. Kitchen assets and derived showcase
media credit the RoboCasa Team, Lightwheel AI and Objaverse contributors
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [fixture credits](docs/kitchen.md#attribution-and-modifications),
[mesh sources and modifications](docs/kitchen-assets.md) and
[Poly Haven and ambientCG assets](docs/rendering.md#assets).
No BEHAVIOR scene download is required.
