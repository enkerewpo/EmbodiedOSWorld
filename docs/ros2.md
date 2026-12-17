# ROS 2

The robots of EmbodiedOSWorld speak ROS 2. Navigation, mapping and arm software connects through the topics and actions that it already uses on a real robot. Instructions, faults and scoring go on as in any other run.

## Start it {#start}

You need Linux with Docker, [EmbodiedOSWorld](setup.md) and a [clone of the repository](setup.md#clone), in which you run these commands. The bridge runs in a container, so ROS 2 does not have to be installed.

**1. Build the bridge once.**

```sh
docker build -f ros2/Dockerfile -t embodiedosworld-ros2 .
```

**2. Start an episode.** TIAGo stands in the lobby of a library.

```sh
eosworld serve examples/ros2/library.episode.json out/library
```

**3. Start the bridge** in a second terminal, once the first one prints `Listening`.

```sh
docker run --rm -it --network host --ipc host embodiedosworld-ros2
```

**4. Look around** from a third terminal, with your own ROS 2 or inside the same image.

```sh
ros2 topic list
ros2 topic pub --rate 10 /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.3}}"
```

The robot drives off. When the episode ends, the recording and the score are in `out/library`.

Three episodes are ready in [`examples/ros2/`](../examples/ros2):

| Episode | Robot and place |
| --- | --- |
| `library.episode.json` | TIAGo in a library with a lobby, a café, a reading room and a workshop |
| `street.episode.json` | TIAGo at a crossing, with gardens, a café and an office |
| `table.episode.json` | A Panda arm at a table with blocks, a mug and a basket |

Change `robot` and `scene` in a copy for your own. Go2 with or without its arm takes the same topics.

## What the robot publishes {#topics}

| Topic | Type | Rate in the examples |
| --- | --- | --- |
| `/clock` | `rosgraph_msgs/Clock` | 50 Hz |
| `/tf`, `/tf_static` | `tf2_msgs/TFMessage` | 50 Hz |
| `/joint_states` | `sensor_msgs/JointState` | 50 Hz |
| `/odom` | `nav_msgs/Odometry` | 50 Hz |
| `/imu/data` | `sensor_msgs/Imu` | 50 Hz |
| `/gnss/fix`, where the scene has a position on Earth | `sensor_msgs/NavSatFix` | 50 Hz, with a new position ten times a second |
| `/scan`, 720 beams up to 12 m | `sensor_msgs/LaserScan` | 10 Hz |
| `/points`, 16 rings up to 40 m, or a [Livox Mid-360](robonix-services.md#rtabmap) | `sensor_msgs/PointCloud2` | 10 Hz |
| `/camera/<name>/color/image_raw` | `sensor_msgs/Image` | 5 Hz, 1 Hz at the table |
| `/camera/<name>/depth/image_raw`, in meters | `sensor_msgs/Image` | the same |
| `/camera/<name>/color/camera_info` | `sensor_msgs/CameraInfo` | with each picture |
| `/arm_controller/controller_state` | `control_msgs/JointTrajectoryControllerState` | 50 Hz |
| `/gripper_controller/joint_states`, the opening in meters | `sensor_msgs/JointState` | 50 Hz |
| `/robot_description` | `std_msgs/String`, URDF | once |
| `/robot_description_semantic` | `std_msgs/String`, SRDF with the links that never touch | once |
| `/instruction` | `std_msgs/String`, JSON with the task, its revision and the text | when an order comes, changes or is canceled |

An arm without a base has no `/odom`, `/scan`, `/points` and `/imu/data`. `decision_ticks` and `camera_ticks` in the [episode file](recording.md) set the rates.

## What it takes {#commands}

| Name | Type | Meaning |
| --- | --- | --- |
| `/cmd_vel` | `geometry_msgs/Twist` | Velocity of the base. It lasts half a simulated second, so keep sending |
| `/arm_controller/follow_joint_trajectory` | action `control_msgs/FollowJointTrajectory` | A path for the arm, joined between its points like `ros2_control` does |
| `/head_controller/follow_joint_trajectory`, `/torso_controller/follow_joint_trajectory` | the same | Head and torso of TIAGo. They go straight to the last point |
| `/gripper_controller/gripper_cmd` | action `control_msgs/GripperCommand` | `position` is the opening in meters, `max_effort` the force of each finger in newtons |

A path outside the joint limits is refused. An arm that does not arrive, because it is blocked or the path was too fast, ends the action as aborted with a reason.

## Frames and time {#frames}

`odom`, `base_footprint` and `base_link` come from the bridge, and the links and cameras follow from the robot description. Pictures use optical frames such as `head_optical_frame`, with z to the front. No one publishes `map`. That is the job of your localization.

Set `use_sim_time` to `true` in your nodes. The bridge keeps the simulation at real speed. `rate:=2.0` allows twice that, if your computer is fast enough. If it is too slow, simulated time goes slower too, and nodes on `/clock` do not notice.

Odometry is exact until the episode says otherwise. Add a [`drift` event](events.md) to see whether your localization corrects it.

## Settings {#settings}

Add these to `ros2 launch embodiedosworld_ros2 bridge.launch.py`.

| Argument | Default | Meaning |
| --- | --- | --- |
| `address` | `localhost:50051` | Where `eosworld serve` listens |
| `rate` | `1.0` | Simulated seconds for each real second, at most |
| `cameras` | none | Cameras to add to the default ones, such as `['head_camera']` |
| `points` | `true` | `false` leaves out `/points`, which is slow in a large outdoor scene |

```sh
docker run --rm -it --network host --ipc host embodiedosworld-ros2 bash -c \
  "source /eow/ros2/install/setup.bash && ros2 launch embodiedosworld_ros2 bridge.launch.py cameras:=\"['head_camera']\""
```

The bridge was tested with ROS 2 Humble. Its [source](../ros2/embodiedosworld_ros2) is a small Python package that talks to the simulation over [gRPC](interface.md), so it can also be built in a workspace of your own.

## Run Nav2, SLAM and arm planning {#services}

[Robonix services](robonix-services.md) use this connection as it is. slam_toolbox draws a map, Nav2 drives through the library and the street, and an arm service plans around obstacles. That page has the steps and the results.

With plain Nav2, use these settings:

```yaml
robot_base_frame: base_link
odom_topic: /odom
scan_topic: /scan
use_sim_time: true
```

## Other simulators with ROS 2 {#compare}

ROS 2 in a simulator is nothing new, and several projects offer more of it. This is what their documentation says on December 14, 2026.

| | Connection | Sensors named there | ROS 2 version named there |
| --- | --- | --- | --- |
| **EmbodiedOSWorld** | A bridge next to the simulation | Camera, depth, 2D and 3D lidar, IMU, GNSS | Humble |
| [Isaac Sim](https://docs.isaacsim.omniverse.nvidia.com/latest/ros2_tutorials/index.html) | A bridge inside the simulator, with Nav2 and MoveIt 2 tutorials | Camera, depth, lidar, IMU | Humble and Jazzy |
| [Gazebo](https://github.com/gazebosim/ros_gz) | An official bridge for single topics | Camera, depth, lidar, IMU, GNSS, magnetometer | Humble, Jazzy, Kilted, Lyrical, Rolling |
| [Webots](https://github.com/cyberbotics/webots_ros2) | An official package with drivers for the devices of Webots | The devices of Webots | – |
| [mujoco_ros2_control](https://github.com/ros-controls/mujoco_ros2_control) | MuJoCo as hardware of `ros2_control` | Camera, depth, lidar | Humble, Jazzy, Lyrical, Rolling |
| [O3DE](https://github.com/o3de/o3de-extras/tree/development/Gems/ROS2) | No bridge, the simulation is a ROS 2 node | Camera, lidar, IMU, GNSS, contact | Humble, Iron |
| [CARLA](https://carla.readthedocs.io/en/latest/ecosys_ros/) | Built into the server, or a bridge | Camera, depth, lidar, radar, IMU, GNSS | – |

A code search found no mention of ROS 2 in Habitat-Lab, ManiSkill3, RoboCasa, LIBERO-Pro2.0, Genesis and MuJoCo Playground.

**What you get here.** The robot crosses the street, enters a building and works at a table in one scene, through one set of topics. New instructions arrive on `/instruction` while the robot is busy, and sensors fail at a set time. The run is scored at every simulated millisecond. No graphics card is needed.

**What the others do better.** Gazebo and `mujoco_ros2_control` run your own `ros2_control` controllers. Here the controllers are part of the simulation and only their topics and actions look the same. Isaac Sim simulates lidar with ray tracing, and CARLA has radar and traffic. The bridge here handles one robot at a time, and it needs Linux, although the simulation also runs on Windows and macOS.
