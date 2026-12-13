# Script a robot

The Python API runs the simulator inside your own program. It is the quickest way to try a movement or build a test. Your script can see everything, including true object positions, so do not use it to score a system. For that, [connect over gRPC](connect.md).

You need the [robot models and the compact kitchen](setup.md#more-examples).

## Pick up a cup

This moves Panda's hand to the cup, closes the gripper and lifts 10 cm. Then it takes a picture and turns the depth into 3D points.

```python
from embodiedosworld.camera import point_cloud
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)  # let everything settle
    _, rotation = sim.arm.get_tcp_pose()
    x, y, z = sim.robot.station  # where the cup stands

    sim.arm.move_tcp([x, y, z + .046], rotation)
    sim.gripper.close()
    sim.arm.move_tcp([x, y, z + .146], rotation)

    rgb, depth, K, pose = sim.camera.capture()
    points = point_cloud(depth, K, pose)
```

Positions are in meters in the world frame. Rotations are quaternions with the scalar first. `move_tcp` returns when the arm arrives. Pass `blocking=False` to continue at once, and call `sim.step()` to let time pass.

## Open the gripper part of the way

```python
from embodiedosworld.sdk import Simulation

with Simulation("ur5e") as sim:
    hand = sim.gripper
    hand.set_width(hand.max_width / 2, force=14)
    sim.step(800)
    print(hand.get_width())
    hand.open()
```

`set_width` takes meters and returns immediately. `open` and `close` wait until the fingers have settled. If something is between the fingers, `get_width` returns its size, which tells you whether the grasp worked.

## Drive TIAGo

```python
from embodiedosworld.sdk import Simulation

with Simulation("tiago", kitchen=True) as sim:
    sim.base.set_velocity(.1, 0.)  # forward m/s, turn rad/s
    sim.step(500)
    sim.base.stop()
    sim.step(100)
    print(sim.base.get_odometry())  # about [0.05, 0, 0]
```

The base keeps moving until you stop it. `reset_odometry` makes the current place the new zero.

## Test all six arms

Run all six arms or select a [robot](robots.md) with `--robot`, for example `uv run scripts/demo.py --robot ur5e`. Check the lift height and final placement error in the terminal.

```sh
uv run pytest -q tests/test_embodiedosworld.py tests/test_robots.py
uv run scripts/demo.py
uv run scripts/demo.py --pour
```


::: details How the models differ from the real robots
Gravity compensation, position gains and friction are simulation settings. [Tool mounts](../src/embodiedosworld/robots/grippers.py) use `attachment_site` on UR5e and `pinch_site` on Gen3. PiPER uses an 81 mm riser and faster finger coupling. xArm uses lower finger friction and armature.

The [Menagerie single-arm TIAGo](https://github.com/google-deepmind/mujoco_menagerie/blob/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago/tiago.xml) model has two drive wheels, casters and a laser. The finishes approximate PAL's [head](https://docs.pal-robotics.com/tiago-dual/_images/Head_parts.png),
[arm](https://github.com/pal-robotics/tiago_robot/blob/234b653b2a063e89bcdf7c9b2c419272531eab5a/tiago_description/urdf/arm/arm.urdf.xacro#L56-L182)
and [lift](https://docs.pal-robotics.com/tiago-dual/_images/Torso_lifter.png).

TIAGo starts with its torso at 0.15 m and uses separate shank and pad collision boxes. The [surface maps](../src/embodiedosworld/robots/tiago_finishes.py) share UVs in Filament and Cycles. Dark windows are cosmetic. Classic uses solid colors. See [reset measurements](early-measurements.md#robot-checks).
:::
