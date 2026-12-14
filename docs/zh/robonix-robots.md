# 为 Robonix 配置机器人本体

EmbodiedOSWorld 的全部机器人均可接入 Robonix 的服务。所有机器人共用 [primitive-embodiedosworld-rbnx](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx) 一个仓库和同一组设备软件包，每种机器人对应 `deployments` 下的一个目录，目录中仅包含配置文件。部署目录的格式与真实机器人一致，清单中包含 [Robonix 机器人目录](https://packages.robonix.ai/robots/)所需的信息。

## 支持的本体 {#robots}

| 机器人 | 类型 | 设备 | 已运行的 Robonix 服务 | 部署目录 |
| --- | --- | --- | --- | --- |
| PAL TIAGo | 带机械臂的轮式底盘 | 底盘、激光雷达、IMU、GNSS、相机、机械臂、夹爪 | 建图、导航、机械臂操作 | [`library`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/library) |
| Unitree Go2 | 机器狗 | 底盘、激光雷达、IMU、GNSS、相机 | 建图、导航 | [`go2`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/go2) |
| Unitree Go2 + AgileX PiPER | 带机械臂的机器狗 | 底盘、激光雷达、IMU、GNSS、相机、机械臂、夹爪 | 建图、导航、机械臂操作 | [`go2_piper`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/go2_piper) |
| Franka Panda | 固定机械臂 | 相机、机械臂、夹爪 | 机械臂操作 | [`table`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/table) |
| Universal Robots UR5e | 固定机械臂 | 相机、机械臂、夹爪 | 机械臂操作 | [`ur5e`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/ur5e) |
| Kinova Gen3 | 固定机械臂 | 相机、机械臂、夹爪 | 机械臂操作 | [`gen3`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/gen3) |
| UFACTORY xArm7 | 固定机械臂 | 相机、机械臂、夹爪 | 机械臂操作 | [`xarm7`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/xarm7) |
| AgileX PiPER | 固定机械臂 | 相机、机械臂、夹爪 | 机械臂操作 | [`piper`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/tree/main/deployments/piper) |

## 更换本体或激光雷达 {#change}

在仿真中更换本体只需指定名称。`EOW_ROBOT` 替换任务文件中的机器人，同名部署目录向 Robonix 描述该机器人。以下命令启动桌面场景中的 UR5e：

```sh
# 终端 A
EOW_ROBOT=ur5e sim/start.sh ../EmbodiedOSWorld/examples/ros2/table.episode.json external wrist

# 终端 B
cd deployments/ur5e
rbnx build -f robonix_manifest.yaml
rbnx boot -f robonix_manifest.yaml
```

部署目录由 `tools/deployment.py` 生成。该脚本从仿真中读取关节、末端、相机、夹爪、外形轮廓和桌面位置。修改机器人或加入[自定义机器人](robots.md)后，重新运行即可：

```sh
uv run --project ../EmbodiedOSWorld --with pyyaml tools/deployment.py go2 deployments/my_go2 --lidar mid360
```

`--lidar mid360` 针对 Livox Mid-360 配置 RTAB-Map，启动仿真时须同时设置 `EOW_LIDAR=mid360`。

以下各节说明部署目录中各文件的写法，供手动修改时参考。

## 部署目录的文件 {#files}

| 文件 | 内容 | 机械臂 | 机器狗或底盘 |
| --- | --- | :---: | :---: |
| `robonix_manifest.yaml` | 启动哪些设备和服务，以及各自的参数 | 需要 | 需要 |
| `soma.yaml` | 本体描述：组成部件、尺寸和各部件的能力 | 需要 | 需要 |
| `<robot>.urdf` | 连杆和关节 | 需要 | 需要 |
| `config/nav2_params.yaml`、`config/navigate.xml` | Nav2 的外形轮廓、速度和代价地图参数 | | 需要 |
| `config/workcell.yaml` 及 `camera.json`、`home.json`、`places.json` | 机械臂服务的工作空间、命名位姿和误差范围 | 需要 | |

## 1. 导出 URDF {#urdf}

启动该机器人的仿真后执行以下命令，保存桥接程序发布的机器人描述。

```sh
docker exec eow_ros2 bash -c 'source /opt/ros/humble/setup.bash && ros2 param get --hide-type /robot_state_publisher robot_description' > my_robot.urdf
```

该文件以长方体近似外形，用于碰撞检测。`uv run eow urdf go2 my_folder` 可导出带有真实网格的版本，供 RViz 显示。

## 2. 列出设备 {#manifest}

`robonix_manifest.yaml` 中每个条目对应一个设备。`name` 即提供方标识，服务参数和 `soma.yaml` 均通过该名称引用设备。

```yaml
name: embodiedosworld-go2
catalog:                     # Robonix 机器人目录所需的信息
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

| 本体 | 需要列出的清单 |
| --- | --- |
| 底盘或机器狗 | `chassis`、`lidar`、`imu`、`gnss`、`camera` |
| 机械臂 | `arm`、`gripper`、`robot_description`、`camera` |
| 两者兼有 | 全部 |

多数设备无需填写 `config`。以下参数因机器人而异：

| 设备 | 参数 | 默认值 | 含义 |
| --- | --- | --- | --- |
| `chassis` | `linear_m_s`、`angular_rad_s` | 0.3、0.6 | `chassis/move` 能力的线速度和角速度 |
| `camera` | `camera` | `head` | 可选 `head`、`wrist`、`external` |
| `camera` | `streams` | `true` | 服务选用第一个提供话题的相机，因此其余相机均应设为 `false` |
| `gripper` | `max_width_m` | 0.08 | 夹爪最大开口，各机器人的数值见[机器人](robots.md) |
| `gripper` | `force_n`、`max_force_n` | 20、70 | 默认夹持力和最大夹持力 |
| `robot_description` | `surroundings` | 无 | 机械臂需避开的固定物体，如桌面，以长方体表示 |
| `robot_description` | `max_velocity_rad_s`、`max_acceleration_rad_s2` | 1、2 | 全速时的关节速度和加速度 |

全部参数见 [`config.spec`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/config.spec)。

## 3. 编写 soma.yaml {#soma}

Soma 是 Robonix 中描述本体的组件。服务从中读取外形轮廓，规划模型从中了解各部件的能力。以下为 Go2 的配置，有删减：

```yaml
urdf:
  path: ./go2.urdf
  root_link: base_link
  model_name: go2

robot:
  id: eow_go2
  display_name: "Go2 in EmbodiedOSWorld"
  family: quadruped          # 或 manipulator、mobile_manipulator
  root_part: base            # 下方某个部件的 id
  footprint:                 # 俯视轮廓，单位为米
    base_frame: base_link
    points: [[0.36, -0.2], [0.36, 0.2], [-0.36, 0.2], [-0.36, -0.2]]
  passable_door_width_m: 0.6
  exports:                   # 整机的能力
    - provider_id: nav2      # robonix_manifest.yaml 中条目的 name
      capabilities:
        - { path: robonix/service/navigation/navigate, description: "Walk to a place in the map frame." }
  components:                # 各部件，分别对应 URDF 中的一个连杆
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

- `provider_id` 须与 `robonix_manifest.yaml` 中的 `name` 一致。
- `urdf_link` 须为 URDF 中已有的连杆。
- 固定机械臂无需填写 `footprint`，其部件为 `arm`、`gripper` 和相机。
- 仅列出允许规划模型调用的能力。服务所需的其他能力由服务自行查找。

## 4. 配置服务 {#services}

### 建图 {#mapping}

```yaml
  - name: mapping
    url: https://github.com/syswonder/service-map-rbnx
    branch: main
    config:
      algo: slam_toolbox
      use_sim_time: true
      sensor_providers: { lidar2d: lidar, odom: chassis }
```

| 参数 | 含义 |
| --- | --- |
| `algo` | 二维激光使用 `slam_toolbox`，三维激光雷达或彩色深度相机使用 `rtabmap` |
| `sensor_providers` | 提供激光和里程计的设备 |
| `occupancy_sources`、`params_file` | 仅用于 `rtabmap`：障碍物的数据来源，以及 [RTAB-Map 参数文件](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/library/config/rtabmap_params.yaml) |
| `use_sim_time` | 仿真中须设为 `true` |
| `map_mode`、`map_id` | 设为 `localization` 并指定已保存地图的标识，可在已有地图中定位 |
| `slam_toolbox_params` | `min_travel_m`（0.1）、`min_heading_rad`（0.1）、`loop_search_m`（2.5）和 `scan_buffer`（30） |

使用三维激光雷达和视觉回环时，将点云和头部相机提供给 RTAB-Map：

```yaml
      algo: rtabmap
      sensor_providers: { lidar3d: lidar, rgb: head_camera, depth: head_camera, odom: chassis }
      occupancy_sources: [lidar]
      params_file: config/rtabmap_params.yaml
```

### 导航 {#nav}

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

指定 `depth` 后，相机可补充激光无法观测的障碍物，如桌面。更换机器人时，需修改 `nav2_params.yaml` 中的以下参数：

| 参数 | TIAGo | Go2 |
| --- | --- | --- |
| 两份代价地图中的 `footprint` | 0.56 × 0.74 m，含收拢的机械臂 | 0.72 × 0.40 m |
| `max_vel_x` 及速度平滑器的 `max_velocity` | 0.40 m/s | 0.40 m/s |
| `max_vel_theta` | 1.0 rad/s | 1.0 rad/s |
| 局部和全局的 `inflation_radius` | 1.50 m、0.55 m | 相同 |
| `xy_goal_tolerance`、`yaw_goal_tolerance` | 0.25 m、0.25 rad | 相同 |

以 `__ROBONIX_` 开头的占位符应保留原样，服务启动时会将其替换为相应设备的话题。

### 机械臂操作 {#arm}

```yaml
  - name: arm_manipulation
    url: https://github.com/syswonder/service-arm-manipulation-rbnx
    branch: main
    config:
      arm_provider_id: arm
      robot_description_provider_id: robot_description
      workcell_path: config/workcell.yaml
```

| `workcell.yaml` 中的参数 | 含义 |
| --- | --- |
| `frame_id` | 所有位姿的坐标系，此处为 `base_link` |
| `named_poses` | `move_to_named` 使用的命名位姿，包括关节角度和末端位姿 |
| `workspace_m` | 末端允许进入的长方体区域的两个顶点 |
| `maximum_speed_scale` | 允许使用的关节速度比例，最大为 1 |
| `position_tolerance_m`、`orientation_tolerance_deg` | 到位的位置和角度误差范围 |
| `calibration_path`、`ready_pose_path`、`place_locations_path` | 相机位姿、准备位姿和放置位置 |

## 5. 启动 {#start}

编写包含相应 `robot` 和 `scene` 的[任务文件](recording.md)，或复制 `examples/ros2` 中的文件，然后按照 [Robonix 服务](robonix-services.md#run)中的三个终端启动。以 Go2 为例：

```sh
(cd deployments/go2 && rbnx build -f robonix_manifest.yaml)                                # 仅需一次
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library_go2.episode.json head_camera         # 终端 A
cd deployments/go2 && rbnx boot -f robonix_manifest.yaml                                   # 终端 B
scripts/python.sh /package/tools/visit.py /package/deployments/go2/places.json out         # 终端 C
```

`rbnx caps` 列出所有已启动的能力。若缺少某个设备，应检查其名称和清单。外形轮廓、激光和坐标系是否正确，可在 [RViz](robonix-services.md#rviz) 中查看。
