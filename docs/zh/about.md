# EmbodiedOSWorld 是什么？

EmbodiedOSWorld 是面向具身智能的开源仿真器和测试环境，用于测试控制机器人的整个系统，包括模型、模型外围的智能体或智能体操作系统，以及所用工具。它基于 MuJoCo，可在普通计算机上运行。

| | |
| --- | --- |
| **测试对象** | 大语言模型和视觉语言模型智能体、编程智能体、智能体操作系统、导航（VLN）和操作（VLA）策略 |
| **接入方式** | 任意语言的程序、MCP、命令行、gRPC、ROS 2 |
| **世界** | 街道、带有可用电梯的办公楼、厂房、公寓、露台和厨房，由 64 种积木构成 |
| **机器人** | Franka Panda、PAL TIAGo（可移动）、UR5e、Kinova Gen3、xArm7、AgileX PiPER、宇树 Go2（机器狗） |
| **传感器** | RGB-D 相机、关节、夹爪、里程计、支持 RTK 的卫星定位 |
| **任务** | 以 BDDL 编写目标和规则，每个仿真毫秒检查一次 |
| **意外情况** | 指令变更或取消，相机、机械臂、夹爪、车轮、里程计和卫星定位出现故障 |
| **导出格式** | LeRobot v3、RLDS/TFDS、robomimic HDF5 |
| **运行平台** | Windows、macOS 和 Linux（x86 与 Arm），无需 GPU |
| **许可证** | Apache-2.0 |

## 它是测试环境还是仿真器？

二者兼备。仿真器提供世界、机器人和故障，[评分](tasks.md)判定一次运行是否有效、目标是否达成。[成绩榜](scoreboard.md)以冻结的九项标准任务比较编程智能体、策略和机器人操作系统，任何人均可提交结果。规模更大的共享长任务集见[路线图](roadmap.md)。

## 它与 OSWorld 是什么关系？

[OSWorld](https://osworld-v1.xlang.ai/) 测试操作计算机的智能体，EmbodiedOSWorld 针对操作机器人的智能体提出同类问题。两个项目相互独立。

## 能测试哪些智能体？

Claude Code、Codex、OpenCode 和 Robonix 均已在其中控制过机器人。PhyAgentOS、OM1 和 InsightOS 通过各自的 MCP 客户端接入。其他系统可使用 [MCP、命令行、Python](agents.md)、[gRPC](connect.md) 或 [ROS 2](ros2.md)。VLN 和 VLA 模型的接口已经具备，但尚未使用公开模型进行试验。

## 除成功率外，它还测试哪些内容？

测试内容包括：系统是否按变更后的指令执行，取消后是否停止，是否发现传感器故障，能否跟上不等待的时钟，以及执行途中是否避免产生副作用。详见[指令和故障](events.md)。

## 智能体能否自行构建测试？

可以。场景是由[积木](blocks.md)组成的简短 JSON 文件，任务以 BDDL 编写。编程智能体可以[编写、检查并运行二者](author.md)。新增器件只需一个简短的 Python 类。

## 机器人能否在同一场景中由室外进入室内？

可以。在[街道场景](scenes.md#street-and-office)中，TIAGo 穿过街道，经坡道通过自动门，按下电梯按钮，并在三楼走出电梯。[卫星定位](positioning.md)在建筑旁变差，至门口处终止。

## 与 BEHAVIOR-1K、RoboCasa、Habitat、ManiSkill、RoboARCade 相比如何？

这些项目有的任务更多，有的数据更多，有的训练更快。EmbodiedOSWorld 关注的是实际情况偏离计划时整个系统的表现。[比较页](comparison.md)为每一项给出了出处，并说明何种情况下其他项目是更合适的选择。

## 如何开始？

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
eosworld quickstart
```

后续步骤见[使用方法](use.md)。源代码位于 [GitHub](https://github.com/enkerewpo/EmbodiedOSWorld)。

## 如何引用？

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```
