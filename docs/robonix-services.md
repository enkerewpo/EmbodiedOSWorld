# Robonix services on simulated robots

[Robonix](https://github.com/syswonder/robonix) is an agentic operating system for embodied AI. Its mapping, navigation and arm services run on the robots here without any change to their source. Work on navigation or grasping can be tested in a building or on a street before a real robot is at hand.

## How the parts fit {#parts}

| Part | Repository | What it does |
| --- | --- | --- |
| Robonix services | [mapping](https://github.com/syswonder/service-map-rbnx), [navigation](https://github.com/syswonder/service-navigation-rbnx), [arm manipulation](https://github.com/syswonder/service-arm-manipulation-rbnx) | slam_toolbox, Nav2, and arm motion around obstacles |
| Simulated devices | [primitive-embodiedosworld-rbnx](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx) | Offers base, lidar, IMU, GNSS, cameras, arm and gripper under the contracts of Robonix |
| Connection | [ROS 2 bridge](ros2.md) | Topics and actions |
| World | EmbodiedOSWorld | Physics, pictures, instructions, faults and scoring |

EmbodiedOSWorld knows nothing of Robonix. Other systems connect to the same topics.

## Run it {#run}

You need Linux with Docker, [`uv`](https://docs.astral.sh/uv/) and an installed Robonix. No graphics card is needed.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
git clone https://github.com/enkerewpo/primitive-embodiedosworld-rbnx.git
(cd EmbodiedOSWorld && uv sync)
cd primitive-embodiedosworld-rbnx
export ROS_DOMAIN_ID=42
(cd deployments/library && rbnx build -f robonix_manifest.yaml)
```

Then use three terminals, with the same `ROS_DOMAIN_ID` in each.

**Terminal A** runs the world.

```sh
EOW_RENDERER=classic sim/start.sh ../EmbodiedOSWorld/examples/ros2/library.episode.json head_camera
```

**Terminal B** starts Robonix, once A says that the robot is ready.

```sh
cd deployments/library && rbnx boot -f robonix_manifest.yaml
```

**Terminal C** sends the robot to the places in `places.json` and writes the map, the times and the poses to `out`.

```sh
scripts/python.sh /package/tools/visit.py /package/deployments/library/places.json out
```

The [manual of the package](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx#readme) explains the street, the arm, your own service and what to do when something does not work.

## Mapping and navigation {#navigation}

TIAGo starts without a map. While it drives, slam_toolbox draws the map from the laser and Nav2 plans on what is there so far. Both figures show the map of one run, with the way that the robot took.

<figure>

![Map of the library with the way of the robot from the lobby through the cafe, the hall and the reading room back to the lobby](media/robonix-library.webp)

<figcaption>Indoors, in the library</figcaption>
</figure>

<figure>

![Map of the street with the way of the robot over the crossing, along the garden path to the cafe, to the parcel locker and back](media/robonix-street.webp)

<figcaption>Outdoors, over the crossing and past the gardens to the café and the parcel locker. Gray areas were never seen.</figcaption>
</figure>

We compared the end of each drive with the true position in the simulation.

| Test | Runs | Places reached | Way in one run | Distance to the goal | Error of the position on the map |
| --- | --- | --- | --- | --- | --- |
| Library | 2 | 12 of 12 | 48 m | 22 to 24 cm | below 1 mm |
| Street | 2 | 14 of 14 | 41 m | 23 to 25 cm | 1 cm |
| Library, odometry slides by 2 cm every second | 1 | 5 of 6 | 47 m | 25 to 27 cm | 2 to 8 cm |

Nav2 stops as soon as the robot is within 25 cm and 14° of the goal. That is its setting in this deployment, and it explains the distances.

In the first two tests the odometry is exact, so the map has nothing to correct. The third test adds a [`drift` event](events.md). The odometry was off by 36 to 76 cm, and slam_toolbox kept the position on the map within 8 cm. One of these drives was canceled by the navigation service, whose own check found that the robot turned without getting closer.

Two things we learned outdoors:

- **Go in steps.** Nav2 does not plan into parts of the map that the robot has not seen. Our first route had such goals and failed there.
- **Leave out the 3D lidar.** The street has over 17,000 shapes, and 16 rings take too long in it. `EOW_POINTS=false` turns them off. Mapping and navigation use the flat scan.

## Arm motion {#arm}

The arm service computes joint angles for a pose, plans a way around table and walls, and sends the trajectory to the robot. We asked for 20 random poses in front of each robot.

| Robot | Reached | Distance to the goal | Time for a motion |
| --- | --- | --- | --- |
| Panda at a table | 19 of 20 | 0.01 to 0.49 mm | 1.4 to 3.7 s |
| TIAGo | 12 of 20 | 0.08 to 2.1 mm | 1.5 to 2.8 s |

The service refused the other poses, because it found no way to reach them without a collision. The arm did not move in these cases.

## A whole task with Python steps {#python}

Robonix can run plans in which steps are written in Python. Variables stay between the steps, so one step can measure and the next can use it. This plan tidies a table.

```json
{
  "op": "sequence",
  "description": "Put both blocks into the basket",
  "children": [
    {"op": "do", "cap": "executor.run_python", "args": {"file": "look.py"}},
    {"op": "do", "cap": "executor.run_python", "args": {"code": "put(\"blue\")"}},
    {"op": "do", "cap": "executor.run_python", "args": {"code": "put(\"yellow\")"}},
    {"op": "do", "cap": "executor.run_python", "args": {"code": "found = look()\nassert all(inside(found[c], found[\"basket\"]) for c in (\"blue\", \"yellow\"))"}}
  ]
}
```

[`look.py`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/table/tidy/look.py) takes a picture with depth, finds the blocks by color and defines `put`, which calls the arm service and the gripper. The last step looks again and fails if a block is missing.

<figure>
<Clip name="robonix-tidy" label="The Panda arm puts a blue and a yellow block into the basket and leaves the mug where it is" />
<figcaption>The recorded run, rendered afterwards in Blender and played four times as fast</figcaption>
</figure>

All four steps succeeded in 46 seconds, and the BDDL goal of the episode passed: both blocks in the basket, the mug untouched. A second plan folds the arm, drives to three places of the library and puts a picture from each on one sheet. It took 50 seconds.

We wrote both plans by hand to test the connection. No language model took part in them, so they say nothing about how well a model plans. `run_python` is still in [a pull request](https://github.com/syswonder/robonix/pull/378) of Robonix. [Another example](robonix.md) shows a model that stows a bottle.

## What does not work yet {#limits}

- The outdoor localization and navigation services of Robonix need contracts that are not in its main branch, such as the state of an RTK receiver. Outdoors we use the services above.
- One robot for each simulation.
- Robonix and the bridge need Linux.
