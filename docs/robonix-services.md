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

You need Linux with Docker, [`uv`](https://docs.astral.sh/uv/) and the `dev` branch of Robonix, which needs Rust and [a few packages](https://github.com/syswonder/robonix/tree/dev#command-line). The release 1.1.0 is too old.

```sh
git clone --recursive -b dev https://github.com/syswonder/robonix.git
(cd robonix && make install)
```

Then get the world and the devices, and build them.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
git clone https://github.com/enkerewpo/primitive-embodiedosworld-rbnx.git
(cd EmbodiedOSWorld && uv sync)
cd primitive-embodiedosworld-rbnx
export ROS_DOMAIN_ID=42
export VLM_BASE_URL=http://127.0.0.1:9/v1 VLM_API_KEY=none VLM_MODEL=none
(cd deployments/library && rbnx build -f robonix_manifest.yaml)
```

Robonix does not start without the address of a model. Driving needs no model, so the three `VLM_` variables can hold anything until you give orders in words.

Then use three terminals, with the same four variables in each.

**Terminal A** runs the world.

```sh
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library.episode.json head_camera
```

The cameras are rendered on the graphics card. Without one, put `EOW_RENDERER=classic` in front. The pictures are plainer then.

**Terminal B** starts Robonix, once A says that the robot is ready.

```sh
cd deployments/library && rbnx boot -f robonix_manifest.yaml
```

**Terminal C** sends the robot to the places in `places.json` and writes the map, the times and the poses to `out`.

```sh
scripts/python.sh /package/tools/visit.py /package/deployments/library/places.json out
```

[Set up a robot for Robonix](robonix-robots.md) lists the robots, and explains the files for an arm, a dog and a base. The [manual of the package](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx#readme) explains the street, the arm, your own service and what to do when something does not work.

## Watch it in RViz {#rviz}

`sim/rviz.sh` opens RViz with the map, both costmaps of Nav2 and the frames. Add the name of the robot if it is not `tiago`.

```sh
sim/rviz.sh map      # map, global costmap, planned way
sim/rviz.sh robot    # local costmap, laser, head camera
sim/rviz.sh cloud    # points of the 3D lidar
sim/rviz.sh tf       # frames of the robot
```

<figure>
<Clip name="robonix-rviz-map" label="RViz from above: the map of the library grows while the robot drives, with the global costmap and the planned way" />
<figcaption>Map of slam_toolbox with the global costmap of Nav2. The planned way is green, the laser red</figcaption>
</figure>

<figure>
<Clip name="robonix-rviz-robot" label="RViz behind TIAGo: the local costmap moves along with the robot, beside the picture of its head camera" />
<figcaption>Local costmap of Nav2, 5 × 5 m around TIAGo. Top left is its head camera</figcaption>
</figure>

<figure>
<Clip name="robonix-rviz-go2" label="RViz behind Go2: the robot dog walks through the library with its local costmap" />
<figcaption>The same for Go2</figcaption>
</figure>

<figure>

![TIAGo in RViz with the frames of its base, lidar, torso, arm, tool and cameras](https://embodiedos.world/media/robonix-rviz-tf.webp)

<figcaption>Frames of TIAGo</figcaption>
</figure>

The mapping service gives `map` to `odom`. The bridge gives the rest:

```text
map
└─ odom
   └─ base_footprint
      └─ base_link
         ├─ laser, lidar, imu_link, gnss_link
         ├─ wheels
         └─ torso_lift_link
            ├─ head_1_link ─ head_2_link ─ head_camera_optical_frame
            └─ arm_1_link ─ … ─ arm_7_link
                                 ├─ tcp
                                 ├─ wrist_optical_frame
                                 └─ gripper fingers
```

In a costmap, pink cells are obstacles, and in light blue cells the center of the robot would touch one. From red to blue, the cost falls with the distance.

## Mapping and navigation {#navigation}

TIAGo starts without a map. While it drives, slam_toolbox draws the map from the laser and Nav2 plans on what is there so far. Both figures show the map of one run, with the way that the robot took.

<figure>

![Map of the library with the way of the robot from the lobby through the cafe, the hall and the reading room back to the lobby](https://embodiedos.world/media/robonix-library.webp)

<figcaption>Indoors, in the library</figcaption>
</figure>

<figure>

![Map of the street with the way of the robot over the crossing, along the garden path to the cafe, to the parcel locker and back](https://embodiedos.world/media/robonix-street.webp)

<figcaption>Outdoors, over the crossing and past the gardens to the café and the parcel locker. Gray areas were never seen.</figcaption>
</figure>

We compared the end of each drive with the true position in the simulation.

| Test | Runs | Places reached | Way in one run | Distance to the goal | Error of the position on the map |
| --- | --- | --- | --- | --- | --- |
| Library | 2 | 12 of 12 | 48 m | 22 to 24 cm | below 1 mm |
| Street | 2 | 14 of 14 | 41 m | 23 to 25 cm | 1 cm |
| Library with Go2 | 1 | 6 of 6 | 48 m | 14 to 25 cm | 1 to 9 cm |
| Library with Go2 + PiPER | 1 | 6 of 6 | 48 m | 13 to 22 cm | 1 to 2 cm |
| Library, odometry slides by 2 cm every second | 1 | 5 of 6 | 47 m | 25 to 27 cm | 2 to 8 cm |

Nav2 stops as soon as the robot is within 25 cm and 14° of the goal. That is its setting in this deployment, and it explains the distances.

The dog with an arm is too long to turn around between the shelves. In two earlier runs, the navigation service stopped it there. Its `places.json` now lets it face the way it came.

The odometry is exact in these tests, except in the last one, which adds a [`drift` event](events.md). The odometry was off by 36 to 76 cm, and slam_toolbox kept the position on the map within 8 cm. One of these drives was canceled by the navigation service, whose own check found that the robot turned without getting closer.

Two things we learned outdoors:

- **Go in steps.** Nav2 does not plan into parts of the map that the robot has not seen. Our first route had such goals and failed there.
- **Leave out the 3D lidar.** The street has over 17,000 shapes, and 16 rings take too long in it. `EOW_POINTS=false` turns them off. Mapping and navigation use the flat scan.

## 3D lidar and visual loop closure {#rtabmap}

With `"lidar": "mid360"` in the episode, the robot carries a Livox Mid-360: 20,000 points ten times a second, from 7° below the horizon to 52° above it, in other directions in every sweep. [RTAB-Map](https://github.com/introlab/rtabmap) in the mapping service takes these points and the pictures of the head camera.

```sh
# terminal A: the simulation
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library_mid360.episode.json head_camera

# terminal B: build once, then start Robonix
cd deployments/library
rbnx build -f robonix_manifest.mid360.yaml
rbnx boot -f robonix_manifest.mid360.yaml

# terminal D: RViz
sim/rviz.sh cloud
```

<figure>
<Clip name="robonix-rviz-cloud" label="RViz behind TIAGo: the points of the Mid-360, colored by height, on the map of RTAB-Map" />
<figcaption>Points of the Mid-360, colored by height, on the map that RTAB-Map draws from them</figcaption>
</figure>

The odometry of this robot slides by 0.5 cm every second. TIAGo reached all six places in both of two runs. RTAB-Map recognized places that the robot had seen before: in the first run, 53 links of the map came from the pictures, and 236 from lidar sweeps taken near each other. The robot stopped 12 to 37 cm from its goals, and its place on the map was 9 to 14 cm off. Most of that was there from the start, because the odometry slides before the mapping begins.

The mapping settings are in [`config/rtabmap_params.yaml`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/library/config/rtabmap_params.yaml). [Set up a robot](robonix-robots.md#change) shows how to give the Mid-360 to another robot.

## Arm motion {#arm}

The arm service computes joint angles for a pose, plans a way around table and walls, and sends the trajectory to the robot. We asked for 20 random poses in front of Panda and TIAGo, and for 8 in front of the others.

| Robot | Reached | Distance to the goal | Time for a motion |
| --- | --- | --- | --- |
| Panda at a table | 19 of 20 | 0.01 to 0.49 mm | 1.4 to 3.7 s |
| UR5e at a table | 8 of 8 | 0.01 to 0.48 mm | 1.2 to 2.7 s |
| Gen3 at a table | 8 of 8 | 0.01 to 0.42 mm | 1.2 to 3.0 s |
| xArm7 at a table | 8 of 8 | 0.04 to 0.51 mm | 1.2 to 3.4 s |
| PiPER at a table | 8 of 8 | 0.00 to 0.02 mm | 1.4 to 3.7 s |
| TIAGo | 12 of 20 | 0.08 to 2.1 mm | 1.5 to 2.8 s |
| Go2 + PiPER | 5 of 8 | 0.06 to 0.39 mm | 2.2 to 9.2 s |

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
