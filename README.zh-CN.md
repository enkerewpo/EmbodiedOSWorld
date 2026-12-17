# EmbodiedOSWorld

<p>
<a href="https://github.com/enkerewpo/EmbodiedOSWorld/stargazers"><img src="https://img.shields.io/github/stars/enkerewpo/EmbodiedOSWorld" alt="Stars"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/enkerewpo/EmbodiedOSWorld" alt="License"></a>
<img src="https://img.shields.io/github/languages/top/enkerewpo/EmbodiedOSWorld" alt="Language">
<img src="https://img.shields.io/github/languages/code-size/enkerewpo/EmbodiedOSWorld" alt="Code size">
<img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fembodiedos.world%2Frepo-size.json" alt="Repository size">
<a href="https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml"><img src="https://img.shields.io/github/actions/workflow/status/enkerewpo/EmbodiedOSWorld/quickstart.yml?branch=main&label=tests" alt="Tests"></a>
</p>

[English](README.md) · 简体中文

**以具备功能的积木构建街道与楼宇，由任意智能体控制机器人，从人行道进入电梯。测试过程中可变更指令、注入传感器故障。**

EmbodiedOSWorld 是面向具身智能的开源仿真器和测试环境，用于测试室内外场景中控制机器人的大语言模型智能体、编程智能体、智能体操作系统以及 VLA 和 VLN 策略。它对这些系统的作用，相当于 [OSWorld](https://osworld-v1.xlang.ai/) 对计算机操作智能体的作用。

<p align="center"><a href="https://embodiedos.world/zh/"><img src="https://embodiedos.world/media/gallery/street.jpg" width="860" alt="十字路口：办公楼以剖视方式显示各楼层，周围有咖啡馆、红绿灯和树木，一台机器人位于斑马线上"></a></p>

<p align="center"><img src="https://embodiedos.world/media/moves.webp" width="860" alt="宇树 Go2 登上入口台阶，用背部的机械臂开门并将包裹放置在桌面；TIAGo 按下电梯按钮"></p>

- **场景与任务由用户设计。** 用户可自行设计场所，选择机器人，并写明期望的结果。图中的街道与办公楼、图书馆、工厂车间、住宅和厨房均[随仓库提供](docs/zh/scenes.md)，可作为修改或复制的起点。
- **以[积木](docs/zh/blocks.md)构建。** 场景中的一切均为积木：杯子和瓶子、桌子和椅子、电梯、红绿灯、传送带，直至整栋楼宇。积木将物体的形状、材质、可动部件及其运行程序合为一体。可将它们写入一份简短的文本文件，也可以[导入自己的 3D 模型](docs/zh/models.md)并为其添加可动部件。无需 3D 编辑器，也无需下载大量素材。
- **室内外同处一个世界。** [TIAGo](docs/zh/scenes.md#street-and-office) 穿过街道，经坡道通过自动门，用手指呼叫电梯，在三楼驶出，全程处于同一个物理场景。[宇树 Go2](docs/zh/robots.md#unitree-go2) 可走楼梯，背部加装机械臂后可以[取送包裹](docs/zh/robots.md#with-an-arm)。
- **昼夜变化。** 场景文件中的一行设置即可[确定时刻](docs/zh/author.md#day-and-night)。太阳与天空随之变化，街道与室内的灯具和窗户在黄昏时自动点亮。机器人工作期间，程序可以更改时刻。
- **支持 RTK 的[卫星定位](docs/zh/positioning.md)。** 定位精度在建筑物附近下降，进入门内后失效。
- **按下按钮即产生响应。** 手机、咖啡机、洗衣机和快递柜等物体的外形、按钮、逻辑、电机和屏幕被一并描述，[仅需两个小文件](docs/zh/blocks.md#functions)。
- **测试由智能体构建。** 可请编程智能体生成[多层楼宇](docs/zh/author.md#a-building)、任务或新积木。用户列出房间和门后，墙、楼梯、台阶和坡道随之生成。检查程序以文字说明报告错误，并判断机器人能否到达每个房间。
- **按预定时刻出现故障。** [指令发生变更](docs/zh/events.md)，相机、机械臂、夹爪、轮子、里程计和卫星定位失效，而世界持续运行。
- **评分依据实际发生的过程。** 在每个仿真毫秒检查 BDDL 目标。
- **[八种机器人](docs/zh/robots.md)。** Franka Panda、UR5e、Kinova Gen3、xArm7、AgileX PiPER，移动操作机器人 PAL TIAGo，以及四足机器人宇树 Go2（单独使用，或背部加装 PiPER 机械臂）。所有机器人共用[同一套接口](docs/zh/hardware.md)。两种四足机器人经训练的步态随代码提供。
- **任意系统均可接入。** 编程智能体、智能体操作系统、大模型以及导航和操作策略，可通过 [Python 库](docs/zh/agents.md#write-a-program)、MCP、shell、gRPC 或 [ROS 2](docs/zh/ros2.md) 接入。

<p align="center"><img src="https://embodiedos.world/media/day-night.webp" width="800" alt="街道从上午到夜晚：日影移动，窗内与招牌的灯光依次亮起，一台机器人正在过街"></p>

<p align="center"><img src="https://embodiedos.world/media/gallery/blocks-home.jpg" width="860" alt="家具和物品，各陈列在独立的底座上：沙发、桌子、椅子、冰箱、烤箱、植物、杯子、瓶子、碗和书"></p>

<p align="center"><img src="https://embodiedos.world/media/gallery/blocks.jpg" width="860" alt="建筑、街道、门、电梯、设备和机器，各陈列在独立的底座上，另有一个空底座留给新贡献的积木"></p>

## 参与共建

项目的目标是建成一个开放的世界，供任意机器人系统在投入使用前接受整体测试。该目标需要社区共同完成，因此基础部分保持精简，积木库由全体用户共享。可请编程智能体生成一个积木，运行一次检查，然后提交 PR，或在自己的仓库中分享。体积较大的模型文件不进入 git，仅登记公开地址和校验和。

[参与贡献](docs/zh/contribute.md) · [待完成事项](docs/zh/roadmap.md#help-wanted) · [积木规范](docs/zh/block-spec.md)

## 接入系统

Claude Code、Codex、OpenCode 和 Robonix 均已在其中控制过机器人。PhyAgentOS、OM1 和 InsightOS 通过[各自的 MCP 客户端](docs/zh/connect.md#operating-systems)接入。

[文档](https://embodiedos.world/zh/) · [常见问题](docs/zh/about.md) · [使用方法](docs/zh/use.md) · [代码与接口](docs/zh/code.md) · [接入系统](docs/zh/connect.md) · [观看 Robonix 收纳瓶子](https://embodiedos.world/media/robonix.mp4) · [浏览场景](docs/zh/scenes.md)

## 快速开始

在 Windows、macOS 或 Ubuntu 上安装 [Git 和 uv](docs/zh/setup.md)。Ubuntu 还需安装 `libosmesa6` 以使用软件渲染。Windows 需要可用的 OpenGL；无 GPU 时可参考 [Windows CI 的 Mesa 配置](.github/actions/windows/action.yml)。首次测试无需模型或 API 密钥。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

请在仓库根目录运行快速开始命令，因为它要读取仓库中的测试文件和客户端脚本。首次运行会下载 Python 软件包、Panda 机械臂模型和厨房贴图。指令变更后，脚本拿起橙色杯子。脚本已知杯子的位置，因此腕部相机短暂失效不影响抓取。

<p align="center"><img src="https://embodiedos.world/media/gallery/window-watch.jpg" width="860" alt="首次测试的窗口：厨房旁的 Panda、腕部相机画面、曲线、指令和命令"></p>

窗口实时显示机器人的动作，终端应输出 `PASSED` 以及 `observer.mp4` 和 `result.json` 的路径。这一步验证安装和评分流程，不检验模型是否理解了新指令。接下来可[试运行一个预期失败的客户端](docs/zh/connect.md)，或[亲自控制机器人](docs/zh/setup.md#watch-it-live)。

后续可替换为其他系统或内容：

- 以一份简短文件[构建街道或房间](docs/zh/use.md#build-a-place)。
- 逐步[了解刚才的测试过程](docs/zh/first-episode.md)。
- [通过 ROS 2 接入](docs/zh/ros2.md)，或运行 [Robonix 的建图、导航和机械臂服务](docs/zh/robonix-services.md)。
- [接入智能体](docs/zh/agents.md)，或从[最小 gRPC 客户端](examples/minimal_os/client.py)开始。Claude Code、OpenCode 和 Codex 是已接入的客户端示例。
- [由模型构建测试](docs/zh/author.md)。在任意文件夹中向 Codex、Claude Code 或其他编程智能体发出指令：“Read https://embodiedos.world/AGENTS.md and build a library on two stories beside a street.” 智能体会安装命令、检查场景、在其中完成一项任务并展示视频。
- [记录示范数据](docs/zh/data.md)，并导出为 LeRobot v3、RLDS/TFDS 或 robomimic HDF5 格式。

## 测试内容：达成目标的全过程

多数机器人仿真器只判断策略最终是否达成目标。EmbodiedOSWorld 测试模型周围的整个系统：是否遵循变更后的指令，是否发现相机故障，是否跟上持续运行的时钟，以及过程中是否避免副作用。

| | EmbodiedOSWorld | BEHAVIOR-1K | RoboCasa | LIBERO-Pro2.0 | ManiSkill3 | Isaac Lab-Arena |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| 测试中途变更或取消指令，评分随之改变 | **是** | – | – | 部分 | – | – |
| 相机按计划黑屏，命令延迟到达 | **是** | – | 部分 | 是 | – | – |
| 模型思考期间世界持续运行 | **是** | 部分 | – | – | – | – |
| 执行禁止的动作即判定失败，事后恢复原状不予抵消 | **是** | – | 部分 | – | 部分 | 部分 |
| 被测系统通过网络接入，不限编程语言 | **是** | 是 | 部分 | 是 | – | 是 |
| 无需 GPU 即可运行 | **是** | 否 | 是 | 否 | 部分 | 否 |

短横线表示截至 2026 年 12 月 13 日，在该项目的代码和文档中未找到相关内容。[完整比较](docs/zh/comparison.md)涵盖 30 多个项目，包括相连的世界、生成的楼宇和控制机器人的智能体，并说明在哪些情形下其他项目是更合适的选择。

[快速开始工作流](https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml)覆盖 Windows、macOS 和 Linux（x86 与 Arm）。它验证默认的锁步测试，不代表能达到实时帧率。参见[渲染方式与测速结果](docs/zh/rendering.md)。

## 引用

在工作中使用 EmbodiedOSWorld 时，请引用该 GitHub 项目。

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

## 许可证

[Apache-2.0](LICENSE)。[Menagerie 模型](src/embodiedosworld/downloads/fetch_assets.py)保留其上游许可证。厨房素材及衍生的展示媒体按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名 RoboCasa Team、Lightwheel AI 和 Objaverse 贡献者。参见[固定装置](docs/zh/kitchen.md#attribution-and-modifications)、[网格修改](docs/zh/kitchen-assets.md)以及 [Poly Haven 和 ambientCG 素材](docs/zh/rendering.md#assets)。
