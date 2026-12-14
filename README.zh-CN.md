# EmbodiedOSWorld

[English](README.md) · 简体中文

**用能运转的积木搭出街道和楼房，让任何智能体控制机器人，从马路一直走进电梯。途中改指令、让设备出故障，看它怎么应对。**

EmbodiedOSWorld 是开源的具身智能仿真器和评测环境（benchmark），测试控制机器人的大模型智能体、编程智能体、智能体操作系统、VLA 和 VLN 策略，室内室外是同一个世界。[OSWorld](https://osworld-v1.xlang.ai/) 测试操作电脑的智能体，EmbodiedOSWorld 测试控制机器人的系统。

<p align="center"><a href="https://embodiedos.world/zh/"><img src="docs/media/gallery/street.jpg" width="860" alt="十字路口旁的办公楼剖开露出各层，旁边是咖啡馆、红绿灯和树，机器人正在过斑马线"></a></p>

<p align="center"><img src="docs/media/moves.webp" width="860" alt="宇树 Go2 走上门口的台阶，用背上的机械臂开门、把包裹放到桌上；TIAGo 按下电梯按钮"></p>

- **用[积木](docs/zh/blocks.md)搭建。** 场景里的一切都是积木：杯子和瓶子、桌子和椅子、电梯、红绿灯、传送带，直到整栋楼。一个积木包含外形、材质、活动部件和让它运转的程序。把它们写进一个简短的文本文件就行，也可以[自己做](docs/zh/inside-a-block.md)，不用 3D 编辑器，也不用下载庞大的素材包。
- **场景和任务由你设计。** 搭什么地方、用哪种机器人、要达到什么结果，都由你决定。自带的街道、房间和任务只是[示例](docs/zh/tasks.md)，可以照着改。
- **室内外是同一个世界。** [TIAGo](docs/zh/scenes.md#street-and-office) 穿过街道，走上坡道，通过自动门，用手指按电梯，在三楼走出来，全程在一个物理场景里。[宇树 Go2](docs/zh/robots.md#unitree-go2) 走楼梯，背上机械臂后还能[下楼取快递](docs/zh/robots.md#with-an-arm)。
- **带 RTK 的[卫星定位](docs/zh/positioning.md)。** 靠近楼房时变差，进门后消失。
- **按下按钮，就有反应。** 手机、咖啡机、洗衣机、快递柜，外形、按钮、逻辑、电机和屏幕一起描述，[只要两个小文件](docs/zh/blocks.md#functions)。
- **测试由智能体搭建。** 让编程智能体做[一栋多层建筑](docs/zh/author.md#a-building)、一项任务或一个新积木。它只要列出房间和门，墙、楼梯、台阶和坡道都会自动生成。检查程序用日常语言指出问题，并说明机器人能不能走到每个房间。
- **按时出意外。** [指令会变](docs/zh/events.md)，相机、机械臂、夹爪、轮子、里程计和卫星定位会出故障，世界不会停下来等。
- **评分看真实结果。** 仿真的每一毫秒都检查 BDDL 目标。
- **[八种机器人](docs/zh/robots.md)。** Franka Panda、UR5e、Kinova Gen3、xArm7、AgileX PiPER，移动操作机器人 PAL TIAGo，以及机器狗宇树 Go2 和背着 PiPER 机械臂的 Go2。它们共用[一套接口](docs/zh/hardware.md)。两种机器狗的步态权重都在代码仓库里。
- **任何系统都能接入。** 编程智能体、智能体操作系统、大模型、导航和操作策略，可以写程序导入 [Python 库](docs/zh/agents.md#write-a-program)，也可以用 MCP、shell 或 gRPC。

<p align="center"><img src="docs/media/gallery/blocks-home.jpg" width="860" alt="家具和物品，各放在一个底座上：沙发、桌子、椅子、冰箱、烤箱、植物、杯子、瓶子、碗和书"></p>

<p align="center"><img src="docs/media/gallery/blocks.jpg" width="860" alt="建筑、街道、门、电梯、设备和机器，各放在一个底座上，还有一个空底座留给你"></p>

## 快速开始

你需要一台 Mac 或装了 Ubuntu 的电脑，以及两个免费工具，[Git 和 uv](docs/zh/setup.md)。不需要显卡，也不需要 AI 账号。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

第一次运行要下载 Python 软件包和一个机械臂模型，需要几分钟。然后由一小段脚本完成一次测试：先让机械臂去放马克杯，中途改成拿起橙色杯子，相机还会黑屏半秒。结束时显示 `VALID — PASS` 和一个文件夹的名字，录像 `observer.mp4` 就在里面。

接下来换上你自己的东西，看[怎么用](docs/zh/use.md)：测试一个系统、搭一个地方、做一个积木，或者接入导航和操作模型。已经有三维模型的话，看[使用自己的模型和贴图](docs/zh/models.md)。[代码和接口](docs/zh/code.md)说明每个文件的用途。

## 一起建设

我们想建一个开放的世界，让任何机器人系统在接触人之前都能完整地测试一遍。这件事靠一个团队做不完，所以基础部分保持精简，积木库属于所有人。让你的编程智能体做一个积木，运行一次检查，然后提交 pull request，或者放在自己的仓库里分享。体积大的文件不进 git，只登记公开地址和校验值。

[怎样贡献](docs/zh/contribute.md) · [还缺什么](docs/zh/roadmap.md#help-wanted) · [积木规范](docs/zh/block-spec.md)

## 引用

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

许可证和素材来源见[英文版](README.md#license)。
