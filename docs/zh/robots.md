# 机器人

EmbodiedOSWorld 提供八种机器人：五种固定机械臂、一种[移动操作机器人](#pal-tiago)、一只[机器狗](#unitree-go2)和一只[带机械臂的机器狗](#with-an-arm)。用户程序通过[同一套接口](hardware.md)控制它们，其他语言的系统通过同一种[连接方式](connect.md)控制它们。两种方式获得的数据均与真实机器人的报告一致：关节位置、工具位置、夹爪宽度、里程计和带深度的相机图像。

| 机器人 | 测试文件中的名称 | 关节数 | 夹爪开口 | 移动方式 |
| --- | --- | ---: | ---: | --- |
| Franka Panda | `panda` | 7 | 80 mm | 不可移动 |
| PAL TIAGo | `tiago` | 7 | 90 mm | 轮式：可通过坡道和电梯 |
| Universal Robots UR5e | `ur5e` | 6 | 85.4 mm | 不可移动 |
| Kinova Gen3 | `gen3` | 7 | 85.4 mm | 不可移动 |
| UFACTORY xArm7 | `xarm7` | 7 | 88.9 mm | 不可移动 |
| AgileX PiPER | `piper` | 6 | 70 mm | 不可移动 |
| 宇树 Go2 | `go2` | 12 | 无 | 腿式：可通过路缘、台阶和楼梯 |
| 宇树 Go2 + AgileX PiPER | `go2_piper` | 12 + 6 | 70 mm | 腿式，还可开门、乘电梯 |

## 各机器人的作业高度 {#height}

可移动且带机械臂的机器人有两种，触及的高度不同，应按任务选派。

| 机器人 | 抓取与按键高度 | 可取用的快递柜格口 |
| --- | --- | --- |
| `tiago` | 离地 0.3 至 1.6 m | 全部 16 个 |
| `go2_piper` | 离地 0.4 至 1.0 m | 11 号和 15 号 |

机器狗无法按下快递柜的 1 至 8 号键，机械臂长度也不足以触及上面两层；对最下层的包裹，则无法将其提起并放入背部托盘。TIAGo 取最上层的包裹时升高躯干、手部上倾，取最下层的包裹时降低躯干、手部下倾。

程序可通过 `uv run eow assets` 读取上述限制，字段为 `robots` 下的 `hand_height_m`。不带机械臂的机器人和固定在桌面上的机械臂，该值为 `null`。

## Franka Panda {#franka-panda}

<Plate clip="real" alt="Panda 在厨房中抓起红色马克杯" caption="Panda 抓起马克杯" />

默认机器人，[第一次测试](first-episode.md)使用该机器人。两根手指沿直线开合，便于估算抓取宽度。它配有一个外部相机和一个腕部相机。

## PAL TIAGo {#pal-tiago}

<Plate clip="table" alt="TIAGo 将方块放到花园桌上" caption="TIAGo 将方块放到花园桌上" />

它以轮子行驶，适用于需要跨房间的任务，例如[将方块送到室外](scenes.md#indoors-to-outdoors)。底盘的前进速度最高为 0.45 m/s，转向速度最高为 1.5 rad/s。里程计以机器人初始站立位置为零点。

车轮做了简化：底盘按给定的速度运动，不会打滑。

## Universal Robots UR5e {#universal-robots-ur5e}

<Plate clip="stack" alt="UR5e 将一个杯子叠放在另一个杯子上" caption="装有 Robotiq 2F-85 的 UR5e" />

六关节工业机械臂。Robotiq 2F-85 的手指由连杆带动向内摆动，因此闭合时指尖略微前移。

## Kinova Gen3 {#kinova-gen3}

<Plate clip="mug" alt="Gen3 将马克杯提到台面上方" caption="装有 Robotiq 2F-85 的 Gen3" />

七个关节中有四个可无限旋转。这些关节的目标角度限制在 ±4π 以内。

## UFACTORY xArm7 {#ufactory-xarm7}

<Plate clip="bowl" alt="xArm7 将杯子放入木碗" caption="使用自带夹爪的 xArm7" />

具有七个关节，夹爪开口在固定机械臂中最大。

## AgileX PiPER {#agilex-piper}

<Plate photo="piper" alt="PiPER 立于垫座上，旁边是杯子" caption="垫座上的 PiPER" />

小型六关节机械臂。它安装在垫座上，工作范围比其他机器人更靠近底座。

## 宇树 Go2 {#unitree-go2}

<Plate photo="go2" alt="宇树 Go2 走上办公楼门口的台阶" caption="宇树 Go2 走上办公楼入口台阶" />

<Plate clip="stairs" alt="Go2 爬上办公楼楼梯的侧视图" caption="Go2 上二楼" />

机器狗，可在户外行走，通过路缘并上下楼梯。程序给出前进、侧移和转向的速度，由机器狗自行将脚落在台阶上。它的头部还配有一个相机。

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

以下示例爬到二楼，再走下来。

```sh
uv run python examples/street/go2_stairs.py
```

该步态由项目自行训练，训练使用多种尺寸的楼梯，台阶高度最高约 20 cm。[权重](#gait-weights)随代码一并提供。步态从仿真器读取机器狗周围地面的高度，真实机器人需要深度相机或激光雷达才能获得这一信息。行走速度应为 0.3 至 0.8 m/s。

## 宇树 Go2 + AgileX PiPER {#with-an-arm}

<Plate clip="dog_errand" alt="带机械臂的 Go2 开门、下楼、从快递柜取出包裹、乘电梯，并将包裹放到桌上" caption="同一次运行的几个片段，正常速度" />

`go2_piper` 是背部装有松灵 PiPER 机械臂和一个小托盘的 Go2。它可压下把手开门、按下按钮、乘电梯，并搬运小包裹。

```sh
uv run python examples/street/go2_delivery.py
```

在该示例中，机器狗从三楼的房间出发，走楼梯下楼，到街边的快递柜取出包裹，再乘电梯上楼，并将包裹放到桌面。全程约 300 仿真秒。

所有动作均依靠接触和摩擦完成，关节范围和力矩均不超过两家厂商给出的限值。以下几处比真实楼宇更容易：

- 把手、按钮和包裹的位置，以及地面高度，均由仿真器提供。真实机器人需要通过相机自行找到这些信息。路线写在示例中。
- 包裹是重 350 g 的窄盒，夹爪的开口为 7 cm。
- 包裹放在 15 号格口，处于机器狗[可触及的高度](#height)。
- 电梯内增设了一块面板，按钮高度为 1.0 m。无障碍规范为方便轮椅使用者，限制了电梯按钮的高度，美国的上限为 1.22 m。候梯厅的按钮仍为常见的 1.12 m。

[`go2_piper_skills.py`](../../src/embodiedosworld/robots/go2_piper_skills.py) 包含各个单步动作，可用于用户自己的场景。

### 真实的 Go2 能否承载该机械臂？ {#load}

按重量计算，可以承载。机械臂、安装座、托盘和包裹合计 5.4 kg。宇树标称的 [Go2](https://www.unitree.com/go2) 负载为：X 和 EDU 约 8 kg，AIR 约 7 kg。已有研究将同一款机械臂安装在相近的 Go1 EDU 上（[HANDO](https://arxiv.org/abs/2510.09221)）。目前未发现恰好这两款设备在真机上组合的报告。

在仿真中，背部再增加 4 kg，机器狗仍可完成送包裹的任务，但膝关节已接近其限值。

用于真实机器人时，还须考虑仿真未涵盖的以下事项：

- **型号。** 只有 EDU 版完全开放底层控制，可运行用户自己的程序。
- **供电。** 电池电压为 28 至 33.6 V，机械臂需要 24 V，中间须加装转换器。
- **安装板**须自行制作，两家厂商均未提供适用于该组合的成品。
- **机械臂没有刹车。** 断电时机械臂会垂落。
- **发热和运行时间。** 连续上下楼梯时电机会发热，负重后电池续航缩短。

更重的机械臂则另当别论。UR5e 等六轴工业机械臂约重 21 kg，需要比 Go2 更大的机器人。

## 步态权重 {#gait-weights}

两个权重文件均位于代码仓库中，无需另行下载。每种机器人自动加载各自的文件。

| 机器人 | 权重文件 | 大小 |
| --- | --- | ---: |
| Go2 | [`go2_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_gait.npz) | 249 KB |
| Go2 + PiPER | [`go2_piper_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_piper_gait.npz) | 256 KB |

每个文件是一个含三个隐藏层的小型网络，以每秒 50 次的频率，将机器人感知到的数据转换为 12 个腿部关节的目标位置，使用 NumPy 即可运行。机械臂会改变重心，因此带机械臂的步态单独训练。机械臂本身不使用训练得到的网络，其动作由程序计算得出。

## 相机的返回内容 {#what-the-cameras-return}

每张图像均附带以米为单位的深度、相机内参和拍摄时刻的相机位姿。当前机器人的相机列表见 `Hello.profile`。

TIAGo 的头部还有第三个相机，机器狗的头部也有一个。

| 外部相机，第三人称视角 | TIAGo 腕部相机 |
| --- | --- |
| ![公寓中，TIAGo 位于矮桌旁](../media/apartment-observer.jpg) | ![从夹爪处看到的杯子、碗和两个方块](../media/apartment-wrist.jpg) |

这两张图使用实时渲染器 Filament 生成，需要 GPU。在其他机器上，画面较为简单。渲染器的选择见[渲染](rendering.md)。

::: details 图像格式
- RGB 每通道 8 位，按高 × 宽 × 3 紧密排列。
- 深度为小端 float32，沿光轴测量。像素中心自 (0, 0) 起算。
- 光学坐标轴依次指向右、下、前。内参和 4 × 4 变换矩阵按行存储。无镜头畸变。
- 外部相机的变换矩阵指向世界坐标系，腕部相机的指向机器人底座坐标系。机械臂运动后，应使用每张图像自带的变换矩阵，因为机器人信息中的变换矩阵对应初始位姿。
:::

## 命令限制 {#command-limits}

| 命令 | 单位和范围 |
| --- | --- |
| 关节 | 弧度，顺序与机器人信息一致，0.01 至 4 rad/s |
| 工具位置 | 底座坐标系中的位置（米）和单位四元数 (w, x, y, z)，0.01 至 1 m/s |
| 夹爪 | 开口宽度（米），每根手指最大 40 N |
| TIAGo 的底盘 | 前后 ±0.45 m/s，转向 ±1.5 rad/s，左转为正 |
| 机器狗的底盘 | 前后 ±0.8 m/s，转向 ±1 rad/s。在 Python 中还可侧移 ±0.25 m/s |

worker 将工具位置换算为关节运动，并使机械臂保持在桌面和地面以上。以这种方式移动工具之前，应先停下 TIAGo 的底盘。

::: details 工具点的位置
工具点位于手掌的 z 轴上，靠近手指接触物体的位置。使用连杆夹爪时，指尖在其附近略有移动。

| 机器人 | 测量起点 | 距离 |
| --- | --- | ---: |
| `panda` | `hand` | 103 mm |
| `ur5e`、`gen3` | `rq_base` | 154 mm |
| `xarm7` | `xarm_gripper_base_link` | 159 mm |
| `piper` | `link6` | 110 mm |
| `tiago` | `arm_7_link` | 258 mm |
| `go2_piper` | `arm_link6` | 136 mm |
:::

## 模型许可证 {#model-licenses}

所有机器人模型均来自 Google DeepMind 维护的 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie)。[`fetch_assets.py`](../../src/embodiedosworld/downloads/fetch_assets.py) 下载每种机器人的模型及其许可证文件。项目添加了控制器、相机和表面细节，并修改了 TIAGo 的底盘和手指接触。全部关节限位和初始姿态见 [`robots.py`](../../src/embodiedosworld/robots/__init__.py)。
