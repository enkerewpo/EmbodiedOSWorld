# Control a robot

Use the [Python SDK](api.md) for trusted scripts after [fetching models](setup.md#more-examples). This Panda example grasps the cup, lifts it 10 cm and captures a point cloud.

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

SDK targets use world metres and scalar-first quaternions. For nonblocking moves, pass `blocking=False` and advance with `sim.step()`. Run `uv run scripts/calibrate.py` to regenerate [home matrices](../calibration/).

## Set gripper width

```python
from embodiedosworld.sdk import Simulation

with Simulation("ur5e") as sim:
    hand = sim.gripper
    hand.set_width(hand.max_width / 2, force=14)
    sim.step(800)
    print(hand.get_width())
    hand.open()
```

`set_width` sets a target in metres. `open()` and `close(force=14)` ramp for 200 steps and settle for 200. `get_width()` sums slide displacement or measures pad separation on four-bar hands. Linkage commands interpolate unloaded measurements at 10% intervals (800 steps at 14 N). Actual force varies with contact and linkage angle.

## Drive TIAGo

```python
from embodiedosworld.sdk import Simulation

with Simulation("tiago", kitchen=True) as sim:
    sim.base.set_velocity(0., 1.)
    sim.step(500)
    sim.base.stop()
    sim.step(100)
    sim.base.reset_odometry()
    sim.base.set_velocity(.1, 0.)
    sim.step(500)
    sim.base.stop()
    sim.step(100)
    print(sim.base.get_odometry())  # approximately [0.05, 0, 0]
```

Allow time to stop. Resetting changes only the odometry origin. The SDK updates planar velocity each step. Direct MuJoCo stepping skips that update.

## Model details

| Front | RGB-D windows |
| --- | --- |
| ![Single-arm TIAGo at reset](media/tiago-front.jpg) | ![Head with two dark optical windows](media/tiago-head.jpg) |

Gravity compensation, position gains and friction are simulation settings. [Tool mounts](../src/embodiedosworld/tools.py) use `attachment_site` on UR5e and `pinch_site` on Gen3. PiPER uses an 81 mm riser and faster finger coupling. xArm uses lower finger friction and armature.

The [Menagerie single-arm TIAGo](https://github.com/google-deepmind/mujoco_menagerie/blob/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago/tiago.xml) model has two drive wheels, casters and a laser. The finishes approximate PAL's [head](https://docs.pal-robotics.com/tiago-dual/_images/Head_parts.png),
[arm](https://github.com/pal-robotics/tiago_robot/blob/234b653b2a063e89bcdf7c9b2c419272531eab5a/tiago_description/urdf/arm/arm.urdf.xacro#L56-L182)
and [lift](https://docs.pal-robotics.com/tiago-dual/_images/Torso_lifter.png).

TIAGo starts with its torso at 0.15 m and uses separate shank and pad collision boxes. The [surface maps](../src/embodiedosworld/_tiago.py) share UVs in Filament and Cycles. Dark windows are cosmetic. Classic uses solid colors. See [reset measurements](early-measurements.md#robot-checks).

## Check motion

Run all six arms or select a [robot](robots.md#tool-frames) with `--robot`, for example `uv run scripts/demo.py --robot ur5e`. Check the lift height and final placement error in the terminal.

```sh
uv run pytest -q tests/test_embodiedosworld.py tests/test_robots.py
uv run scripts/demo.py
uv run scripts/demo.py --pour
```
