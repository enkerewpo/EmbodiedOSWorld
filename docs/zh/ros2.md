# ROS 2

EmbodiedOSWorld 的机器人提供 ROS 2 接口。导航、建图和机械臂软件可沿用其在真实机器人上使用的话题和动作直接接入，指令变更、故障注入和评分机制保持不变。

## 启动 {#start}

需要安装 Docker 的 Linux 系统，已安装的 [EmbodiedOSWorld](setup.md)，以及[克隆的仓库](setup.md#clone)，以下命令均在该仓库中运行。桥接程序在容器中运行，无需在本机安装 ROS 2。

**1. 构建桥接镜像**（仅需一次）

```sh
docker build -f ros2/Dockerfile -t embodiedosworld-ros2 .
```

**2. 启动测试。** TIAGo 位于图书馆大厅。

```sh
eosworld serve examples/ros2/library.episode.json out/library
```

**3. 启动桥接程序。** 待第一个终端打印 `Listening` 后，在第二个终端执行：

```sh
docker run --rm -it --network host --ipc host embodiedosworld-ros2
```

**4. 查看话题并发送命令。** 在第三个终端中使用本机的 ROS 2，或在同一镜像内执行：

```sh
ros2 topic list
ros2 topic pub --rate 10 /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.3}}"
```

机器人随即开始行驶。测试结束后，记录和评分保存在 `out/library`。

[`examples/ros2/`](../../examples/ros2) 提供三个测试文件：

| 测试文件 | 机器人与场景 |
| --- | --- |
| `library.episode.json` | TIAGo，图书馆，包括大厅、咖啡厅、阅览室和工作间 |
| `street.episode.json` | TIAGo，路口，周围有花园、咖啡馆和办公楼 |
| `table.episode.json` | Panda 机械臂，桌面上有积木、杯子和篮子 |

复制后修改 `robot` 和 `scene` 即可更换机器人和场景。Go2（含或不含机械臂）使用相同的话题。

## 发布的话题 {#topics}

| 话题 | 类型 | 示例中的频率 |
| --- | --- | --- |
| `/clock` | `rosgraph_msgs/Clock` | 50 Hz |
| `/tf`、`/tf_static` | `tf2_msgs/TFMessage` | 50 Hz |
| `/joint_states` | `sensor_msgs/JointState` | 50 Hz |
| `/odom` | `nav_msgs/Odometry` | 50 Hz |
| `/imu/data` | `sensor_msgs/Imu` | 50 Hz |
| `/gnss/fix`（仅限设置了地理位置的场景） | `sensor_msgs/NavSatFix` | 50 Hz，定位结果每秒更新 10 次 |
| `/scan`，720 束，量程 12 m | `sensor_msgs/LaserScan` | 10 Hz |
| `/points`，16 线，量程 40 m，或 [Livox Mid-360](robonix-services.md#rtabmap) | `sensor_msgs/PointCloud2` | 10 Hz |
| `/camera/<name>/color/image_raw` | `sensor_msgs/Image` | 5 Hz，桌面示例为 1 Hz |
| `/camera/<name>/depth/image_raw`，单位为米 | `sensor_msgs/Image` | 同上 |
| `/camera/<name>/color/camera_info` | `sensor_msgs/CameraInfo` | 随每帧图像发布 |
| `/arm_controller/controller_state` | `control_msgs/JointTrajectoryControllerState` | 50 Hz |
| `/gripper_controller/joint_states`，夹爪开口，单位为米 | `sensor_msgs/JointState` | 50 Hz |
| `/robot_description` | `std_msgs/String`，URDF | 一次 |
| `/robot_description_semantic` | `std_msgs/String`，SRDF，列出不会相互接触的连杆 | 一次 |
| `/instruction` | `std_msgs/String`，JSON，包含任务、版本号和文本 | 指令下达、变更或取消时 |

无底盘的机械臂不发布 `/odom`、`/scan`、`/points` 和 `/imu/data`。频率由[测试文件](recording.md)中的 `decision_ticks` 和 `camera_ticks` 决定。

## 接收的命令 {#commands}

| 名称 | 类型 | 含义 |
| --- | --- | --- |
| `/cmd_vel` | `geometry_msgs/Twist` | 底盘速度，有效期为 0.5 s 仿真时间，需持续发送 |
| `/arm_controller/follow_joint_trajectory` | 动作 `control_msgs/FollowJointTrajectory` | 机械臂轨迹，路径点之间的插值方式与 `ros2_control` 相同 |
| `/head_controller/follow_joint_trajectory`、`/torso_controller/follow_joint_trajectory` | 同上 | TIAGo 的头部和躯干，直接运动至最后一个路径点 |
| `/gripper_controller/gripper_cmd` | 动作 `control_msgs/GripperCommand` | `position` 为开口宽度（米），`max_effort` 为单指夹持力（牛顿） |

超出关节限位的轨迹将被拒绝。机械臂因受阻或轨迹过快而未能到位时，动作以 aborted 状态结束，并返回原因。

## 坐标系与时间 {#frames}

`odom`、`base_footprint` 和 `base_link` 由桥接程序发布，连杆和相机坐标系由机器人描述推导得出。图像采用光学坐标系，如 `head_optical_frame`，其 z 轴指向前方。桥接程序不发布 `map`，该坐标系由定位模块提供。

节点须将 `use_sim_time` 设为 `true`。桥接程序默认使仿真与现实时间同速。若计算机性能允许，`rate:=2.0` 可将上限提高至两倍。性能不足时仿真时间相应变慢，以 `/clock` 为准的节点不受影响。

默认情况下里程计无误差。可在测试文件中加入 [`drift` 事件](events.md)，以检验定位模块能否修正漂移。

## 参数 {#settings}

以下参数用于 `ros2 launch embodiedosworld_ros2 bridge.launch.py`。

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `address` | `localhost:50051` | `eosworld serve` 的监听地址 |
| `rate` | `1.0` | 仿真速度上限，即每秒现实时间对应的仿真秒数 |
| `cameras` | 无 | 在默认相机之外启用的相机，如 `['head_camera']` |
| `points` | `true` | 设为 `false` 时不发布 `/points`，该传感器在大型室外场景中开销较大 |

```sh
docker run --rm -it --network host --ipc host embodiedosworld-ros2 bash -c \
  "source /eow/ros2/install/setup.bash && ros2 launch embodiedosworld_ros2 bridge.launch.py cameras:=\"['head_camera']\""
```

桥接程序已在 ROS 2 Humble 上测试。其[源代码](../../ros2/embodiedosworld_ros2)为一个小型 Python 软件包，通过 [gRPC](interface.md) 与仿真通信，也可在自有工作空间中构建。

## 运行 Nav2、SLAM 和机械臂规划 {#services}

[Robonix 服务](robonix-services.md)可通过该接口直接运行：slam_toolbox 负责建图，Nav2 控制机器人在图书馆和街道中行驶，机械臂服务负责避障规划。具体步骤和运行结果见该页面。

单独使用 Nav2 时，采用以下设置：

```yaml
robot_base_frame: base_link
odom_topic: /odom
scan_topic: /scan
use_sim_time: true
```

## 与其他支持 ROS 2 的仿真器比较 {#compare}

仿真器支持 ROS 2 并非新功能，多个项目在这方面的支持更为完整。下表依据各项目 2026 年 12 月 14 日的文档整理。

| | 连接方式 | 文档列出的传感器 | 文档列出的 ROS 2 版本 |
| --- | --- | --- | --- |
| **EmbodiedOSWorld** | 独立于仿真的桥接程序 | 彩色与深度相机、二维与三维激光雷达、IMU、GNSS | Humble |
| [Isaac Sim](https://docs.isaacsim.omniverse.nvidia.com/latest/ros2_tutorials/index.html) | 仿真器内置桥接，提供 Nav2 和 MoveIt 2 教程 | 彩色与深度相机、激光雷达、IMU | Humble、Jazzy |
| [Gazebo](https://github.com/gazebosim/ros_gz) | 官方桥接，按话题配置 | 彩色与深度相机、激光雷达、IMU、GNSS、磁力计 | Humble、Jazzy、Kilted、Lyrical、Rolling |
| [Webots](https://github.com/cyberbotics/webots_ros2) | 官方软件包，为 Webots 设备提供驱动 | Webots 提供的设备 | – |
| [mujoco_ros2_control](https://github.com/ros-controls/mujoco_ros2_control) | 将 MuJoCo 作为 `ros2_control` 的硬件接口 | 彩色与深度相机、激光雷达 | Humble、Jazzy、Lyrical、Rolling |
| [O3DE](https://github.com/o3de/o3de-extras/tree/development/Gems/ROS2) | 无需桥接，仿真程序本身即为 ROS 2 节点 | 相机、激光雷达、IMU、GNSS、接触传感器 | Humble、Iron |
| [CARLA](https://carla.readthedocs.io/en/latest/ecosys_ros/) | 服务器内置，或使用桥接 | 彩色与深度相机、激光雷达、毫米波雷达、IMU、GNSS | – |

在 Habitat-Lab、ManiSkill3、RoboCasa、LIBERO-Pro2.0、Genesis 和 MuJoCo Playground 的代码中未检索到 ROS 2 相关内容。

**本项目的特点。** 机器人可在同一场景中穿过街道、进入建筑并在桌前操作，全程使用同一组话题。执行过程中，新指令通过 `/instruction` 下达，传感器可在设定时刻失效，评分以仿真毫秒为单位逐步进行。运行无需显卡。

**其他项目的优势。** Gazebo 和 `mujoco_ros2_control` 可运行用户自有的 `ros2_control` 控制器；本项目的控制器属于仿真的一部分，仅话题和动作接口与之一致。Isaac Sim 采用光线追踪模拟激光雷达，CARLA 提供毫米波雷达和交通流。本项目的桥接程序每次仅支持一台机器人，且须在 Linux 上运行；仿真本身也可在 Windows 和 macOS 上运行。
