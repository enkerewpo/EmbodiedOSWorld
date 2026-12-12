# EmbodiedOSWorld

A simulated world for testing embodied operating systems, built on MuJoCo. Different embodied OSes are deployed into the same world, given the same tasks, and judged from simulator state. This first release contains the simulation core: robots, calibrated cameras, an SDK-style control API, particle liquid and deformables.

Tabletop manipulation with MuJoCo, mink and a small Python SDK. Load a Menagerie arm, command a gripper, capture calibrated RGB-D, or work directly with the compiled model and data.

## Run from a checkout

Install Git and [uv](https://docs.astral.sh/uv/). On Linux with an EGL driver and the EGL and OpenGL runtime libraries installed, set `export MUJOCO_GL=egl` before starting Python. macOS uses CGL. A headless Mac without a WindowServer connection can fall back to Apple's software renderer.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run scripts/demo.py --robot panda
uv run pytest -q
```

The fetcher makes a shallow, blob-filtered [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) checkout pinned to a revision. It includes only the selected model folders' XML, meshes and licenses. Assets stay in `third_party/menagerie`. Each model has its own upstream license. Set `EMBODIEDOSWORLD_ASSETS` to use a different Menagerie root, including when running from an installed wheel.

## Control

```python
from embodiedosworld.camera import point_cloud
from embodiedosworld.sdk import Simulation

with Simulation("panda") as sim:
    arm = sim.arm
    arm.move_joints(sim.robot.home)
    sim.gripper.open()
    _, quaternion = arm.get_tcp_pose()
    x, y, table_z = sim.robot.station
    arm.move_tcp([x, y, table_z + 0.14], quaternion)
    rgb, depth, K, T = sim.camera.capture()
    xyz_world = point_cloud(depth, K, T)
```

Use `panda`, `ur5e`, `gen3`, `xarm7`, `piper` or `tiago`. The registry in [robots.py](src/embodiedosworld/robots.py) specifies joint order, ranges, wrist mount, tool and station. The base of the mobile TIAGo is parked and its torso is held up. The arms share a simulated parallel gripper and gravity-compensated position servos. Piper uses an angled adapter. These choices support comparable tasks across arms. Manufacturer gripper geometry, drive dynamics, torque limits and mobile navigation are outside the model's validation.

TCP poses use world metres and scalar-first quaternions. Joint commands use radians and rad/s. TCP speed is in m/s. Gripper width is in metres and closing force caps each finger's actuator effort in newtons. The TCP is midway between the opposing pads. The controller samples a smooth time law, sets actuator targets and steps physics. With `blocking=False`, call `sim.step()` to advance. A new arm command supersedes pending samples.

For Cartesian moves, mink builds a differential IK problem at each waypoint. Only arm DOFs enter the DAQP solve. Joint bounds and table/floor clearance constrain the plan. Other objects remain available for intentional contact. This local solver cannot guarantee a collision-free path through clutter or prevent self-collision. Direct joint moves check joint ranges only. A failed IK plan raises before execution. Blocking moves include a settling interval. Check the measured pose when contact or external loads could prevent tracking.

## Cameras

`sim.camera` is fixed in the world. `sim.wrist` follows the tool. Both return RGB, axial depth in metres, K and the **current** camera-to-world transform. MuJoCo's depth rendering already converts its nonlinear depth buffer to metres. Pixel coordinates refer to pixel centres, starting at the upper left. For vertical field of view θ, focal length in pixels is half the image height divided by tan(θ/2), equal on both axes. The principal point is the midpoint of the first and last pixel centres. Distortion is zero.

Optical axes point right, down and forward. `T_base_camera` maps optical points into the named MJCF base. The base can be rotated or translated relative to the world. `point_cloud(depth, K)` preserves image layout in camera coordinates. Supply a transform to change frames. Background pixels may correspond to the far plane.

`uv run scripts/calibrate.py` regenerates [home calibrations](calibration/) in JSON syntax, a YAML subset. Recompute wrist extrinsics after motion using the camera properties. The tests project the yellow block centre, check its pixel color and back-project the depth to its surface. A separate wrist check looks through the rim at the cup floor.

## Scenes and demos

[scene.py](src/embodiedosworld/scene.py) edits the loaded model with MjSpec. The cup and mug have separate base and wall geoms, so contacts can occur inside the vessels. The receiving bowl is fixed. Grasping depends on contact and friction throughout the lift. No grasp constraint is switched on.

The compiled scenes use a 1 ms step with implicitfast integration to resolve short contacts and damp stiff servo motion. Newton solves the constraints. An elliptic friction cone avoids preferred sliding directions, and `impratio=10` stiffens friction relative to normal contact to reduce slow slip. Cup, pad and table contacts use `solref=[0.004, 1]`. Cup sliding friction is 1.0. Pads use 1.5 sliding friction and 0.008 m torsional friction with `condim=4` to resist twisting. These are simulation settings. No real-material fit was performed.

```sh
uv run scripts/demo.py
uv run scripts/demo.py --pour
uv run scripts/demo.py --cloth
```

The default demo runs every robot, saves PNGs under `out/<robot>/` and checks for lift and upright placement. The Panda variants save to `out/pour/` and `out/cloth/`. For the pour, vary `--particles` and `--radius` (metres). The same settings work in the benchmark. The initializer rejects fills exceeding its grid capacity. Frictionless spheres approximate granular flow. They have no viscosity, surface tension or fluid pressure. `particle_counts(data)` tests each centre against the moving container's inner polygon, bottom and rim. The cloth uses a flex grid with edge constraints and drops onto a block.

In the recorded run all six arms lifted the cup by 99.8–99.9 mm and placed it upright within 0.2 mm of the destination, measured at the cup base after retreat. The pour started with 48 spheres of radius 5 mm. The bowl retained 44, the source cup and spare mug held none, and 4 were outside. These results describe a single deterministic layout.

## Measurements

Measured on an Apple M3 Mac (8 CPU cores, 16 GB RAM), macOS 27.2.1 arm64, Python 3.12.13, MuJoCo 4.1.0 and mink 1.4.0. This session used the CGL software renderer. Hardware rendering and Linux EGL were not measured. The software driver warned that ARB_clip_control was unavailable, limiting depth precision. The projection and metric depth tests passed at tabletop distances.

```sh
uv run --locked scripts/bench.py --steps 500 --frames 5
```

Each row starts a fresh interpreter. Startup runs from the first SDK import through a 640×480 external RGB frame, including model compilation and renderer setup. IK imports lazily on the first Cartesian move. Physics uses 500 timed steps after 250 warm-up steps with the arm holding home, first empty and then with 48 particles of radius 5 mm. Rendering times 5 frames per mode after warm-up with no particles. RGB and depth are separate passes.

| Robot | First RGB (s) | Startup CPU (s) | Steps/s | Steps/s + 48 | RGB fps | Depth fps |
|---|---:|---:|---:|---:|---:|---:|
| panda | 2.51 | 1.71 | 21073 | 2742 | 2.32 | 7.76 |
| ur5e | 8.85 | 1.89 | 2664 | 236 | 0.58 | 1.19 |
| gen3 | 9.05 | 1.24 | 9802 | 1362 | 2.36 | 4.45 |
| xarm7 | 1.19 | 0.77 | 14253 | 174 | 0.93 | 1.21 |
| piper | 16.75 | 2.31 | 17027 | 159 | 1.51 | 4.95 |
| tiago | 19.27 | 1.77 | 442 | 128 | 0.63 | 0.65 |

The benchmark ran separately from tests and demos. The initial one-minute system load average was 46.20. Timings varied substantially under contention. These are wall-clock observations from a short run, with startup CPU time shown separately. Consistently fast startup across the registry remains unverified. Comparing robots or estimating an intrinsic particle slowdown requires a quieter machine.

The sparse checkout stored 22,930,977 bytes of Git packs. The 19 locked wheels downloaded by uv for this environment, including test dependencies, totaled 56,691,851 bytes. The combined payload was 79,622,828 bytes (75.93 MiB), excluding index metadata, protocol overhead and any Python interpreter download.
