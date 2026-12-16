---
pageClass: compare
---

# 与其他仿真器的比较

EmbodiedOSWorld 为机器人提供完整的活动空间，包括街道、楼宇和楼上的各层房间。编程智能体可根据一句指令构建该空间，而测试过程中的情况不会按预定计划发展。

## 新增之处 {#what-is-new}

<div class="catalog">

<Plate title="从街道到顶层的连续场景" clip="press" alt="TIAGo 按下电梯按钮，按钮亮起" caption="机器人穿过街道，经坡道进入楼宇，用手指按下电梯按钮，到达楼上后驶出。全程不加载新场景，机器人位置不发生跳变。" link="/zh/scenes.html#street-and-office" />

<Plate title="一句指令，由智能体构建" clip="build" alt="一间书房由积木逐块构成" caption="整栋楼由一份简短的文本文件描述。智能体编写该文件，检查工具以文字说明指出问题，最终得到场景、任务和可评分的测试。无需 GPU 或 3D 编辑器。" link="/zh/author.html" />

<Plate title="不按计划发展的一天" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="指令在测试中途变更，相机黑屏，模型思考期间时钟持续运行。违反规则即计入，事后纠正不予抵消。" link="/zh/events.html" />

</div>

## 同类项目一览 {#newer-benchmarks}

目前有许多项目研究其中某一方面的问题。下表对这些项目进行对照，涵盖相连的室内外世界、自动生成的场景、控制机器人的智能体以及中途变化的测试。

