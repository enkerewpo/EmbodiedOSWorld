# Set up a robot for Robonix

Every robot of EmbodiedOSWorld works with the services of Robonix. One repository, [primitive-embodiedosworld-rbnx](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx), has the device packages, which all robots share, and a folder for each robot in `deployments`. A folder only holds settings. It has the same form as the deployment of a real robot, and its manifest holds what the [robot catalog of Robonix](https://packages.robonix.ai/robots/) asks for.

## Robots {#robots}

| Robot | Kind | Devices | Robonix services that ran on it | Deployment |
| --- | --- | --- | --- | --- |
| PAL TIAGo | Wheeled base with an arm | Base, lidar, IMU, GNSS, cameras, arm, gripper | Mapping, navigation, arm manipulation | [`library`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/library) |
| Unitree Go2 | Robot dog | Base, lidar, IMU, GNSS, camera | Mapping, navigation | [`go2`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/go2) |
| Unitree Go2 + AgileX PiPER | Robot dog with an arm | Base, lidar, IMU, GNSS, cameras, arm, gripper | Mapping, navigation, arm manipulation | [`go2_piper`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/go2_piper) |
| Franka Panda | Fixed arm | Cameras, arm, gripper | Arm manipulation | [`table`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/table) |
| Universal Robots UR5e | Fixed arm | Cameras, arm, gripper | Arm manipulation | [`ur5e`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/ur5e) |
| Kinova Gen3 | Fixed arm | Cameras, arm, gripper | Arm manipulation | [`gen3`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/gen3) |
| UFACTORY xArm7 | Fixed arm | Cameras, arm, gripper | Arm manipulation | [`xarm7`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/xarm7) |
| AgileX PiPER | Fixed arm | Cameras, arm, gripper | Arm manipulation | [`piper`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/piper) |

## Change the robot or its lidar {#change}

In the simulation, another robot is one word. `EOW_ROBOT` takes the place of the robot in the episode, and the folder with the same name tells Robonix about it. This starts the UR5e at the table:

```sh
# terminal A
EOW_ROBOT=ur5e sim/start.sh ../EmbodiedOSWorld/examples/ros2/table.episode.json external wrist

# terminal B
cd deployments/ur5e
rbnx build -f robonix_manifest.yaml
rbnx boot -f robonix_manifest.yaml
```

`tools/deployment.py` writes such a folder. It reads the joints, the tool, the cameras, the gripper, the outline and the table from the simulation. Run it again after you change a robot, or for [one of your own](robots.md):

```sh
uv run --project ../EmbodiedOSWorld --with pyyaml tools/deployment.py go2 deployments/my_go2 --lidar mid360
```

`--lidar mid360` sets up RTAB-Map for the Livox Mid-360. Start the simulation with `EOW_LIDAR=mid360` then.

The rest of this page explains the files, in case you want to change them by hand.

## Files of a deployment {#files}

| File | What it says | Arm | Dog or base |
| --- | --- | :---: | :---: |
| `robonix_manifest.yaml` | Which devices and services start, and their settings | Yes | Yes |
| `soma.yaml` | What the robot is: its parts, its size, and what each part can do | Yes | Yes |
| `<robot>.urdf` | Links and joints | Yes | Yes |
| `config/nav2_params.yaml`, `config/navigate.xml` | Outline, speeds and costmaps of Nav2 | | Yes |
| `config/workcell.yaml` with `camera.json`, `home.json` and `places.json` | Workspace, named poses and tolerances of the arm service | Yes | |

## 1. Write the URDF {#urdf}

Run this in EmbodiedOSWorld while the simulation of your robot is up. It saves the description that the bridge publishes.

```sh
docker exec eow_ros2 bash -c 'source /opt/ros/humble/setup.bash && ros2 param get --hide-type /robot_state_publisher robot_description' > my_robot.urdf
```

Its shapes are boxes for collision checks. `uv run eow urdf go2 my_folder` writes the same robot with its real meshes, for RViz.

## 2. List the devices {#manifest}

Each device is one entry of `robonix_manifest.yaml`. The `name` is the provider id, by which services and `soma.yaml` refer to the device.

```yaml
name: embodiedosworld-go2
catalog:                     # for the robot catalog of Robonix
  name: robonix.robot.unitree.go2_embodiedosworld
  version: 0.1.0
  description: Unitree Go2 simulated in EmbodiedOSWorld.
  license: Apache-2.0
  tags: [robot, deploy, simulation, go2, mapping, navigation]
  maintainers: [Your Name <you@example.com>]

primitive:
  - name: chassis
    url: https://github.com/enkerewpo/primitive-embodiedosworld-rbnx
    branch: main
    manifest: package_manifest.chassis.yaml
  - name: head_camera
    url: https://github.com/enkerewpo/primitive-embodiedosworld-rbnx
    branch: main
    manifest: package_manifest.camera.yaml
    config:
      camera: head
```

| Robot | Manifests to list |
| --- | --- |
| Base or dog | `chassis`, `lidar`, `imu`, `gnss`, `camera` |
| Arm | `arm`, `gripper`, `robot_description`, `camera` |
| Both | All |

Most devices need no `config`. These settings change from robot to robot:

| Device | Setting | Default | Meaning |
| --- | --- | --- | --- |
| `chassis` | `linear_m_s`, `angular_rad_s` | 0.3, 0.6 | Speeds of the capability `chassis/move` |
| `camera` | `camera` | `head` | `head`, `wrist` or `external` |
| `camera` | `streams` | `true` | Set it to `false` on every camera but one, since services take the first that offers its topics |
| `gripper` | `max_width_m` | 0.08 | Width between the open fingers, as in [Robots](robots.md) |
| `gripper` | `force_n`, `max_force_n` | 20, 70 | Usual and largest force |
| `robot_description` | `surroundings` | none | Boxes that the arm has to avoid, such as its table |
| `robot_description` | `max_velocity_rad_s`, `max_acceleration_rad_s2` | 1, 2 | Joint limits at full speed |

[`config.spec`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/config.spec) has all of them.

## 3. Describe the body in soma.yaml {#soma}

Soma is the part of Robonix that knows the body. Services read the outline from it, and the planning model reads what each part can do. This is the file for Go2, shortened:

```yaml
urdf:
  path: ./go2.urdf
  root_link: base_link
  model_name: go2

robot:
  id: eow_go2
  display_name: "Go2 in EmbodiedOSWorld"
  family: quadruped          # or manipulator, mobile_manipulator
  root_part: base            # id of a component below
  footprint:                 # seen from above, in meters
    base_frame: base_link
    points: [[0.36, -0.2], [0.36, 0.2], [-0.36, 0.2], [-0.36, -0.2]]
  passable_door_width_m: 0.6
  exports:                   # what the whole robot can do
    - provider_id: nav2      # name of the entry in robonix_manifest.yaml
      capabilities:
        - { path: robonix/service/navigation/navigate, description: "Walk to a place in the map frame." }
  components:                # its parts, each on a link of the URDF
    - id: base
      type: mobile_base
      urdf_link: base_link
      exports:
        - provider_id: chassis
          capabilities:
            - { path: robonix/primitive/chassis/move, description: "Walk a short way or turn, without a map." }

description:
  summary: "A simulated Unitree Go2 with a lidar and a camera at the front."
  can_do: ["Map a building and walk to places in it."]
  cannot_do: ["Grip things."]
```

- Every `provider_id` is a `name` from `robonix_manifest.yaml`.
- Every `urdf_link` is a link of the URDF.
- A fixed arm has no `footprint`. Its parts are `arm`, `gripper` and the cameras.
- List only the capabilities that the planning model may use. The services find the others by themselves.

## 4. Set up the services {#services}

### Mapping {#mapping}

```yaml
  - name: mapping
    url: https://github.com/syswonder/service-map-rbnx
    branch: main
    config:
      algo: slam_toolbox
      use_sim_time: true
      sensor_providers: { lidar2d: lidar, odom: chassis }
```

| Setting | Meaning |
| --- | --- |
| `algo` | `slam_toolbox` for a 2D laser, `rtabmap` for a 3D lidar or a color and depth camera |
| `sensor_providers` | Which device gives the laser and the odometry |
| `occupancy_sources`, `params_file` | Only for `rtabmap`: what draws obstacles, and the [settings of RTAB-Map](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/library/config/rtabmap_params.yaml) |
| `use_sim_time` | Always `true` in simulation |
| `map_mode`, `map_id` | `localization` with the id of a saved map, instead of a new one |
| `slam_toolbox_params` | `min_travel_m` (0.1), `min_heading_rad` (0.1), `loop_search_m` (2.5) and `scan_buffer` (30) |

For a 3D lidar with visual loop closure, give RTAB-Map the points and the head camera:

```yaml
      algo: rtabmap
      sensor_providers: { lidar3d: lidar, rgb: head_camera, depth: head_camera, odom: chassis }
      occupancy_sources: [lidar]
      params_file: config/rtabmap_params.yaml
```

### Navigation {#nav}

```yaml
  - name: nav2
    url: https://github.com/syswonder/service-navigation-rbnx
    branch: main
    config:
      params_file: config/nav2_params.yaml
      bt_xml_file: config/navigate.xml
      use_sim_time: true
      action_wait_s: 120
      dynamic_speed: { max_linear_speed_mps: 0.5, default_percentage: 100 }
      provider_ids: { map: mapping, odom: chassis, scan: lidar, depth: head_camera }
```

`depth` lets the camera add obstacles that the laser misses, such as table tops. Change these places in `nav2_params.yaml` for your robot:

| Parameter | TIAGo | Go2 |
| --- | --- | --- |
| `footprint`, in both costmaps | 0.56 × 0.74 m, with the folded arm | 0.72 × 0.40 m |
| `max_vel_x`, and `max_velocity` of the smoother | 0.40 m/s | 0.40 m/s |
| `max_vel_theta` | 1.0 rad/s | 1.0 rad/s |
| `inflation_radius`, local and global | 1.50 m and 0.55 m | The same |
| `xy_goal_tolerance`, `yaw_goal_tolerance` | 0.25 m, 0.25 rad | The same |

Leave the words that begin with `__ROBONIX_` as they are. The service replaces them with the topics of your devices.

### Arm manipulation {#arm}

```yaml
  - name: arm_manipulation
    url: https://github.com/syswonder/service-arm-manipulation-rbnx
    branch: main
    config:
      arm_provider_id: arm
      robot_description_provider_id: robot_description
      workcell_path: config/workcell.yaml
```

| In `workcell.yaml` | Meaning |
| --- | --- |
| `frame_id` | Frame of all poses, here `base_link` |
| `named_poses` | Postures for `move_to_named`, each with its joints and the pose of the tool |
| `workspace_m` | Corners of the box that the tool may enter |
| `maximum_speed_scale` | Part of the joint limits that a motion may use, up to 1 |
| `position_tolerance_m`, `orientation_tolerance_deg` | How exact the arm has to arrive |
| `calibration_path`, `ready_pose_path`, `place_locations_path` | Camera pose, ready posture and places to put things |

## 5. Start it {#start}

Make an [episode file](recording.md) with your `robot` and `scene`, or copy one from `examples/ros2`. Then start the three terminals of [Robonix services](robonix-services.md#run) with your files. For Go2:

```sh
(cd deployments/go2 && rbnx build -f robonix_manifest.yaml)                                # once
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library_go2.episode.json head_camera         # terminal A
cd deployments/go2 && rbnx boot -f robonix_manifest.yaml                                   # terminal B
scripts/python.sh /package/tools/visit.py /package/deployments/go2/places.json out         # terminal C
```

`rbnx caps` lists every capability that is up. If a device is missing there, its name or manifest is wrong. [RViz](robonix-services.md#rviz) shows whether the outline, the laser and the frames fit.
