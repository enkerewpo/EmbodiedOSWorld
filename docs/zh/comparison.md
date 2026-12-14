---
pageClass: compare
---

# 与其他仿真器的比较

EmbodiedOSWorld 给机器人一整个地方：街道、楼房，还有楼上的房间。编程智能体听一句话就能把它搭出来，而这里的一天不会照计划进行。

## 新在哪里 {#what-is-new}

<div class="catalog">

<Plate title="从街上到顶楼，同一个世界" clip="press" alt="TIAGo 按下电梯按钮，按钮亮起" caption="机器人过马路，走坡道进楼，用自己的手指按电梯按钮，上楼后走出来。中途不换场景，也不会瞬间移动。" link="/zh/scenes.html#street-and-office" />

<Plate title="说一句话，智能体就搭好" clip="build" alt="一间书房由积木一块块搭起来" caption="整栋楼就是一份简短的文本文件。智能体写文件，检查工具用普通的话指出问题，最后得到场景、任务和可评分的测试。不用 GPU，也不用 3D 编辑器。" link="/zh/author.html" />

<Plate title="不会照计划进行的一天" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="指令中途会变，相机会黑屏，模型思考时时钟照走。违反了规则，事后补救也算数。" link="/zh/events.html" />

</div>

## 同类项目一览 {#newer-benchmarks}

现在有很多项目在研究其中某一个问题。下表把它们放在一起：有相连的室内外世界、自动生成的场景，也有控制机器人的智能体和中途会变的测试。

| | 室内外相连 | 多层楼 | 动手操作物体 | 智能体控制机器人 | 智能体搭建场景 | 中途换指令或出故障 | 时钟不等人 | 有人走动 |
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

- **SpatialWorld** 的室内有两层。**MANSION** 每次只加载一层，机器人通过 `UseElevator` 这样的命令行动。
- **TongSIM**、**GRUtopia** 和 **ODYSSEY** 有室内场景，也有室外场景。我们没有看到它们在一次运行里把两者连起来。
- **EmbodiedWorldBench** 的任务进行中，人和物体会变化。该基准尚未发布。

短横线表示我们在论文里没有找到。这份名单并不完整，如果有遗漏或错误，请[告诉我们](https://github.com/enkerewpo/EmbodiedOSWorld/issues)。

## 常用仿真器 {#what-each-project-supports}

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

## 什么时候该用别的工具 {#when-to-use-something-else}

- **整座城市，或接近照片的画面：** SpatialWorld 在真实街道上有上万个商铺和办公室。
- **大量计分的室内外路线：** NavVerse 和 I2O2I-Nav。
- **机器人身边有人：** Virtual Community、GRUtopia 和 Habitat 3。
- **大模型控制机器人的成绩榜：** RoboARCade、CaP-X，以及还包括驾驶和飞行的 RobotWorld。
- **同时在几千个世界里做强化学习：** ManiSkill3、Isaac Lab 和 MuJoCo Playground。
- **家务活动和录制好的示范：** BEHAVIOR-1K 和 RoboCasa。
- **深入研究安全规则：** [SafeVLA-Bench](https://arxiv.org/abs/2606.00773)、[ForesightSafety-VLA](https://arxiv.org/abs/2606.27079) 和 RT-Safe。

如果你想知道一个完整的系统，连同它的模型、规划器和驱动，能不能应付真实的一天，就适合用 EmbodiedOSWorld。

## 我们怎么核对的 {#how-we-checked}

第二张表里的仿真器，我们阅读了所链接版本的代码和文档。第一张表里的项目，我们在 2026 年 12 月 14 日阅读了论文。我们没有运行这些项目。
