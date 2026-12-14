# 机器人

EmbodiedOSWorld 有八种机器人：五种固定机械臂、一种[移动操作机器人](#pal-tiago)、一只[机器狗](#unitree-go2)和一只[带机械臂的机器狗](#with-an-arm)。你的系统用同一种[连接方式](connect.md)控制这些机械臂，收到的也是真实机器人会报告的数据：关节位置、工具位置、夹爪宽度和带深度的相机图像。

| 机器人 | 测试文件中的名称 | 关节数 | 夹爪开口 | 能否移动 |
| --- | --- | ---: | ---: | --- |
| Franka Panda | `panda` | 7 | 80 mm | 不能 |
| PAL TIAGo | `tiago` | 7 | 90 mm | 用轮子：坡道、电梯 |
| Universal Robots UR5e | `ur5e` | 6 | 85.4 mm | 不能 |
| Kinova Gen3 | `gen3` | 7 | 85.4 mm | 不能 |
| UFACTORY xArm7 | `xarm7` | 7 | 88.9 mm | 不能 |
| AgileX PiPER | `piper` | 6 | 70 mm | 不能 |
| 宇树 Go2 | 目前[从 Python 使用](#unitree-go2) | 12 | 无 | 用腿：路沿、台阶、楼梯 |
| 宇树 Go2 + AgileX PiPER | 目前[从 Python 使用](#with-an-arm) | 12 + 6 | 70 mm | 用腿，还能开门、乘电梯 |

## Franka Panda {#franka-panda}

<Plate clip="real" alt="Panda 在厨房里拿起红色马克杯" caption="Panda 拿起马克杯" />

默认的机器人，[第一次测试](first-episode.md)用的就是它。两根手指沿直线开合，抓取宽度容易估算。它有一个外部相机和一个腕部相机。

## PAL TIAGo {#pal-tiago}

<Plate clip="table" alt="TIAGo 把方块放到花园桌上" caption="TIAGo 把方块放到花园桌上" />

唯一能行驶的机器人，适合需要跨房间的任务，例如[把方块送到室外](scenes.md#indoors-to-outdoors)。底盘的前进速度最高 0.45 m/s，转向速度最高 1.5 rad/s。里程计以机器人的初始位置为零点。

车轮做了简化：底盘按你给的速度运动，不会打滑。

## Universal Robots UR5e {#universal-robots-ur5e}

<Plate clip="stack" alt="UR5e 把一个杯子叠到另一个上面" caption="装有 Robotiq 2F-85 的 UR5e" />

六关节工业机械臂。Robotiq 2F-85 的手指由连杆带动向内摆，所以闭合时指尖会略微前移。

## Kinova Gen3 {#kinova-gen3}

<Plate clip="mug" alt="Gen3 把马克杯提到台面上方" caption="装有 Robotiq 2F-85 的 Gen3" />

七个关节中有四个可以无限旋转。这些关节的目标角度限制在 ±4π 以内。

## UFACTORY xArm7 {#ufactory-xarm7}

<Plate clip="bowl" alt="xArm7 把杯子放进木碗" caption="使用自带夹爪的 xArm7" />

有七个关节，夹爪开口在固定机械臂中最大。

## AgileX PiPER {#agilex-piper}

<Plate photo="piper" alt="PiPER 立在垫座上，旁边是杯子" caption="垫座上的 PiPER" />

小型六关节机械臂。它装在垫座上，工作范围比其他机器人更靠近底座。

## 宇树 Go2 {#unitree-go2}

<Plate photo="go2" alt="宇树 Go2 走上写字楼门口的台阶" caption="宇树 Go2 走上写字楼门口的台阶" />

<Plate clip="stairs" alt="Go2 爬上写字楼的楼梯" caption="Go2 正在上二楼" />

机器狗，能在户外行走，能过路沿，能上下楼梯。你给出前进、侧移和转向的速度，它自己把脚踩在台阶上。它的头部还有一个相机。

```python
from embodiedosworld.robots.go2 import Go2

dog = Go2("examples/street/scene.json", x=0, y=6.5, yaw=1.57)
dog.walk(0, 12.2)      # 上门口的台阶，穿过自动门
image = dog.picture()  # 头部相机的 RGB 图像
dog.step(forward=.6)    # 也可以每次走 20 ms，接你自己的控制器
```

下面的命令让它上到二楼再下来。在门前随机选 30 个起点，朝向也随机，它每次都走完全程，用时约 110 仿真秒。

```sh
uv run python examples/street/go2_stairs.py
```

这套步态是我们自己训练的，练习用的楼梯尺寸各不相同，每级最高约 20 cm。[权重](#gait-weights)随代码一起提供。它从仿真器读取狗周围地面的高度，真实机器人要用深度相机或激光雷达才能得到这个信息。请用 0.3 到 0.8 m/s 的速度走。Go2 目前从 Python 使用，[接入测试文件和 gRPC](roadmap.md#help-wanted) 还有待完成。

## 宇树 Go2 + AgileX PiPER {#with-an-arm}

<Plate clip="dog_errand" alt="带机械臂的 Go2 开门、下楼、从快递柜取出包裹、乘电梯，把包裹放到桌上" caption="同一次运行的几个片段，正常速度" />

`Go2Piper` 是背上装了松灵 PiPER 机械臂和一个小托盘的 Go2。它能压下把手开门、按按钮、乘电梯，还能搬运小包裹。

```sh
uv run python examples/street/go2_delivery.py
```

在这个例子里，它从三楼的房间出发，走楼梯下楼，到街边的快递柜取出包裹，再乘电梯上楼，把包裹放到桌上。全程约 300 仿真秒。我们跑了 50 次，它每次都完成了。起点在同一处的前后左右 30 cm、朝向 23 度以内随机选取，场景的其余部分相同。

所有动作都靠接触和摩擦完成，关节范围和力矩都不超过两家厂商给出的限值。有几处比真实楼宇容易：

- 把手、按钮和包裹的位置，以及地面高度，都从仿真器读取。真实机器人要靠相机自己找到它们。路线写在例子里。
- 包裹是 350 g 的窄盒子，夹爪最多张开 7 cm。
- 电梯里多了一块面板，按钮高 1.0 m。无障碍规范为方便轮椅使用者，限制了电梯按钮的高度，美国的上限是 1.22 m。候梯厅的按钮仍是平常的 1.12 m。
- 快递柜的格口保持打开 25 秒，默认是 10 秒。

[`go2_piper_skills.py`](../../src/embodiedosworld/robots/go2_piper_skills.py) 里是各个单步动作，可以用在你自己的场景里。

### 真的 Go2 背得动这条机械臂吗？ {#load}

按重量算，背得动。机械臂、安装座、托盘和包裹一共 5.4 kg。宇树给出的 [Go2](https://www.unitree.com/go2) 负载，X 和 EDU 约 8 kg，AIR 约 7 kg。有研究把同一款机械臂装在相近的 Go1 EDU 上（[HANDO](https://arxiv.org/abs/2510.09221)）。我们没有找到恰好这两款在真机上组合的报告。

我们在背上逐步加重，每次都跑完整个送包裹任务，再把膝关节力矩与 45.4 N·m 的上限比较。

| 背上的重量 | 完成任务 | 膝关节最大力矩 |
| --- | :---: | ---: |
| 5.4 kg，即演示中的配置 | 是 | 36.2 N·m |
| 7.4 kg | 是 | 36.4 N·m |
| 8.4 kg | 是 | 40.7 N·m |
| 9.4 kg | 是 | 43.9 N·m |

背 5.4 kg 时膝关节还有余量，背 9.4 kg 时几乎没有了。大腿电机在楼梯上会短暂达到 23.7 N·m 的上限，不加重时也一样。

要装到真机上，还要考虑仿真没有包含的几件事：

- **型号。** 只有 EDU 版完整开放底层控制，可以运行自己的程序。
- **供电。** 电池电压是 28 到 33.6 V，机械臂需要 24 V，中间要加一个降压模块。
- **安装板**要自己做，两家都没有为这个组合提供成品。
- **机械臂没有刹车。** 断电时它会垂落。
- **发热和续航。** 连续上下楼梯时电机会发热，负重后电池用得更快。

更重的机械臂就不行了。UR5e 这样的六轴工业臂约重 21 kg，需要比 Go2 更大的机器人。

## 步态权重 {#gait-weights}

两个权重文件都在代码仓库里，不用另外下载，`Go2` 和 `Go2Piper` 会自动加载各自的文件。

| 机器人 | 权重文件 | 大小 |
| --- | --- | ---: |
| Go2 | [`go2_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_gait.npz) | 249 KB |
| Go2 + PiPER | [`go2_piper_gait.npz`](https://github.com/enkerewpo/EmbodiedOSWorld/blob/main/src/embodiedosworld/robots/go2_piper_gait.npz) | 256 KB |

每个文件是一个有三个隐藏层的小网络，每秒 50 次把机器人感知到的数据变成 12 个腿部关节的目标位置，用 NumPy 就能运行。机械臂会改变重心，所以带机械臂的步态是单独训练的。机械臂本身不用训练出的网络，动作由程序计算得出。

## 相机返回什么 {#what-the-cameras-return}

每张图像都附带以米为单位的深度、相机内参和拍摄时的相机位姿。当前机器人有哪些相机，见 `Hello.profile`。

TIAGo 的头部还有第三个相机。

| 外部相机，第三人称视角 | TIAGo 腕部相机 |
| --- | --- |
| ![公寓里，TIAGo 站在矮桌旁](../media/apartment-observer.jpg) | ![从夹爪处看到的杯子、碗和两个方块](../media/apartment-wrist.jpg) |

这两张图用实时渲染器 Filament 生成，需要 GPU。在其他机器上，画面会简单一些。怎样选择见[渲染](rendering.md)。

::: details 图像格式
- RGB 每通道 8 位，按高 × 宽 × 3 紧密排列。
- 深度是小端 float32，沿光轴测量。像素中心从 (0, 0) 开始。
- 光学坐标轴依次指向右、下、前。内参和 4 × 4 变换矩阵按行存储。没有镜头畸变。
- 外部相机的变换矩阵转到世界坐标系，腕部相机的转到机器人底座坐标系。机械臂动过之后，要使用每张图像自带的变换矩阵，因为机器人信息里的那个对应初始位姿。
:::

## 命令限制 {#command-limits}

| 命令 | 单位和范围 |
| --- | --- |
| 关节 | 弧度，顺序与机器人信息一致，0.01 到 4 rad/s |
| 工具位置 | 底座坐标系中的位置（米）和单位四元数 (w, x, y, z)。距离不超过 2.5 m，0.01 到 1 m/s |
| 夹爪 | 开口宽度（米），每根手指最大 40 N |
| 底盘（TIAGo） | 前后 ±0.45 m/s，转向 ±1.5 rad/s，左转为正 |

worker 把工具位置换算成关节运动，并让机械臂保持在桌面和地面以上。用这种方式移动工具之前，先让 TIAGo 的底盘停下。

::: details 工具点在哪里
工具点在手掌的 z 轴上，靠近手指接触物体的位置。使用连杆夹爪时，指尖会在它附近略微移动。

| 机器人 | 测量起点 | 距离 |
| --- | --- | ---: |
| `panda` | `hand` | 103 mm |
| `ur5e`、`gen3` | `rq_base` | 154 mm |
| `xarm7` | `xarm_gripper_base_link` | 159 mm |
| `piper` | `link6` | 110 mm |
| `tiago` | `arm_7_link` | 258 mm |
:::

## 模型许可证 {#model-licenses}

这些机器人的模型都来自 Google DeepMind 维护的 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie)。[`fetch_assets.py`](../../scripts/fetch_assets.py) 下载每种机器人的模型和许可证文件。我们添加了控制器、相机和表面细节，并修改了 TIAGo 的底盘和手指接触。全部关节限位和初始姿态见 [`robots.py`](../../src/embodiedosworld/robots/__init__.py)。
