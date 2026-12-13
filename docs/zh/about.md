# EmbodiedOSWorld 是什么？

EmbodiedOSWorld 是开源的具身智能仿真器和评测环境（benchmark），测试控制机器人的整个系统：模型、模型外面的智能体或智能体操作系统，以及它使用的工具。它基于 MuJoCo，普通电脑就能运行。

| | |
| --- | --- |
| **测试对象** | 大语言模型和视觉语言模型智能体、编程智能体、智能体操作系统、导航（VLN）和操作（VLA）策略 |
| **接入方式** | 任意语言的程序、MCP、命令行、gRPC |
| **世界** | 街道、带电梯的办公楼、厂房、公寓、露台和厨房，由 33 种积木搭成 |
| **机器人** | Franka Panda、PAL TIAGo（可移动）、UR5e、Kinova Gen3、xArm7、AgileX PiPER、宇树 Go2（机器狗） |
| **传感器** | RGB-D 相机、关节、夹爪、里程计、带 RTK 的卫星定位 |
| **任务** | 用 BDDL 写目标和规则，每个仿真毫秒检查一次 |
| **意外** | 指令中途修改或取消，相机、机械臂、夹爪、车轮、里程计和卫星定位出故障 |
| **导出格式** | LeRobot v3、RLDS/TFDS、robomimic HDF5 |
| **运行平台** | Linux（x86 和 Arm）和 macOS，不需要 GPU |
| **许可证** | Apache-2.0 |

## 它是 benchmark 还是仿真器？

两部分都有。仿真器提供世界、机器人和故障，[评分](tasks.md)判断一次运行是否有效、目标是否达成。目前还没有公开排行榜，统一的长任务集在[路线图](roadmap.md)里。

## 它和 OSWorld 是什么关系？

[OSWorld](https://osworld-v1.xlang.ai/) 测试操作电脑的智能体，EmbodiedOSWorld 测试操作机器人的智能体。两个项目相互独立。

## 能测试哪些智能体？

Claude Code、Codex、OpenCode 和 Robonix 已经在里面控制过机器人。PhyAgentOS、OM1 和 InsightOS 通过自带的 MCP 客户端接入。其他系统可以用 [MCP、命令行、Python](agents.md) 或 [gRPC](connect.md)。VLN 和 VLA 模型的接口已经有了，但还没有用公开模型试过。

## 除了成功率，它还测什么？

系统会不会按新指令做、取消后会不会停下、能不能发现传感器坏了、跟不跟得上不等人的时钟，以及途中有没有造成别的影响。详见[指令和故障](events.md)。

## 智能体能自己搭建测试吗？

能。场景是由[积木](blocks.md)组成的简短 JSON 文件，任务用 BDDL 写。编程智能体可以[自己写、检查并运行](author.md)。新器件只需要一个很短的 Python 类。

## 机器人能在同一个场景里从室外走到室内吗？

能。在[街道场景](scenes.md#street-and-office)里，TIAGo 穿过街道，走上坡道，通过自动门，按下电梯按钮，在三楼走出来。[卫星定位](positioning.md)在楼房旁变差，进门后消失。

## 和 BEHAVIOR-1K、RoboCasa、Habitat、ManiSkill、RoboARCade 相比怎么样？

这些项目有的任务更多，有的数据更多，有的训练更快。EmbodiedOSWorld 关注的是情况有变时整个系统的表现。[比较页](comparison.md)给出了每一项的出处，也写明了什么时候更适合用其他项目。

## 怎么开始？

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

接着看[怎么用](use.md)。源代码在 [GitHub](https://github.com/enkerewpo/EmbodiedOSWorld)。
