# Robots

EmbodiedOSWorld has six robots. Your system controls them through the same [connection](connect.md) and receives what a real robot would report: joint positions, tool position, gripper width and camera images with depth.

| Robot | Name in episodes | Joints | Gripper opening | Moves around |
| --- | --- | ---: | ---: | --- |
| Franka Panda | `panda` | 7 | 80 mm | No |
| PAL TIAGo | `tiago` | 7 | 90 mm | Yes |
| Universal Robots UR5e | `ur5e` | 6 | 85.4 mm | No |
| Kinova Gen3 | `gen3` | 7 | 85.4 mm | No |
| UFACTORY xArm7 | `xarm7` | 7 | 88.9 mm | No |
| AgileX PiPER | `piper` | 6 | 70 mm | No |

## Franka Panda

<Plate photo="panda" alt="Panda reaching over the wooden worktop in the modeled kitchen" caption="Panda in the modeled kitchen" />

The default robot, and the one used in [your first episode](first-episode.md). Its two fingers open in a straight line, which makes grasp widths easy to reason about. It has an external camera and a wrist camera.

## PAL TIAGo

<Plate photo="tiago" alt="TIAGo standing at the kitchen island with its arm over the counter" caption="TIAGo at the island" />

The only robot that drives. Use it for tasks that cross rooms, such as [carrying a cube outdoors](scenes.md#indoors-to-outdoors). Send the base a forward speed of up to 0.45 m/s and a turning speed of up to 1.5 rad/s. Odometry starts at zero where the robot first stands.

The wheels are simplified. The base follows the speed you ask for and does not slip.

## Universal Robots UR5e

<Plate photo="ur5e" alt="UR5e with a Robotiq gripper above the worktop" caption="UR5e with a Robotiq 2F-85" />

A six-joint industrial arm. The Robotiq 2F-85 fingers swing inward on linkages, so the fingertips move forward a little as they close.

## Kinova Gen3

<Plate photo="gen3" alt="Kinova Gen3 reaching over the cups" caption="Gen3 with a Robotiq 2F-85" />

Four of its seven joints turn without a stop. Targets for those joints are limited to ±4π.

## UFACTORY xArm7

<Plate photo="xarm7" alt="xArm7 bent over the counter" caption="xArm7 with its own gripper" />

Seven joints and the widest gripper among the fixed arms.

## AgileX PiPER

<Plate photo="piper" alt="PiPER on a riser beside the cups" caption="PiPER on a riser" />

A small six-joint arm. It stands on a riser and works closer to its base than the other robots.

## What the cameras return

Each image comes with depth in metres, the camera's intrinsics and its pose at the moment of capture. `Hello.profile` lists the cameras of the connected robot.

TIAGo has a third camera in its head.

| External camera, third person | TIAGo wrist camera |
| --- | --- |
| ![TIAGo beside a low table in the apartment](media/apartment-observer.jpg) | ![Cup, bowl and two cubes seen from the gripper](media/apartment-wrist.jpg) |

Those two pictures use the real-time Filament renderer, which needs a GPU. On other machines the images look simpler. [Rendering](rendering.md) explains the choice.

::: details Image format
- RGB is 8 bits per channel, packed height × width × 3.
- Depth is little-endian float32, measured along the optical axis. Pixel centres start at (0, 0).
- Optical axes point right, down and forward. The intrinsics and the 4 × 4 transform are row-major. There is no lens distortion.
- The external camera's transform leads to the world frame. The wrist camera's leads to the robot base frame. Use the transform in each image once the arm has moved, because the one in the profile describes the starting pose.
:::

## Command limits

| Command | Unit and range |
| --- | --- |
| Joints | Radians in profile order, 0.01 to 4 rad/s |
| Tool position | Metres and a unit quaternion (w, x, y, z) in the base frame. At most 2.5 m away, 0.01 to 1 m/s |
| Gripper | Opening in metres, up to 40 N per finger |
| Base (TIAGo) | ±0.45 m/s forward, ±1.5 rad/s turning, positive to the left |

The worker turns tool positions into joint motion and keeps the arm above the table and the floor. Stop TIAGo's base before moving the tool this way.

::: details Where the tool point is
The tool point lies on the palm's z axis, near the place where the fingers meet an object. With linkage grippers the fingertips move slightly around it.

| Robot | Measured from | Distance |
| --- | --- | ---: |
| `panda` | `hand` | 103 mm |
| `ur5e`, `gen3` | `rq_base` | 154 mm |
| `xarm7` | `xarm_gripper_base_link` | 159 mm |
| `piper` | `link6` | 110 mm |
| `tiago` | `arm_7_link` | 258 mm |
:::

## Model licenses

The models come from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), maintained by Google DeepMind. [`fetch_assets.py`](../scripts/fetch_assets.py) downloads each robot together with its license file. We add controllers, cameras and surface details, and change TIAGo's base and the finger contacts. [`robots.py`](../src/embodiedosworld/robots.py) lists every joint limit and starting pose.
