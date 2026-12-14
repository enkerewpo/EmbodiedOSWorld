---
layout: home
title: EmbodiedOSWorld，面向智能体的具身智能 benchmark 和机器人仿真器
titleTemplate: false
---

<Film :shots="[[0, '街道、咖啡馆和办公楼是同一个场景'], [2.9, '宇树 Go2 走上门口的台阶'], [7.1, '背上装了机械臂，它自己打开办公室的门'], [10.33, '在快递柜上按下 15 号'], [12.57, '把包裹放进背上的托盘'], [15.2, '在电梯里按三楼'], [17.1, '把包裹放到桌上'], [21.1, 'TIAGo 沿人行道前进'], [24.2, '用手指按电梯'], [28, '全部由积木搭成'], [32.6, 'Robonix 把瓶子放进冰箱'], [35.2, 'UR5e 叠起两个杯子'], [37.47, 'Robonix 倒水']]">

<p class="kind">面向具身智能的智能体操作系统测试环境</p>

# EmbodiedOSWorld

用能运转的积木搭出街道和楼房，让任何智能体控制机器人，从马路一直走进电梯。途中改指令、让设备出故障，看它怎么应对。

[怎么用](use.md) [用积木搭建](blocks.md)

</Film>

## 从街道到三楼，同一个世界 {#one-world-from-the-street-to-the-third-floor}

<Plate photo="street" alt="十字路口，办公楼剖开露出各个楼层，旁边有咖啡馆、红绿灯和树，一台机器人走在斑马线上" caption="街道、咖啡馆和办公楼都由积木搭成，处在同一个物理场景里。为了拍这张图，办公楼的正面没有画出" />

TIAGo 穿过街道，走上坡道，通过自动门，用手指按电梯，在三楼走出来。宇树 Go2 则走楼梯上去。途中不加载任何东西，机器人也不会瞬间跳位。

<div class="catalog">

<Plate title="在街上" clip="walk" alt="TIAGo 走在办公楼坡道旁的人行道上" caption="带 RTK 的卫星定位，直到被建筑挡住" link="/zh/positioning.html" />

<Plate title="进门" clip="door" alt="TIAGo 从自动玻璃门进入" caption="门感应到机器人，自己打开" link="/zh/blocks.html" />

<Plate title="坐电梯上楼" clip="press" alt="TIAGo 按下电梯按钮，按钮亮起" caption="用手指按下真正的按钮，按钮亮起，轿厢过来" link="/zh/scenes.html#street-and-office" />

<Plate title="到达三楼" clip="exit" alt="电梯门打开，TIAGo 开出来" caption="电梯自己安排停靠，自己开门关门" link="/zh/scenes.html#street-and-office" />

<Plate title="上门口的台阶" clip="steps" alt="Go2 爬上办公楼门前的台阶" caption="机器狗不需要走坡道" link="/zh/robots.html#unitree-go2" />

<Plate title="爬楼梯" clip="stairs" alt="从侧面看 Go2 爬楼梯" caption="靠自己的四条腿上到二楼，再走下来" link="/zh/robots.html#unitree-go2" />

</div>

## 机器狗跑完整趟差事 {#a-whole-errand-on-four-legs}

背着松灵 PiPER 机械臂的宇树 Go2 从三楼的房间出发，到街边的快递柜取出包裹，再送上楼放到桌上。门、按钮和包裹都是被机器人碰到才会动。

<div class="catalog">

<Plate title="开门" clip="dog_door" alt="带机械臂的 Go2 压下把手，把门推开" caption="压下把手收回锁舌，再靠四条腿把门推开" link="/zh/robots.html#with-an-arm" />

<Plate title="按下格口号" clip="dog_key" alt="夹爪按下快递柜的 15 号键，15 号格口弹开" caption="15 号键亮起，15 号格口弹开" link="/zh/robots.html#with-an-arm" />

<Plate title="取出包裹" clip="dog_take" alt="Go2 从打开的格口取出包裹" caption="包裹重 350 g，全靠摩擦夹住" link="/zh/robots.html#with-an-arm" />

<Plate title="放到背上" clip="dog_stow" alt="机械臂把包裹放进 Go2 背上的托盘" caption="腾出手来，好按电梯" link="/zh/robots.html#with-an-arm" />

<Plate title="选三楼" clip="dog_floor" alt="Go2 在电梯里按下三楼按钮" caption="两块面板上的三楼灯同时亮起" link="/zh/robots.html#with-an-arm" />

