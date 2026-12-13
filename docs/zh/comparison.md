# 与其他仿真器的比较

多数机器人仿真器只问一个问题：策略有没有达到目标？EmbodiedOSWorld 还要看整个系统在过程中的表现。指令会变，相机会出故障，时间不会停，每一刻都在检查。

## 各项目支持什么 {#what-each-project-supports}

1. **中途换指令。** 测试过程中，指令会变更或取消，评分也随之改用新指令。
2. **预定故障。** 在设定的时刻，相机黑屏，或者轮子响应变慢。
3. **时钟不等人。** 模型思考时，世界照常运动。
4. **每一步都查规则。** 做了禁止的动作就算失败，事后恢复原状也不行。
5. **网络接入。** 你的系统是独立的程序，通过网络连接仿真器。
6. **不需要 GPU。** 物理、相机图像和评分都能在普通电脑上运行。

标为“部分”的格子，表后都有说明。短横线表示截至 2026 年 12 月 13 日，我们在该项目的代码和文档里没有找到相关内容，不表示它不能通过扩展做到。

| | 中途换指令 | 预定故障 | 时钟不等人 | 每一步都查规则 | 网络接入 | 不需要 GPU |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**是**](events.md) | [**是**](events.md) | [**是**](world.md) | [**是**](tasks.md) | [**是**](interface.md) | [**是**](setup.md) |
| BEHAVIOR-1K | – | – | [部分](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L115) | – | [是](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L37) | [否](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/getting_started/installation.md?plain=1#L7-L10) |
| Habitat 3 | – | – | – | [部分](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/tasks/rearrange/multi_agent_sensors.py#L236-L238) | [部分](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/core/benchmark.py#L44-L77) | – |
| robosuite 和 RoboCasa | – | [部分](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/algorithms/sim2real.md?plain=1#L92) | – | [部分](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/robosuite/environments/manipulation/wipe.py#L707-L741) | [部分](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/docs/benchmarking/policy_learning_algorithms.md?plain=1#L61-L78) | [是](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/installation.md?plain=1#L2) |
| LIBERO-Pro2.0 | [部分](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L74) | [是](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L62) | – | – | [是](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/README.md?plain=1#L113-L140) | [否](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/docs/remote-evaluation-guide.md) |
| ManiSkill3 | – | – | – | [部分](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/mani_skill/envs/tasks/quadruped/quadruped_reach.py#L107) | – | [部分](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/docs/source/user_guide/getting_started/installation.md?plain=1#L19) |
| Isaac Lab-Arena | – | – | – | [部分](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/isaaclab_arena/tasks/pick_and_place_task.py#L152-L184) | [是](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/concepts/policy/server_client_policies.rst?plain=1#L4-L8) | [否](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md?plain=1#L80-L81) |
| Genesis | – | [部分](https://github.com/Genesis-Embodied-AI/Genesis/blob/1091d8891b08b5e9c3cf450429ffa000391ca69c/genesis/options/sensors/options.py#L121-L133) | – | – | – | [是](https://genesis-world.readthedocs.io/en/latest/user_guide/overview/installation.html) |
| MuJoCo Playground | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/reset.py#L139-L165) | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/so101/task.py#L138-L143) | – | – | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md?plain=1#L62-L65) | [部分](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/README.md?plain=1#L182-L186) |

表中各项的说明：

- **BEHAVIOR-1K** 在策略计算时暂停世界，再把这段时间计入测试。
- **Habitat 3** 在机器人撞到人时结束测试。它的网络接入方式供 Habitat Challenge 使用。
- **robosuite** 可以让图像延迟和模糊，它的擦拭任务在机械臂碰到桌子时结束。RoboCasa 有一个任务，过早关掉炉灶就算失败。RoboCasa 用于策略训练的分支带有网络客户端。
- **LIBERO-Pro2.0** 会在运行中换一种说法重述指令，目标不变。它的参考配置使用 NVIDIA GPU。
- **ManiSkill3** 的一个行走任务在机器人摔倒时判失败。物理可以在 CPU 上运行，但文档要求用 GPU 绘制图像。
- **Isaac Lab-Arena** 在物体掉落时判失败。
- **Genesis** 可以让部分传感器延迟，但不包括相机。
- **MuJoCo Playground** 有一个任务会移动目标位置，并加入最多 4 ms 的控制延迟。它可以在 CPU 上安装，但没有说明没有 GPU 时能否绘制图像。

## 编程智能体 {#coding-agents}

其他项目中有两个也支持编程智能体，各做了其中一个方面。EmbodiedOSWorld 两方面都支持。

- **MuJoCo Playground** 让智能体控制桌面机械臂。智能体[看一张腕部图像，用 Python 计划作答](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md)，仿真和真实机械臂都可以用。
- **Isaac Lab-Arena** 让智能体[把任务描述变成环境](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/example_workflows/agentic_authoring/index.rst)，并检查任务能否完成。
- **EmbodiedOSWorld** 两方面都支持。智能体可以[控制机器人](agents.md)，也可以[搭建场景和任务](author.md)。

表中其他项目的文档里，我们没有找到这两方面的内容。

## 较新的基准 {#newer-benchmarks}

近来有几个基准深入研究了上面的一个或几个问题。

| 基准 | 测试内容 |
| --- | --- |
| [DTU-Bench](https://arxiv.org/abs/2611.34538) | 40 个任务，机器人工作途中目标会修改 |
| [RoboARCade](https://arxiv.org/abs/2611.08209) | 大模型智能体直接充当机器人策略，完成长操作任务，同样基于 MuJoCo |
| [EmbodiedWorldBench](https://arxiv.org/abs/2607.10350) | 在 16 个室内、室外和混合场景里测试智能体操作系统，包含对话和动态事件 |
| [vla-eval](https://arxiv.org/abs/2603.13966) | 实时模式，世界不等模型 |
| [VLALagBench](https://arxiv.org/abs/2611.03103) | 目标在移动，模型延迟经过实测 |
| [SafeVLA-Bench](https://arxiv.org/abs/2606.00773) | 对记录下来的整条路径检查安全规则 |
| [ForesightSafety-VLA](https://arxiv.org/abs/2606.27079) | 每一步都检查，区分安全的成功和不安全的成功 |

我们没有找到另一个基准，在文档中同时写明计入评分的指令变更、按计划注入的故障、持续走动的时钟和贯穿整次测试的规则检查。我们的查找并不彻底。如果有遗漏，请[提交 issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues)。

## 一次运行里既有室内也有室外 {#indoors-and-outdoors-in-one-run}

已有几个导航基准把楼房和街道连在一起。在 EmbodiedOSWorld 里，机器人还要操作途中遇到的东西。

| 基准 | 覆盖内容 |
| --- | --- |
| [NavVerse](https://arxiv.org/abs/2607.19695) | 在 100 个室内、50 个室外和 50 个相连的场景里寻找物体和地点，基于 Isaac Sim |
| [I2O2I-Nav](https://arxiv.org/abs/2610.18307) | 从一栋楼出来再进另一栋的长路线，不涉及移动物体 |
| [SimWorld-Robotics](https://arxiv.org/abs/2512.10046) | 在自动生成的城市里导航和协作，基于 Unreal Engine 5 |
| **EmbodiedOSWorld** | [一条街道和一栋办公楼](scenes.md#street-and-office)。机器人用手指按电梯按钮，门和灯各自运行自己的程序，[卫星定位](positioning.md)靠近墙时变差 |

它们的场景和计分路线多得多。EmbodiedOSWorld 的场景还很少，但任何人或编程智能体都能[用积木继续搭](blocks.md)，不需要 GPU。

## 什么时候该用别的工具 {#when-to-use-something-else}

- **比较大模型智能体的精细操作能力：** RoboARCade 公布了主流模型的得分。
- **大规模强化学习训练：** ManiSkill3、Isaac Lab 和 MuJoCo Playground 能在一块 GPU 上并行运行几千个世界。
- **大量家务活动和示范：** BEHAVIOR-1K 和 RoboCasa 的任务和录制数据多得多。
- **场景里有人：** Habitat 3 可以仿真在机器人旁边活动的人。

如果你想知道一个完整的系统，连同它的模型、规划器和驱动，在事情不按计划发展时能不能应付，就适合用 EmbodiedOSWorld。

## 我们怎么核对的 {#how-we-checked}

我们阅读了各项目的代码和文档，版本就是表中链接的版本。为了做这张表，我们没有运行其他项目。[场景测量](scene-measurements.md#speed-beside-other-simulators)比较了本项目与其中两个项目的物理和相机速度。
