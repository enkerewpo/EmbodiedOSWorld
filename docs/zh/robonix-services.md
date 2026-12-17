# 在仿真机器人上运行 Robonix 服务

[Robonix](https://github.com/syswonder/robonix) 是面向具身智能的智能体操作系统。其建图、导航和机械臂服务无需修改源码，即可在本项目的仿真机器人上运行。在获得真实机器人之前，可先在建筑或街道场景中测试导航和抓取方法。

## 组成 {#parts}

| 部分 | 仓库 | 功能 |
| --- | --- | --- |
| Robonix 服务 | [建图](https://github.com/syswonder/service-map-rbnx)、[导航](https://github.com/syswonder/service-navigation-rbnx)、[机械臂操作](https://github.com/syswonder/service-arm-manipulation-rbnx) | slam_toolbox 建图、Nav2 导航、机械臂避障运动 |
| 仿真设备 | [primitive-embodiedosworld-rbnx](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx) | 按 Robonix 的能力约定提供底盘、激光雷达、IMU、GNSS、相机、机械臂和夹爪 |
| 通信 | [ROS 2 桥接](ros2.md) | 话题和动作 |
| 仿真世界 | EmbodiedOSWorld | 物理仿真、图像、指令、故障和评分 |

EmbodiedOSWorld 不包含任何与 Robonix 相关的代码，其他系统可通过相同的话题接入。

## 运行步骤 {#run}

需要安装 Docker 和 [`uv`](https://docs.astral.sh/uv/) 的 Linux 系统，以及 Robonix 的 `dev` 分支。编译 Robonix 需要 Rust 和[若干系统软件包](https://github.com/syswonder/robonix/tree/dev#command-line)。1.1.0 发布版缺少所需组件，无法使用。

```sh
git clone --recursive -b dev https://github.com/syswonder/robonix.git
(cd robonix && make install)
```

随后获取仿真平台和设备软件包，并完成构建。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
git clone https://github.com/enkerewpo/primitive-embodiedosworld-rbnx.git
(cd EmbodiedOSWorld && uv sync)
cd primitive-embodiedosworld-rbnx
export ROS_DOMAIN_ID=42
export VLM_BASE_URL=http://127.0.0.1:9/v1 VLM_API_KEY=none VLM_MODEL=none
(cd deployments/library && rbnx build -f robonix_manifest.yaml)
```

Robonix 启动时要求提供模型地址。导航不使用模型，在需要以自然语言下达任务之前，三个 `VLM_` 变量可填写任意值。

随后使用三个终端，各终端均须设置上述四个变量。

**终端 A** 运行仿真。

```sh
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library.episode.json head_camera
```

相机图像由显卡实时渲染。没有显卡时，可在命令前加上 `EOW_RENDERER=classic`，画面较为简单。

**终端 B** 在终端 A 提示机器人就绪后启动 Robonix。

```sh
cd deployments/library && rbnx boot -f robonix_manifest.yaml
```

**终端 C** 控制机器人依次前往 `places.json` 中的地点，并将地图、耗时和位姿写入 `out`。

```sh
scripts/python.sh /package/tools/visit.py /package/deployments/library/places.json out
```

支持的机器人以及机械臂、机器狗和底盘的配置方法见[为 Robonix 配置机器人本体](robonix-robots.md)。街道场景、机械臂、自有服务的接入方法和故障排查见[软件包手册](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/README.zh-CN.md)。

## 在 RViz 中查看 {#rviz}

`sim/rviz.sh` 启动 RViz，显示地图、Nav2 的全局和局部代价地图以及坐标系。机器人不是 `tiago` 时，需在命令末尾加上机器人名称。

```sh
sim/rviz.sh map      # 地图、全局代价地图和规划路径
sim/rviz.sh robot    # 局部代价地图、激光和头部相机
sim/rviz.sh cloud    # 三维激光雷达点云
sim/rviz.sh tf       # 机器人的坐标系
```

<figure>
<Clip name="robonix-rviz-map" label="RViz 俯视图：机器人行驶时图书馆地图逐步扩展，叠加全局代价地图和规划路径" />
<figcaption>slam_toolbox 构建的地图与 Nav2 全局代价地图，绿色为规划路径，红色为激光</figcaption>
</figure>

<figure>
<Clip name="robonix-rviz-robot" label="RViz 跟随视图：局部代价地图随 TIAGo 移动，左上角为头部相机图像" />
<figcaption>Nav2 局部代价地图，范围为 TIAGo 周围 5 × 5 m，左上角为头部相机图像</figcaption>
</figure>

<figure>
<Clip name="robonix-rviz-go2" label="RViz 跟随视图：机器狗 Go2 在图书馆中行走，周围为局部代价地图" />
<figcaption>Go2 的局部代价地图</figcaption>
</figure>

<figure>

![RViz 中的 TIAGo，标注底盘、激光雷达、躯干、机械臂、末端和相机的坐标系](https://embodiedos.world/media/robonix-rviz-tf.webp)

<figcaption>TIAGo 的坐标系</figcaption>
</figure>

`map` 到 `odom` 的变换由建图服务发布，其余变换由桥接程序发布：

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

代价地图中，粉色为障碍物，浅蓝色表示机器人中心位于该处时会发生碰撞，由红到蓝表示代价随距离增大而降低。

## 建图与导航 {#navigation}

TIAGo 启动时没有地图。行驶过程中，slam_toolbox 根据激光数据建图，Nav2 在已建成的部分上规划路径。下图为其中一次运行得到的地图和机器人的行驶轨迹。

<figure>

![图书馆地图，以及机器人从大厅出发，经咖啡厅、门厅和阅览室返回大厅的轨迹](https://embodiedos.world/media/robonix-library.webp)

<figcaption>室内：图书馆</figcaption>
</figure>

<figure>

![街道地图，以及机器人经过人行横道和花园小径前往咖啡馆、快递柜并返回的轨迹](https://embodiedos.world/media/robonix-street.webp)

<figcaption>室外：经人行横道和花园前往咖啡馆与快递柜，灰色为未观测区域</figcaption>
</figure>

每段行驶结束时，将机器人的位置与仿真中的真实位置进行比较。

| 测试 | 运行次数 | 到达地点数 | 单次行驶距离 | 与目标的距离 | 地图定位误差 |
| --- | --- | --- | --- | --- | --- |
| 图书馆 | 2 | 12/12 | 48 m | 22–24 cm | 小于 1 mm |
| 街道 | 2 | 14/14 | 41 m | 23–25 cm | 1 cm |
| 图书馆，Go2 | 1 | 6/6 | 48 m | 14–25 cm | 1–9 cm |
| 图书馆，Go2 + PiPER | 1 | 6/6 | 48 m | 13–22 cm | 1–2 cm |
| 图书馆，里程计每秒漂移 2 cm | 1 | 5/6 | 47 m | 25–27 cm | 2–8 cm |

本部署中，Nav2 的到达判定条件为距离目标 25 cm 以内、朝向偏差 14° 以内，机器人满足条件即停止，表中与目标的距离由此产生。

搭载机械臂的 Go2 机身较长，无法在书架之间原地掉头。此前两次运行中，导航服务均在该处停止。现已在 `places.json` 中将该处的目标朝向改为驶入方向。

除最后一项外，各项测试的里程计均无误差。最后一项测试加入了 [`drift` 事件](events.md)，里程计误差达到 36–76 cm，slam_toolbox 将地图定位误差控制在 8 cm 以内。其中一段行驶由导航服务主动取消，原因是该服务检测到机器人持续旋转而未接近目标。

室外测试中有两点需要注意：

- **分段设置目标。** Nav2 不会在机器人尚未观测的区域内规划路径。首次测试的路线包含此类目标，因此未能完成。
- **关闭三维激光雷达。** 街道场景包含 17,000 余个几何体，16 线激光雷达的计算开销过大，可设置 `EOW_POINTS=false` 将其关闭。建图和导航使用二维激光扫描。

## 三维激光雷达与视觉回环 {#rtabmap}

在任务文件中设置 `"lidar": "mid360"` 后，机器人搭载 Livox Mid-360：每秒扫描 10 次，每次 20,000 个点，垂直视场为 −7° 至 52°，各次扫描的方向互不重复。建图服务中的 [RTAB-Map](https://github.com/introlab/rtabmap) 同时使用点云和头部相机图像。

```sh
# 终端 A：仿真
sim/start.sh ../EmbodiedOSWorld/examples/ros2/library_mid360.episode.json head_camera

# 终端 B：首次运行前先构建
cd deployments/library
rbnx build -f robonix_manifest.mid360.yaml
rbnx boot -f robonix_manifest.mid360.yaml

# 终端 D：RViz
sim/rviz.sh cloud
```

<figure>
<Clip name="robonix-rviz-cloud" label="RViz 跟随视图：Mid-360 点云按高度着色，叠加在 RTAB-Map 构建的地图上" />
<figcaption>Mid-360 点云（按高度着色）与 RTAB-Map 据此构建的地图</figcaption>
</figure>

该任务中，机器人的里程计每秒漂移 0.5 cm。在两次运行中，TIAGo 均到达全部六个地点。RTAB-Map 能够识别曾经到过的位置：第一次运行中，地图的约束有 53 条来自视觉回环，236 条来自邻近的激光扫描。停车位置与目标相距 12–37 cm，地图定位误差为 9–14 cm。定位误差大部分在开始时已存在，原因是里程计在建图启动前即已漂移。

建图参数见 [`config/rtabmap_params.yaml`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/library/config/rtabmap_params.yaml)。为其他机器人配置 Mid-360 的方法见[更换本体或激光雷达](robonix-robots.md#change)。

## 机械臂运动 {#arm}

机械臂服务根据目标位姿求解关节角度，规划避开桌面和墙壁的路径，并将轨迹发送至机器人。测试在 Panda 和 TIAGo 前方各随机选取 20 个位姿，在其余机器人前方各选取 8 个。

| 机器人 | 到达数 | 与目标的距离 | 单次运动耗时 |
| --- | --- | --- | --- |
| Panda（桌面） | 19/20 | 0.01–0.49 mm | 1.4–3.7 s |
| UR5e（桌面） | 8/8 | 0.01–0.48 mm | 1.2–2.7 s |
| Gen3（桌面） | 8/8 | 0.01–0.42 mm | 1.2–3.0 s |
| xArm7（桌面） | 8/8 | 0.04–0.51 mm | 1.2–3.4 s |
| PiPER（桌面） | 8/8 | 0.00–0.02 mm | 1.4–3.7 s |
| TIAGo | 12/20 | 0.08–2.1 mm | 1.5–2.8 s |
| Go2 + PiPER | 5/8 | 0.06–0.39 mm | 2.2–9.2 s |

其余位姿因未找到无碰撞的可行解而被服务拒绝，机械臂未执行运动。

## 以 Python 步骤完成完整任务 {#python}

Robonix 的方案可包含以 Python 编写的步骤。变量在步骤之间保留，因此可在一个步骤中测量，在下一个步骤中使用结果。以下方案用于整理桌面。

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

[`look.py`](https://github.com/enkerewpo/primitive-embodiedosworld-rbnx/blob/main/deployments/table/tidy/look.py) 获取彩色图像和深度，按颜色定位积木，并定义函数 `put`，由其调用机械臂服务和夹爪。最后一步重新观察桌面，若有积木不在篮中则判为失败。

<figure>
<Clip name="robonix-tidy" label="Panda 机械臂将蓝色和黄色积木放入篮子，杯子保持原位" />
<figcaption>运行记录，事后以 Blender 渲染，播放速度为 4 倍</figcaption>
</figure>

四个步骤全部成功，共用时 46 s，并通过该测试的 BDDL 目标检查：两个积木均在篮中，杯子未被移动。另一方案收起机械臂，前往图书馆的三个地点，并将各处拍摄的图像合成一张，用时 50 s。

两个方案均为人工编写，用于验证接口，未使用语言模型，因此不反映模型的规划能力。`run_python` 目前仍在 Robonix 的[合并请求](https://github.com/syswonder/robonix/pull/378)中。由模型完成任务的示例见[将瓶子放入冰箱](robonix.md)。

## 目前的限制 {#limits}

- Robonix 的室外定位和导航服务依赖尚未并入主分支的能力约定，如 RTK 接收机状态，因此暂不支持。室外测试使用上述服务。
- 每个仿真实例仅支持一台机器人。
- Robonix 和桥接程序须在 Linux 上运行。