<Plate title="送到桌上" clip="dog_desk" alt="Go2 把包裹立在桌上" caption="全程约 300 仿真秒" link="/zh/robots.html#with-an-arm" />

</div>

整套动作由[一个简短的 Python 文件](robots.md#with-an-arm)完成。那一节也写明了哪些地方比真实楼宇容易。

## 能运转的积木 {#blocks-that-work}

场景里的一切都是积木：杯子和瓶子、桌子和椅子、门、电梯，直到整栋楼。一个积木包含外形、材质、活动部件，以及让它运转的程序。用一个简短的文本文件就能把积木拼起来，不用 3D 编辑器，也不用下载庞大的素材包。

<div class="ways">
<div>

### 摆放积木 {#place-them}

```json
{"blocks": [
  {"block": "road", "at": [0, 0]},
  {"block": "building", "name": "clinic", "at": [0, 12],
   "options": {"floors": [{
    "rooms": {
     "lobby": {"x": [-4, 2], "y": [-4, 4]},
     "lab": {"x": [2, 7], "y": [-4, 4]}},
    "doors": [
     {"from": "outside", "to": "lobby", "side": "south",
      "kind": "automatic_door"},
     {"from": "lobby", "to": "lab", "width": 1.2}]}]}},
  {"block": "desk", "on": "clinic:lab", "at": [1, 2]}
]}
```

[描述一整栋建筑](author.md#a-building) · [全部积木](blocks.md#the-blocks-that-come-with-it)

</div>
<div>

### 或者自己写 {#or-write-your-own}

```python
class WallLamp(Block):
    def build(self, a):
        self.lamp = a.light("lamp", (0, 0, 1.6), (.2, .2))
        self.button = a.button("push", (0, 0, 1.1))

    def step(self):
        if self.button.pressed:
            self.lamp.on = not self.lamp.on
```

[写一个积木](blocks.md#write-a-block)

</div>
</div>

<Plate photo="blocks-home" :tall="2250" alt="家具和物品，各放在一个底座上：沙发、扶手椅、桌子、椅子、书架、冰箱、烤箱、植物、杯子、马克杯、玻璃杯、瓶子、碗、盘子、书、篮子和包裹" caption="家具和物品。门和抽屉能打开，小东西都能拿起来" />

<Plate photo="blocks" :tall="1700" alt="建筑、街道、门、电梯、设备和街道设施，各放在一个底座上，还有一个空底座留给你" caption="建筑、街道、设备和机器。空着的底座留给你" />

目前一共 64 个积木，每个都由程序检查过，有按钮的会逐个按下。缺哪一个，就让你的编程智能体做出来，再[分享给大家](contribute.md)。

## 按下按钮，就有反应 {#press-a-button-and-something-happens}

积木不只有外形。按钮、逻辑、电机、灯和屏幕是一个整体，机器人可以像使用真东西一样使用它。下面每段画面都来自一次仿真，看看按下之后会发生什么。

<Functions />

手机、家电、电梯、门、机器，凡是有按钮的东西都可以这样描述，[大约 40 行代码](blocks.md#functions)。

## 可以测试什么 {#what-you-can-test-in-it}

<Features />

## 工作原理 {#how-it-works}

真实机器人能看到什么，你的系统就只能看到什么。物体的真实位置和评分只有 EmbodiedOSWorld 知道。

<Framework />

## 指令会变，设备会坏 {#orders-change-and-devices-fail}

指令、故障和规则都排在同一条时间线上，所以每个系统都会在同一时刻遇到同样的意外。下面是安装后运行的第一次测试。

<Timeline />

你可以[编写自己的时间线](events.md)，也可以用[实时模式](world.md)，让时钟在模型思考时继续走。

## 接入任何系统 {#connect-any-system}

下面几种方式对所有系统开放。编程智能体可以先用工具看一看周围，再写一个程序完成剩下的工作。

<div class="ways">

<div>

### 编写程序 {#write-a-program}

导入库，直接控制机器人。下面的程序量出黄色方块的位置，然后把它拿起来。

```python
from embodiedosworld import Robot

robot = Robot("panda")
picture = robot.camera.capture()
block = picture.point(350, 341)
above = block + [0, 0, .12]

robot.gripper.open()
robot.arm.move_tcp(above)
robot.arm.move_tcp(block - [0, 0, .02])
robot.gripper.close(force=20)
robot.arm.move_tcp(above)
```

`Robot("panda")` 在你自己的进程里启动仿真。正式测试时写成 `Robot()`，其余代码不用改。

[用 Python 还能做什么](agents.md#write-a-program)

</div>

<div>

### 通过 MCP 调用工具 {#call-tools-over-mcp}

`capture`、`move_tcp`、`set_gripper`、`navigate` 等工具，任何 MCP 客户端都能用。在 Claude Code 里只要这一条命令。

```sh
claude mcp add embodiedosworld -- \
  uv run eow mcp --robot panda
```

### 使用 shell {#use-a-shell}

在正式测试里，同样的工具也能以命令的形式使用。每条命令都输出 JSON。

```sh
eow call inbox
eow call capture '{"camera": "wrist"}'
```

### 使用 gRPC {#speak-grpc}

一个[接口文件](connect.md)就能接入完整的系统，语言不限。传感器数据和指令从数据流里来，命令沿同一条流发回。

```proto
service World {
  rpc Run(stream Input) returns (stream Output);
}
```

</div>

</div>

### 已经接入的系统 {#what-has-been-connected}

| 系统 | 怎样控制机器人 | 目前测试到哪一步 |
| --- | --- | --- |
| Claude Code、Codex、OpenCode | 写程序导入库、MCP 工具或 shell | [完整测试](agents.md#trial)，走 MCP |
| Gemini CLI、Cursor、GitHub Copilot、Qwen Code、Cline | 同样的三种方式。它们都支持 MCP，也都能执行命令 | 还没有试过 |
| [Robonix](https://github.com/syswonder/robonix) | 由模型编写 Python，调用相机和机械臂 | [把瓶子放进冰箱](robonix.md) |
| [PhyAgentOS](https://github.com/PhyAgentOS/PhyAgentOS-core)、[OM1](https://github.com/OpenMind/OM1)、[InsightOS](https://github.com/insightos-community/Semantic-Framework) | MCP 工具，使用各自已有的客户端 | [只验证了连接](connect.md#operating-systems)，还没有完整测试 |
| [ROSClaw](https://github.com/ros-claw/rosclaw)、[ABot-Claw](https://github.com/amap-cvlab/ABot-Claw)、[AEROS](https://github.com/s20sc/embodied-capability-modules) | 程序，因为它们的机器人代码用 Python 编写 | 还没有试过 |

## 测试也由智能体搭建 {#agents-build-the-tests-too}

在任何文件夹里向编程智能体提一个要求就行。它用一条命令装好需要的东西，不用打开 3D 编辑器。

```text
Read https://embodiedos.world/AGENTS.md.
Build a small study with a window, and a task in which the robot
tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate title="它搭出房间" clip="build" alt="书房一步步搭起来：墙、沙发、书架和物品依次出现，碰到墙的扶手椅变红，然后挪开" caption="一个积木一个积木地搭：墙、沙发、书架、马克杯。哪里有碰撞，检查程序会用日常语言指出来。" link="/zh/author.html" />

<Plate title="它证明任务可解" clip="solve" alt="Panda 把蓝色和黄色方块放进木盒，红色马克杯留在原处，三条目标依次打勾" caption="它用 BDDL 写出目标，再写一个能达成目标的程序。你会得到视频和测试文件。画面为 2.4 倍速。" link="/zh/author.html" />

</div>

## 选择画面效果 {#choose-how-it-looks}

改一项设置就能更换渲染器，物理仿真不变。

<div class="catalog">

<Plate title="Classic" photo="kitchen-classic" alt="纯色渲染的厨房" caption="纯色画面，任何电脑都能运行" link="/zh/rendering.html" />

<Plate title="Filament" photo="kitchen-filament" alt="同一个厨房，有木纹、反射和阳光" caption="在 GPU 上实时绘制贴图、反射和太阳阴影" link="/zh/rendering.html" />

<Plate title="Cycles" photo="modeled" alt="同一个厨房，路径追踪渲染" caption="用路径追踪制作图片和视频，每张需要几秒到一分钟" link="/zh/rendering.html" />

</div>

GPU 可有可无。BEHAVIOR-1K 和 Isaac Lab-Arena 没有 NVIDIA GPU 就无法运行，ManiSkill3 绘制图像需要 GPU。

## 与其他仿真器比较 {#beside-other-simulators}

有的项目连通了街道和房屋，有的能生成楼房，有的让智能体控制机器人。在这里，它们是同一个世界，里面的每件事都由机器人亲自完成。

<Versus world />

大多数仿真器只问机器人有没有达成目标。EmbodiedOSWorld 还要看整个系统在过程中表现如何。

<Versus />

“只有这里有”是与各表中的项目相比。短横线表示，截至 2026 年 12 月 14 日，我们在该项目的代码、文档或论文里没有找到相应内容。[完整比较](comparison.md)收录了 30 多个项目并附有出处，也说明了什么情况下更适合选用其他项目。

## Robonix 把瓶子放进冰箱 {#robonix-puts-a-bottle-in-the-fridge}

<div class="replay">
<figure>
<Movie name="robonix" picture="robonix" label="Robonix 控制 Panda 机械臂，把瓶子放进冰箱" />
</figure>
<div>

[Robonix](https://github.com/syswonder/robonix) 是面向具身智能的智能体操作系统。在这里，它的模型能拿到相机图像和关节读数，但拿不到物体的位置。它自己测出门把手在哪里，打开门，把瓶子放到搁板上，再把门关好。

[看它怎样找到把手](robonix.md)

</div>
</div>

## 机器人 {#robots}

目前有八种机器人：固定机械臂、带轮子的机械臂、机器狗和带机械臂的机器狗。它们都用[同一套接口](hardware.md)，同一个程序可以在每种机器人上运行。你的系统连接时会读到关节、相机和各项限制。

<div class="catalog">

<Plate title="Franka Panda" clip="real" alt="Panda 在厨房里拿起红色马克杯" caption="7 个关节，80 mm 平行夹爪" link="/zh/robots.html#franka-panda" />

<Plate title="PAL TIAGo" clip="table" alt="TIAGo 把方块放到花园的桌上" caption="7 关节机械臂、升降躯干和轮式底盘" link="/zh/robots.html#pal-tiago" />

<Plate title="Universal Robots UR5e" clip="stack" alt="UR5e 把一个杯子叠到另一个上" caption="6 个关节，Robotiq 2F-85 夹爪" link="/zh/robots.html#universal-robots-ur5e" />

<Plate title="Kinova Gen3" clip="mug" alt="Gen3 在台面上方提起马克杯" caption="7 个关节，Robotiq 2F-85 夹爪" link="/zh/robots.html#kinova-gen3" />

<Plate title="UFACTORY xArm7" clip="bowl" alt="xArm7 把杯子放进木碗" caption="7 个关节，xArm 夹爪" link="/zh/robots.html#ufactory-xarm7" />

<Plate title="AgileX PiPER" photo="piper" alt="垫座上的 PiPER，旁边是杯子" caption="6 个关节，70 mm 夹爪" link="/zh/robots.html#agilex-piper" />

<Plate title="宇树 Go2" clip="climb" alt="Go2 走下写字楼的楼梯" caption="四条腿，带一个相机，能上下楼梯" link="/zh/robots.html#unitree-go2" />

<Plate title="宇树 Go2 + PiPER" clip="dog_door" alt="背着机械臂的 Go2 压下把手，把门推开" caption="18 个关节，70 mm 夹爪，背上有托盘" link="/zh/robots.html#with-an-arm" />

</div>

## 场景由你设计 {#scenes}

场景完全由你来设计：在一个文本文件里把街道、楼宇、房间、机器和物品自由组合，也可以把需求告诉你的编程智能体，让它来搭。下面这些只是示例，供你参考和改造。

<div class="catalog">

<Plate title="街角" clip="cross" alt="行人灯变绿后，TIAGo 走过斑马线" caption="红绿灯、人行道、坡道、咖啡馆和写字楼" link="/zh/scenes.html#street-and-office" />

<Plate title="两层的图书馆" photo="library" alt="街边的红砖图书馆，门口有台阶和坡道" caption="由房间和门的列表生成，有电梯、楼梯和两个出入口" link="/zh/scenes.html#library" />

<Plate title="工厂车间" clip="shop" alt="方块在传送带上移动，TIAGo 开向传送带" caption="能运东西的传送带、货架和工作台" link="/zh/blocks.html" />

<Plate title="公寓" clip="room" alt="Panda 在客厅的桌上移动方块" caption="客厅、走廊和书房" link="/zh/scenes.html#apartment" />

<Plate title="从房间到花园" clip="leave" alt="TIAGo 夹着方块开出敞开的门" caption="餐厅直接通向露台" link="/zh/scenes.html#indoors-to-outdoors" />

<Plate title="厨房" photo="modeled" alt="厨房中岛、橱柜和打开的窗" caption="每扇门、每个抽屉和每件电器都能打开" link="/zh/scenes.html#modeled-kitchen" />

</div>

[用积木搭一个场景](blocks.md)，或者[让模型来搭](author.md)。

## 任务也由你来写 {#tasks}

要机器人做到什么，由你决定，场景和机器人都可以任选。用 BDDL 写出想要的结果，条件可以自由组合：东西在哪里、什么开着、电梯或机器处于什么状态。怎么做到，由机器人自己决定。下面是几个示例。

<div class="catalog">

<Plate title="上到三楼" clip="exit" alt="电梯门打开，TIAGo 开出来" caption="从街上出发，轮式机器人只能坐电梯上去" link="/zh/tasks.html" />

<Plate title="打开 7 号快递柜" clip="locker" alt="TIAGo 按下按键，7 号柜门弹开" caption="等绿灯，过马路，按对按键" link="/zh/tasks.html" />

<Plate title="及时停下传送带" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="赶在东西掉下去之前" link="/zh/tasks.html" />

<Plate title="倒水" clip="pour" alt="Panda 倾斜橙色马克杯，水流进蓝色的碗" caption="至少 80% 的水进入碗中" link="/zh/tasks.html" />

<Plate title="把瓶子放进冰箱" clip="fridge" alt="Panda 把瓶子放进打开的冰箱" caption="瓶子直立在里面，门关好" link="/zh/tasks.html" />

<Plate title="叠放两个杯子" clip="stack" alt="UR5e 把一个杯子叠到另一个上" caption="两个都直立，夹爪都已松开" link="/zh/tasks.html" />

</div>

[写一个任务](tasks.md#how-a-task-is-written)

## 在你的电脑上试一试 {#start}

一台 Mac 或装了 Ubuntu 的电脑就够了，不需要显卡，也不需要任何 AI 公司的账号。先装两个免费工具，[Git 和 uv](setup.md)，再把下面三行复制到终端里。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

第一次运行要下载 Python 软件包和一个机械臂模型，需要几分钟。然后它会从头到尾跑完一次测试：先让机械臂去放马克杯，中途改成拿起橙色杯子，它的相机还会黑屏半秒。结束时终端显示 `VALID — PASS` 和一个文件夹的名字，测试的录像 `observer.mp4` 就在里面。

这次测试里，控制机械臂的是一小段脚本。接下来换上你自己的东西。

<div class="paths">

[**测试一个系统** 智能体、操作系统或你自己的程序](use.md#test-a-system)

[**搭一个地方** 街道、办公楼或房间，用一句话或一个小文件](use.md#build-a-place)

[**做一个积木** 有自己逻辑的设备或建筑](use.md#make-a-block)

[**测试一个策略** 导航模型和操作模型](use.md#test-a-policy)

</div>

## 和我们一起建 {#build-it-with-us}

我们想建一个开放的世界，让任何机器人系统在真正面对人之前，都能在里面接受整体测试。这件事一个团队做不完，所以基础部分保持很小，积木库属于所有人。

<div class="steps">

1. **做**一个积木、一个地点或一种材质，大部分工作可以交给你的编程智能体。
2. **查**一遍，一条命令就会按下按钮、拍好图片。
3. **分享**出来，提交 PR，或放在自己的仓库里。别人加一行就能用。

</div>

文本放进 git，大模型文件放在公开地址并附上校验和，所以克隆下来的仓库一直很小。你做的东西，作者始终是你。

[怎样贡献](contribute.md) · [还缺什么](roadmap.md#help-wanted) · [规范](block-spec.md)

## 引用 EmbodiedOSWorld {#cite-embodiedosworld}

如果你在工作中使用了 EmbodiedOSWorld，请引用这个 [GitHub 项目](https://github.com/enkerewpo/EmbodiedOSWorld)。

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

<div class="evaluation">

图片由 Cycles 根据仿真场景渲染。厨房物体改编自 [RoboCasa 团队、Lightwheel AI 和 Objaverse 贡献者](kitchen-assets.md#attribution-and-modifications)的作品（CC BY 4.0）。另见[机器人模型许可证](robots.md#model-licenses)和[场景署名](scenes.md#assets-and-licenses)。

</div>
