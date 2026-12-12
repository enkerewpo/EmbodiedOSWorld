# Robot models and motion

Run `uv run scripts/fetch_assets.py` to fetch the pinned Menagerie models, including the Robotiq 2F-85. The [registry](../src/embodiedosworld/robots.py) records joint order, limits, home pose, station, palm or attachment site, finger contact bodies and actuator names. The [tool installer](../src/embodiedosworld/tools.py) retains the hand linkages and adds a fixed TCP and wrist camera.

| SDK name | Hand | Maximum command (mm) | TCP origin frame | TCP z (mm) |
|---|---|---:|---|---:|
| `panda` | Franka Panda | 80 | `hand` | 103 |
| `ur5e` | Robotiq 2F-85 on `attachment_site` | 85.4 | `rq_base` | 154 |
| `gen3` | Robotiq 2F-85 on `pinch_site` | 85.4 | `rq_base` | 154 |
| `xarm7` | UFACTORY xArm gripper | 88.924 | `xarm_gripper_base_link` | 159 |
| `piper` | AgileX PiPER | 70 | `link6` | 110 |
| `tiago` | PAL parallel gripper | 90 | `arm_7_link` | 258 |

The TCP follows the palm's orientation and lies on its z axis near the pads at a cup grasp. The Robotiq and xArm pads also move along z as their linkages close. A fixed TCP cannot follow their exact midpoint across the stroke.

## Gripper commands

```python
from embodiedosworld.sdk import Simulation

with Simulation("ur5e") as sim:
    hand = sim.gripper
    hand.set_width(hand.max_width / 2, force=14)
    sim.step(800)
    print(hand.get_width())
    hand.open()
```

Widths use metres. `set_width` updates the target immediately and leaves time advancement to the caller. `open()` and `close(force=14)` ramp the target for 200 steps and allow 200 more steps for settling. Use `sim.robot.gripper` to look up the two bodies when testing bilateral contact.

For slide joints, `get_width()` sums the absolute finger displacements. For the two four-bar mechanisms, it projects the pad separation along the closing axis and subtracts the pad offsets. The SDK interpolates between measured unloaded openings at 10% driver intervals. Each sample used 800 steps at home with a nominal 14 N per jaw, sweeping from open to closed. End stops, friction and object contact can prevent full travel. The force argument sets an actuator effort limit using the nominal transmission ratio. Actual fingertip force depends on linkage angle and contact location.

The simulation uses gravity compensation and position servos. Arm gains, slide servo gains, pad friction and contact compliance are simulation settings. The PiPER sits on an 81 mm riser to keep its wrist within pitch limits on the vertical lift. Its finger equality uses a shorter time constant. The xArm finger pivots use reduced armature and friction because the inherited arm friction stalls the linkage at the demo's closing effort. TIAGo retains the original finger joints and visual meshes. A box for the shank and a box for the pad replace each single convex collision hull, which otherwise catches the cup even at full opening. These settings have no hardware calibration.

## TIAGo base

```python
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

The other robots expose `sim.base = None`. TIAGo accepts forward speeds up to ±0.45 m/s and yaw rates up to ±1.5 rad/s. Positive yaw turns left. The command persists until changed. Each SDK step rotates forward velocity into the world frame and drives the `base_x`, `base_y` and `base_yaw` joints with velocity servos. Allow time to decelerate after `stop()`. Raw MuJoCo stepping bypasses the SDK's per-step control update.

`get_odometry()` returns x and y in metres and unwrapped yaw in radians relative to the initial pose or the most recent reset. Resetting changes the reference frame without moving the robot. Odometry uses simulated chassis state. Wheel and caster contacts are disabled, so this model omits wheel slip, encoder noise, suspension and terrain response. The torso starts at 0.15 m. Arm IK holds the base fixed in the plan. Stop the base before executing a world-frame arm trajectory.

## Checks

```sh
uv run pytest -q tests/test_embodiedosworld.py tests/test_robots.py
uv run scripts/demo.py
uv run scripts/demo.py --pour
```

The tests check half-stroke tracking within 1 mm after 800 unloaded steps, bilateral cup contacts during a 100 mm lift and camera projection at home. The kitchen base test checks a 0.5 rad turn, an odometry reset and 50 mm of forward travel in the rotated frame.

In one run of the default tabletop demo, the cup base rose 99.8–99.9 mm and finished 0.1–0.2 mm from the target after retreat. All six cups passed the upright check. In the separate Panda pour, all 48 spheres of 5 mm radius ended in the bowl. These measurements describe one deterministic layout and controller configuration.

## TIAGo appearance and reset

| Front | RGB-D windows |
| --- | --- |
| ![Single-arm TIAGo at reset](media/tiago-front.jpg) | ![Head with two dark optical windows](media/tiago-head.jpg) |

[Menagerie's single-arm TIAGo](https://github.com/google-deepmind/mujoco_menagerie/blob/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago/tiago.xml)
uses one white material for the head. The [material adapter](../src/embodiedosworld/_tiago.py)
projects color and roughness/metallic maps onto the existing STL triangles in
their original mesh frames. Filament and Cycles share the same UVs. Classic
MuJoCo uses solid colors. The windows are cosmetic and add no camera stream.

The finishes approximate PAL's [head](https://docs.pal-robotics.com/tiago-dual/_images/Head_parts.png),
[arm](https://github.com/pal-robotics/tiago_robot/blob/234b653b2a063e89bcdf7c9b2c419272531eab5a/tiago_description/urdf/arm/arm.urdf.xacro#L56-L182)
and [lift](https://docs.pal-robotics.com/tiago-dual/_images/Torso_lifter.png).
The round chassis has two drive wheels, casters and one laser. The dark rubber
and metal surfaces follow those parts. There are no OMNI rollers in this model.

The SDK resets to a grasp-ready pose with the torso raised 0.15 m.
[PAL's single-arm home motion](https://github.com/pal-robotics/tiago_robot/blob/734095ca1844d989c50033833b90c44f6a9264b1/tiago_bringup/config/motions/tiago_motions_general.yaml#L95-L105)
ends with the same lift height and a folded arm. The TIAGo++ dual-arm joint
values exceed this model's limits. A triangle-distance check from arm links
2–7 and the gripper to the torso, head and base measured 22.35 mm at SDK
reset and 22.31 mm at the PAL endpoint with the fingers open. Both exceed
10 mm. The shoulder mount is excluded. These static checks give no guarantee
of clearance along an arbitrary trajectory.

## Direct simulation

For a trusted local script, use the Python SDK. Positions use world metres,
quaternions are scalar-first and joint angles use radians. Pass `blocking=False`
to queue a move and call `sim.step()` to advance it.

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

The wrist transform changes during motion. Run `uv run scripts/calibrate.py`
to regenerate the home matrices in [calibration](../calibration/).
