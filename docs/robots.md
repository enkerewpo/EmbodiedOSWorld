# Robots

EmbodiedOSWorld has eight robots: five fixed arms, a [mobile manipulator](#pal-tiago), a [robot dog](#unitree-go2) and a [robot dog with an arm](#with-an-arm). Your program controls all of them through [one interface](hardware.md), and a system in another language through the same [connection](connect.md). Both receive what a real robot would report: joint positions, tool position, gripper width, odometry and camera images with depth.

| Robot | Name in episodes | Joints | Gripper opening | Gets around |
| --- | --- | ---: | ---: | --- |
| Franka Panda | `panda` | 7 | 80 mm | No |
| PAL TIAGo | `tiago` | 7 | 90 mm | On wheels: ramps and elevators |
| Universal Robots UR5e | `ur5e` | 6 | 85.4 mm | No |
| Kinova Gen3 | `gen3` | 7 | 85.4 mm | No |
| UFACTORY xArm7 | `xarm7` | 7 | 88.9 mm | No |
| AgileX PiPER | `piper` | 6 | 70 mm | No |
| Unitree Go2 | `go2` | 12 | None | On legs: curbs, steps and stairs |
| Unitree Go2 with AgileX PiPER | `go2_piper` | 12 + 6 | 70 mm | On legs, also through doors and in elevators |

## Which robot for which height {#height}

The two robots that get around and have an arm reach different heights. Send the one that fits the job.

| Robot | Grasps and presses at | Boxes of the parcel locker |
| --- | --- | --- |
| `tiago` | 0.3 to 1.6 m above the ground | All 16 |
| `go2_piper` | 0.4 to 1.0 m above the ground | 11 and 15 |

The dog cannot press keys 1 to 8 of the locker, and its arm is too short for the two upper shelves. From the lowest shelf it cannot lift a parcel into its tray. TIAGo raises its torso and tilts the hand up for the top shelf. For the lowest shelf it lowers the torso and tilts the hand down.

A program reads these limits from `uv run eow assets`, under `robots`, as `hand_height_m`. The value is `null` for a robot without an arm and for an arm that is fixed to a table.

## Franka Panda

<Plate clip="real" alt="Panda picks up a red mug in a kitchen" caption="Panda picks up a mug" />

The default robot, and the one used in [your first episode](first-episode.md). Its two fingers open in a straight line, which makes grasp widths easy to reason about. It has an external camera and a wrist camera.

## PAL TIAGo

<Plate clip="table" alt="TIAGo lowers a block onto the garden table" caption="TIAGo sets a block on the garden table" />

It drives on wheels. Use it for tasks that cross rooms, such as [carrying a cube outdoors](scenes.md#indoors-to-outdoors). Send the base a forward speed of up to 0.45 m/s and a turning speed of up to 1.5 rad/s. Odometry starts at zero where the robot first stands.

The wheels are simplified. The base follows the speed you ask for and does not slip.

## Universal Robots UR5e

<Plate clip="stack" alt="UR5e sets one cup on top of another" caption="UR5e with a Robotiq 2F-85" />

A six-joint industrial arm. The Robotiq 2F-85 fingers swing inward on linkages, so the fingertips move forward a little as they close.

## Kinova Gen3

<Plate clip="mug" alt="Gen3 lifts a mug over the counter" caption="Gen3 with a Robotiq 2F-85" />

Four of its seven joints turn without a stop. Targets for those joints are limited to ±4π.

## UFACTORY xArm7

<Plate clip="bowl" alt="xArm7 lowers a cup into a wooden bowl" caption="xArm7 with its own gripper" />

Seven joints and the widest gripper among the fixed arms.

## AgileX PiPER

<Plate photo="piper" alt="PiPER on a riser beside the cups" caption="PiPER on a riser" />

A small six-joint arm. It stands on a riser and works closer to its base than the other robots.

## Unitree Go2

<Plate photo="go2" alt="A Unitree Go2 climbs the steps in front of the office" caption="Unitree Go2 on the entrance steps of the office" />

<Plate clip="stairs" alt="A Go2 climbs the stairs of the office, seen from the side" caption="Go2 on the stairs to the second floor" />

A robot dog that walks outdoors, over curbs and up stairs. You give it a speed forward, sideways and in turning, and it places its feet on the steps by itself. It also has a camera in its head.

```python
from embodiedosworld import Robot

# Start on the sidewalk, looking at the office.
with Robot("go2", scene="examples/street/scene.json",
           start=(0, 6.5, 1.57)) as robot:
    robot.base.navigate(2.5, 0)
    while robot.base.get_odometry()[0] < 5.7:
        x, y, yaw = robot.base.get_odometry()
        robot.base.move(.5, -1.5*yaw - .8*y)  # up the steps
    picture = robot.head.capture()
```

This climbs to the second floor and comes back down.

```sh
uv run python examples/street/go2_stairs.py
```

We trained this gait ourselves, on stairs of many sizes with steps of up to about 20 cm. [The weights](#gait-weights) come with the code. It reads the height of the ground around the dog from the simulator. A real robot would need a depth camera or a lidar for that. Walk at 0.3 to 0.8 m/s.

## Unitree Go2 with AgileX PiPER {#with-an-arm}

<Plate clip="dog_errand" alt="A Go2 with an arm opens a door, walks down the stairs, takes a parcel out of a locker, rides the elevator and puts the parcel on a desk" caption="Parts of one run, at normal speed" />

`go2_piper` is a Go2 with an AgileX PiPER arm and a small tray on its back. It opens doors by the lever, presses buttons, rides the elevator and carries a small parcel.

```sh
uv run python examples/street/go2_delivery.py
```

In this example the dog leaves a room on the third floor, walks down the stairs and fetches a parcel from the locker on the street. It takes the elevator back up and puts the parcel on a desk. The run takes about 300 simulated seconds.

Everything moves by contact and friction, within the joint and torque limits that both makers state. Some things are easier than in a real building:

- The robot gets the places of the lever, the buttons and the parcel from the simulator, and also the height of the ground. A real robot would have to find them with its cameras. The route is written in the example.
- The parcel is a narrow box of 350 g. The gripper opens 7 cm.
- The parcel lies in box 15, at [a height the dog reaches](#height).
- The elevator has an additional panel with its buttons at 1.0 m. Accessibility rules limit the height of elevator buttons for wheelchair users, in the US to 1.22 m. The hall button keeps its usual 1.12 m.

[`go2_piper_skills.py`](../src/embodiedosworld/robots/go2_piper_skills.py) contains the single steps for use in your own scenes.

### Can a real Go2 carry this arm? {#load}

By weight, yes. The arm, its mount, the tray and the parcel weigh 5.4 kg. Unitree rates the [Go2](https://www.unitree.com/go2) X and EDU for about 8 kg, and the AIR for about 7 kg. Others have mounted this arm on the similar Go1 EDU ([HANDO](https://arxiv.org/abs/2510.09221)). We found no report of exactly this pair on real hardware.

In the simulation the dog still finishes the errand with 4 kg more on its back. Its knees are then close to their limit.

For a real robot, plan for these things, which the simulation does not cover:

- **The right Go2.** Only the EDU version opens its controls fully to your own programs.
- **Power.** The battery gives 28 to 33.6 V and the arm wants 24 V, so a converter goes in between.
- **A mounting plate** of your own, since neither maker sells one for this pair.
- **The arm has no brakes.** It drops when the power fails.
- **Heat and running time.** Motors get warm on long stairs, and the battery lasts less long with a load.

Heavier arms are another matter. A 6-axis industrial arm such as the UR5e weighs about 21 kg and needs a larger robot than the Go2.

## Weights of the two gaits {#gait-weights}

Both files are in the repository, so there is nothing more to download. Each robot loads its own.

| Robot | Weights | Size |
| --- | --- | ---: |
| Go2 | [`go2_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_gait.npz) | 249 KB |
| Go2 with PiPER | [`go2_piper_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_piper_gait.npz) | 256 KB |

Each is a small network with three hidden layers. It turns what the robot senses into targets for the 12 leg joints, 50 times a second. NumPy is enough to run it. The gait for the dog with the arm was trained on its own, because the arm changes the balance. The arm does not use a trained network. Its movements are calculated.

## What the cameras return

Each image comes with depth in meters, the camera's intrinsics and its pose at the moment of capture. `Hello.profile` lists the cameras of the connected robot.

TIAGo has a third camera in its head. The dogs also have one there.

| External camera, third person | TIAGo wrist camera |
| --- | --- |
| ![TIAGo beside a low table in the apartment](media/apartment-observer.jpg) | ![Cup, bowl and two cubes seen from the gripper](media/apartment-wrist.jpg) |

Those two pictures use the real-time Filament renderer, which needs a GPU. On other machines the images look simpler. [Rendering](rendering.md) explains the choice.

::: details Image format
- RGB is 8 bits per channel, packed height × width × 3.
- Depth is little-endian float32, measured along the optical axis. Pixel centers start at (0, 0).
- Optical axes point right, down and forward. The intrinsics and the 4 × 4 transform are row-major. There is no lens distortion.
- The external camera's transform leads to the world frame. The wrist camera's leads to the robot base frame. Use the transform in each image once the arm has moved, because the one in the profile describes the starting pose.
:::

## Command limits

| Command | Unit and range |
| --- | --- |
| Joints | Radians in profile order, 0.01 to 4 rad/s |
| Tool position | Meters and a unit quaternion (w, x, y, z) in the base frame, 0.01 to 1 m/s |
| Gripper | Opening in meters, up to 40 N per finger |
| Base of TIAGo | ±0.45 m/s forward, ±1.5 rad/s turning, positive to the left |
| Base of the dogs | ±0.8 m/s forward, ±1 rad/s turning. From Python also ±0.25 m/s sideways |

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
| `go2_piper` | `arm_link6` | 136 mm |
:::

## Model licenses

All models come from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), maintained by Google DeepMind. [`fetch_assets.py`](../src/embodiedosworld/downloads/fetch_assets.py) downloads each robot together with its license file. We add controllers, cameras and surface details, and change TIAGo's base and the finger contacts. [`robots.py`](../src/embodiedosworld/robots/__init__.py) lists every joint limit and starting pose.