| | 室内外相连 | 多层楼 | 机器人操作物体 | 智能体控制机器人 | 智能体构建场景 | 中途变更指令或出现故障 | 时钟不暂停 | 有人员 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**是**](scenes.md#street-and-office) | [**是**](author.md#a-building) | [**是**](robots.md) | [**是**](agents.md) | [**是**](author.md) | [**是**](events.md) | [**是**](world.md) | – |
| [SpatialWorld](https://arxiv.org/abs/2612.14607) | 是 | 是 | 是 | – | – | – | – | – |
| [EmbodiedWorldBench](https://arxiv.org/abs/2607.10350) | 是 | – | – | 是 | – | 部分 | – | 是 |
| [EmbodiedExploreGym](https://arxiv.org/abs/2611.36464) | 是 | – | – | 是 | – | 是 | – | 是 |
| [Virtual Community](https://arxiv.org/abs/2508.14893) | 是 | – | 是 | 是 | – | – | – | 是 |
| [TongSIM](https://arxiv.org/abs/2512.20206) | 部分 | – | 是 | 是 | – | – | – | 是 |
| [GRUtopia](https://arxiv.org/abs/2407.10943) | 部分 | – | 是 | 是 | – | – | – | 是 |
| [NavVerse](https://arxiv.org/abs/2607.19695) | 是 | – | – | – | – | – | – | – |
| [I2O2I-Nav](https://arxiv.org/abs/2610.18307) | 是 | 是 | – | 是 | – | – | – | – |
| [SimWorld-Robotics](https://arxiv.org/abs/2512.10046) | – | – | – | 是 | – | – | – | 是 |
| [ODYSSEY](https://arxiv.org/abs/2508.08240) | 部分 | – | 是 | 是 | – | – | – | – |
| [MetaUrban](https://arxiv.org/abs/2407.08725) | – | – | – | – | – | – | – | 是 |
| [MANSION](https://arxiv.org/abs/2603.11554) | – | 部分 | 部分 | 是 | 是 | – | – | – |
| [SimWorld Studio](https://arxiv.org/abs/2605.09423) | – | – | – | – | 是 | – | – | – |
| [Holodeck](https://arxiv.org/abs/2312.09067) | – | – | – | – | 是 | – | – | – |
| [Code2Worlds-2](https://arxiv.org/abs/2610.17651) | – | – | 是 | – | 是 | – | – | – |
| [RoboSimReady](https://arxiv.org/abs/2612.00957) | – | – | 是 | – | 是 | – | – | – |
| [RoboARCade](https://arxiv.org/abs/2611.08209) | – | – | 是 | 是 | – | – | – | – |
| [RobotWorld](https://arxiv.org/abs/2610.10409) | – | – | 是 | 是 | – | – | – | – |
| [CaP-X](https://arxiv.org/abs/2603.22435) | – | – | 是 | 是 | – | – | – | – |
| [RoboMite](https://arxiv.org/abs/2611.37041) | – | – | 是 | 是 | – | – | – | – |
| [DTU-Bench](https://arxiv.org/abs/2611.34538) | – | – | 是 | – | – | 是 | – | – |
| [MAGMA-Bench](https://arxiv.org/abs/2610.13534) | – | – | – | 是 | – | 是 | – | – |
| [RT-Safe](https://arxiv.org/abs/2610.09294) | – | – | – | 是 | – | – | 是 | 是 |
| [VLALagBench](https://arxiv.org/abs/2611.03103) | – | – | 是 | – | – | – | 是 | – |
| [vla-eval](https://arxiv.org/abs/2603.13966) | – | – | 是 | – | – | – | 是 | – |

- **SpatialWorld** 的室内有两层。**MANSION** 每次仅加载一层，其机器人通过 `UseElevator` 等命令行动。
- **TongSIM**、**GRUtopia** 和 **ODYSSEY** 同时包含室内与室外场景，但未发现它们在同一次运行中将二者连通。
- **EmbodiedWorldBench** 宣称在任务进行中人员与物体会发生变化，该基准尚未发布。

短横线表示在论文中未找到相关内容。该名单并不完整，如有遗漏项目或错误条目，请[反馈](https://github.com/enkerewpo/EmbodiedOSWorld/issues)。

## 常用仿真器 {#what-each-project-supports}

1. **中途变更指令。** 测试过程中指令被变更或取消，评分随之依据新指令进行。
2. **预定故障。** 在设定的时刻，相机黑屏或轮子响应延迟。
3. **时钟不暂停。** 模型思考期间，世界持续运行。
4. **逐步检查规则。** 执行禁止的动作即判定失败，事后恢复原状不予抵消。
5. **网络接入。** 被测系统为独立程序，通过网络连接仿真器。
6. **无需 GPU。** 物理仿真、相机图像和评分均可在普通计算机上运行。
7. **ROS 2。** 项目通过 ROS 2 发布机器人的传感器数据并接收控制命令。

标为“部分”的单元格在表后逐项说明。短横线表示截至 2026 年 12 月 13 日（ROS 2 一列为 12 月 15 日），在该项目的代码和文档中未找到相关内容，并不表示该项目无法通过扩展实现。

| | 中途变更指令 | 预定故障 | 时钟不暂停 | 逐步检查规则 | 网络接入 | 无需 GPU | ROS 2 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**是**](events.md) | [**是**](events.md) | [**是**](world.md) | [**是**](tasks.md) | [**是**](interface.md) | [**是**](setup.md) | [**是**](ros2.md) |
| BEHAVIOR-1K | – | – | [部分](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L115) | – | [是](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L37) | [否](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/getting_started/installation.md?plain=1#L7-L10) | 部分 |
| Habitat 3 | – | – | – | [部分](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/tasks/rearrange/multi_agent_sensors.py#L236-L238) | [部分](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/core/benchmark.py#L44-L77) | – | – |
| robosuite 和 RoboCasa | – | [部分](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/algorithms/sim2real.md?plain=1#L92) | – | [部分](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/robosuite/environments/manipulation/wipe.py#L707-L741) | [部分](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/docs/benchmarking/policy_learning_algorithms.md?plain=1#L61-L78) | [是](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/installation.md?plain=1#L2) | – |
| LIBERO-Pro2.0 | [部分](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L74) | [是](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L62) | – | – | [是](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/README.md?plain=1#L113-L140) | [否](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/docs/remote-evaluation-guide.md) | – |
| ManiSkill3 | – | – | – | [部分](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/mani_skill/envs/tasks/quadruped/quadruped_reach.py#L107) | – | [部分](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/docs/source/user_guide/getting_started/installation.md?plain=1#L19) | – |
| Isaac Lab-Arena | – | – | – | [部分](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/isaaclab_arena/tasks/pick_and_place_task.py#L152-L184) | [是](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/concepts/policy/server_client_policies.rst?plain=1#L4-L8) | [否](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md?plain=1#L80-L81) | 部分 |
| Genesis | – | [部分](https://github.com/Genesis-Embodied-AI/Genesis/blob/1091d8891b08b5e9c3cf450429ffa000391ca69c/genesis/options/sensors/options.py#L121-L133) | – | – | – | [是](https://genesis-world.readthedocs.io/en/latest/user_guide/overview/installation.html) | – |
| MuJoCo Playground | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/reset.py#L139-L165) | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/so101/task.py#L138-L143) | – | – | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md?plain=1#L62-L65) | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/README.md?plain=1#L182-L186) | – |

各项说明如下：

- **BEHAVIOR-1K** 在策略计算期间暂停世界，并将这段时间计入测试用时。该项目基于 Isaac Sim，后者提供 ROS 2 桥接，但其自身文档仅包含[早期 iGibson 的 ROS 1 示例](https://github.com/StanfordVL/BEHAVIOR-1K/blob/a1f5846d61530c7344a1d4fe33bfcb8916de8258/bddl3/docs/ros_integration.md)。
- **Habitat 3** 在机器人撞到人时结束测试。其网络接入方式用于 Habitat Challenge。
- **robosuite** 可使图像延迟和模糊，其擦拭任务在机械臂接触桌面时结束。RoboCasa 的一项任务在过早关闭炉灶时判定失败。RoboCasa 用于策略训练的分支带有网络客户端。
- **LIBERO-Pro2.0** 在运行中重述指令，目标保持不变。其参考配置使用 NVIDIA GPU。
- **ManiSkill3** 的一项行走任务在机器人摔倒时判定失败。物理仿真可在 CPU 上运行，但文档要求使用 GPU 绘制图像。
- **Isaac Lab-Arena** 在物体掉落时判定失败。该项目基于 Isaac Sim，后者提供 ROS 2 桥接，但在其自身代码中未找到 ROS 2 相关内容。
- **Genesis** 可使部分传感器延迟，但不包括相机。
- **MuJoCo Playground** 的一项任务会移动目标位置，并加入最多 4 ms 的控制延迟。它可在 CPU 上安装，但未说明无 GPU 时能否绘制图像。

## 昼夜光照 {#day-and-night}

场景文件中的一行设置即可确定时刻。太阳与天空随之变化，街道与室内的灯具和窗户在黄昏时自动点亮。机器人工作期间，程序或事件可以更改时刻。

1. **太阳随时钟变化。** 给定时间与日期后，由仿真器确定太阳位置。
2. **黄昏自动亮灯。** 无需手动开关灯具。
3. **室内同步变化。** 室内与室外的光照均随时刻变化。
4. **运行中可更改。** 机器人工作期间，程序可以更改光照。
5. **写入场景文件。** 光照与场景或其设置一同保存。

| | 太阳随时钟变化 | 黄昏自动亮灯 | 室内同步变化 | 运行中可更改 | 写入场景文件 |
| --- | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**是**](author.md#day-and-night) | [**是**](author.md#day-and-night) | [**是**](author.md#day-and-night) | [**是**](events.md#light-changes) | [**是**](author.md#day-and-night) |
| CARLA | [部分](https://carla.readthedocs.io/en/latest/core_world/) | [是](https://carla.readthedocs.io/en/latest/core_world/) | – | [是](https://carla.readthedocs.io/en/latest/core_world/) | – |
| AirSim | [是](https://microsoft.github.io/AirSim/apis/) | – | – | [是](https://microsoft.github.io/AirSim/apis/) | [是](https://microsoft.github.io/AirSim/settings/) |
| Isaac Sim | [是](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) | – | – | [是](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) | [是](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) |
| ProcTHOR 与 AI2-THOR | [部分](https://arxiv.org/abs/2206.06994) | – | [是](https://arxiv.org/abs/2206.06994) | [部分](https://ai2thor.allenai.org/ithor/documentation/object-state-changes) | [是](https://arxiv.org/abs/2206.06994) |
| Habitat | – | – | [部分](https://aihabitat.org/docs/habitat-sim/lighting-setups.html) | [部分](https://aihabitat.org/docs/habitat-sim/lighting-setups.html) | – |

- **CARLA** 以太阳高度角而非时刻作为输入。太阳低于地平线时[街灯自动点亮](https://carla.readthedocs.io/en/latest/core_world/)，程序可以[以流明设置每盏灯](https://carla.readthedocs.io/en/latest/python_api/)。
- **Isaac Sim** 提供可设置时刻的天空，该条目依据其开发者论坛。
- **ProcTHOR** 生成的住宅可采用清晨、黄昏或夜间光照。在 AI2-THOR 中，机器人可以开关灯具。
- **Habitat** 支持自行布置光源，未发现太阳或时钟设置。

短横线表示 2026 年 12 月 16 日在所列文档中未找到相关内容。本表未实际运行上述仿真器。

## 运行平台 {#where-it-runs}

| | EmbodiedOSWorld | [Isaac Sim 6.0](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html) |
| --- | --- | --- |
| **Windows** | 支持 | Windows 11 |
| **macOS** | 支持 | – |
| **Linux（x86）** | 支持 | Ubuntu 22.04 和 24.04 |
| **Linux（Arm）** | 支持 | DGX Spark |
| **最低显卡要求** | 无 | GeForce RTX 4080，16 GB 显存 |
| **磁盘空间** | 快速开始约 400 MB | 50 GB |

每次代码变更后，EmbodiedOSWorld 的快速开始流程均[在这四种平台上运行](https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml)，所用计算机不配备 GPU。Windows 上的测试目前仅覆盖 Classic 渲染器。Isaac Sim 的数据为其文档于 2026 年 12 月 14 日所列的最低配置。

Isaac Sim 的优势在于其他方面，包括实时光线追踪、激光雷达与雷达传感器仿真，以及通过 Isaac Lab 并行训练大量机器人。

## ROS 2 {#ros2}

Isaac Sim、Gazebo、Webots、O3DE、CARLA 以及配合 `ros2_control` 的 MuJoCo 同样支持 ROS 2。[ROS 2 页面](ros2.md#compare)对比了各项目的连接方式、传感器和版本。

## 适用其他工具的情形 {#when-to-use-something-else}

- **整座城市，或接近照片的画面：** SpatialWorld 在真实街道上有数千个商铺和办公室。
- **带评分的室内外路线：** NavVerse 和 I2O2I-Nav。
- **机器人周围有人员：** Virtual Community、GRUtopia 和 Habitat 3。
- **控制机器人的语言模型成绩榜：** RoboARCade、CaP-X，以及同时涵盖驾驶和飞行的 RobotWorld。
- **在数千个世界中同时进行强化学习：** ManiSkill3、Isaac Lab 和 MuJoCo Playground。
- **家务活动及已记录的示范：** BEHAVIOR-1K 和 RoboCasa。
- **深入考察安全规则：** [SafeVLA-Bench](https://arxiv.org/abs/2606.00773)、[ForesightSafety-VLA](https://arxiv.org/abs/2606.27079) 和 RT-Safe。

若需检验完整系统（包括其模型、规划器和驱动）能否应对真实的一天，适合使用 EmbodiedOSWorld。

## 核对方法 {#how-we-checked}

对于第二张表中的仿真器，核对依据为所链接版本的代码和文档。对于第一张表中的项目，核对依据为 2026 年 12 月 14 日查阅的论文。上述项目均未实际运行。
