---
layout: home
title: EmbodiedOSWorld，面向智能体的具身智能测试环境与机器人仿真器
titleTemplate: false
---

<Film :shots="[[0, '街道、咖啡馆与办公楼处于同一场景'], [3.4, '宇树 Go2 登上入口台阶'], [7.6, '加装机械臂后，自主打开办公室的门'], [10.83, '在快递柜上按下 15 号键'], [13.07, '将包裹放入背部托盘'], [15.7, '在电梯内按下三楼按钮'], [17.6, '将包裹放置在桌面'], [21.6, 'TIAGo 沿人行道行进'], [24.7, '用夹爪手指按下电梯按钮'], [28.5, '全部场景由积木构成'], [33.1, 'Robonix 将瓶子放入冰箱'], [35.7, 'UR5e 叠放两个杯子'], [37.97, 'Robonix 倒水']]">

<p class="kind">面向具身智能的智能体操作系统测试环境</p>

# EmbodiedOSWorld

以具备功能的积木构建街道与楼宇，由任意智能体控制机器人，从街道行进至电梯与楼上房间。测试过程中可变更指令、注入设备故障，并评估系统的应对。

[使用方法](use.md) [积木](blocks.md)

</Film>

## 测试能力 {#what-you-can-test-in-it}

<Features />

## 工作原理 {#how-it-works}

被测系统只能获得真实机器人可以感知的信息。物体的真实位置和评分仅由 EmbodiedOSWorld 掌握。

<Framework />

## 从街道到三楼的连续场景 {#one-world-from-the-street-to-the-third-floor}

TIAGo 从人行道行进至三楼，并用夹爪手指呼叫电梯。宇树 Go2 可经楼梯上楼；搭载松灵 PiPER 机械臂后，可从街边的快递柜取出包裹并送至三楼桌面。街道、咖啡馆与办公楼处于同一物理场景。整个过程不加载新场景，机器人位置始终连续。

<div class="catalog">

<Plate title="街道" clip="walk" alt="TIAGo 在办公楼坡道旁的人行道上行进" caption="支持 RTK 的卫星定位，受建筑遮挡影响" link="/zh/positioning.html" />

<Plate title="自动门" clip="door" alt="TIAGo 通过自动玻璃门" caption="感应到机器人后自动开启" link="/zh/blocks.html" />

<Plate title="呼叫电梯" clip="press" alt="TIAGo 按下电梯按钮，按钮亮起" caption="按下实体按钮后，指示灯亮起，轿厢到达" link="/zh/scenes.html#street-and-office" />

<Plate title="楼梯" clip="stairs" alt="Go2 上楼梯的侧视图" caption="以四足步态上至二楼并返回" link="/zh/robots.html#unitree-go2" />

<Plate title="选择格口" clip="dog_key" alt="夹爪按下快递柜的 15 号键，15 号格口开启" caption="15 号键亮起，对应格口开启" link="/zh/robots.html#with-an-arm" />

<Plate title="送达" clip="dog_desk" alt="Go2 将包裹立放在桌面" caption="全程约 300 仿真秒" link="/zh/robots.html#with-an-arm" />

</div>

Go2 的取件任务由[一个 Python 脚本](robots.md#with-an-arm)完成。该节同时说明了相对真实楼宇所作的简化。

## 昼夜变化 {#from-morning-to-night}

在场景文件中设定时刻，太阳与天空随之变化，街灯、室内灯具和店铺招牌在黄昏时自动点亮。机器人工作期间，程序或事件可以更改时刻，因此同一任务可以分别在正午和夜间进行测试。

<Plate clip="day-night" alt="街道从上午到夜晚：日影移动，窗内与招牌的灯光依次亮起，一台机器人正在过街" caption="9:00 至 21:12 的街道，由 Cycles 路径追踪渲染" />

```json
"light": {"time": "20:45", "sky": "clear"}
```

全部设置见[昼夜光照](author.md#day-and-night)，其他仿真器的支持情况见[比较页](comparison.md#day-and-night)。Filament 可实时绘制相同的灯具、太阳和天空。

## 具备功能的积木 {#blocks-that-work}

场景中的所有对象均为积木，范围从杯子、桌椅、门、电梯到整栋建筑。每个积木包含外形、材质、活动部件和控制程序。场景由文本文件描述积木的组合，无需 3D 编辑器或大型素材包。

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

### 编写积木 {#or-write-your-own}

```python
class WallLamp(Block):
    def build(self, a):
        self.lamp = a.light("lamp", (0, 0, 1.6), (.2, .2))
        self.button = a.button("push", (0, 0, 1.1))

    def step(self):
        if self.button.pressed:
            self.lamp.on = not self.lamp.on
```

[积木编写方法](blocks.md#write-a-block)

</div>
</div>

<Plate photo="blocks-home" :tall="2250" alt="陈列在底座上的家具和物品：沙发、扶手椅、桌子、椅子、书架、冰箱、烤箱、植物、杯子、马克杯、玻璃杯、瓶子、碗、盘子、书、篮子和包裹" caption="家具与物品。柜门和抽屉可开启，小型物体可抓取" />

<Plate photo="blocks" :tall="1700" alt="陈列在底座上的建筑、街道、门、电梯、设备和街道设施，另有一个空底座" caption="建筑、街道、设备与机器。空底座预留给新贡献的积木" />

目前共有 64 个积木，均通过程序检查，其中所有按钮都经过按压测试。缺少的积木可由编程智能体编写，并[贡献到积木库](contribute.md)。

## 可操作的设备 {#press-a-button-and-something-happens}

按钮、逻辑、电机、灯和屏幕在同一积木中描述，机器人可按实际设备的方式操作。以下画面均录自仿真，展示按下按钮后的响应。

<Functions />

手机、家电、电梯、门和机器等带按钮的设备均可按此方式描述，[代码约 40 行](blocks.md#functions)。

## 指令变更与设备故障 {#orders-change-and-devices-fail}

指令、故障和规则按同一时间线触发，各被测系统在相同时刻面对相同事件。下图为安装后首次运行的测试。

<Timeline />

时间线可[自行编写](events.md)。在[实时模式](world.md)下，仿真时钟在模型推理期间持续推进。

## 系统接入 {#connect-any-system}

以下方式适用于所有系统，且可组合使用。例如，编程智能体可先通过工具观察环境，再编写程序完成后续操作。

<div class="ways">

<div>

### 编写程序 {#write-a-program}

导入 Python 库后即可直接控制机器人。以下程序测量黄色方块的位置并将其抓起：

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

`Robot("panda")` 在当前进程内启动仿真。正式测试时改为 `Robot()`，其余代码保持不变。

[Python 接口说明](agents.md#write-a-program)

### 使用 ROS 2 {#use-ros-2}

导航、建图和机械臂软件可通过常用的话题和动作接入。[slam_toolbox 和 Nav2](robonix-services.md) 已在图书馆和街道场景中运行。

```sh
ros2 topic echo /scan
ros2 topic pub --rate 10 /cmd_vel \
  geometry_msgs/msg/Twist "{linear: {x: 0.3}}"
```

[话题、动作与启动方法](ros2.md)

</div>

<div>

### 通过 MCP 调用工具 {#call-tools-over-mcp}

任意 MCP 客户端均可调用 `capture`、`move_tcp`、`set_gripper`、`navigate` 等工具。在 Claude Code 中运行以下命令即可添加：

```sh
claude mcp add embodiedosworld -- \
  uv run eow mcp --robot panda
```

### 使用 shell {#use-a-shell}

相同的工具也以命令形式提供。第一条命令启动机器人并保持运行，其余命令在另一终端中执行并输出 JSON：

```sh
uv run eow robot panda
uv run eow call state
uv run eow call capture '{"camera": "wrist"}'
```

### 使用 gRPC {#speak-grpc}

完整的系统可通过一个[接口文件](connect.md)接入，不限编程语言。传感器数据和指令由数据流下发，命令经同一数据流返回：

```proto
service World {
  rpc Run(stream Input) returns (stream Output);
}
```

</div>

</div>

### 已经接入的系统 {#what-has-been-connected}

| 系统 | 控制方式 | 测试进展 |
| --- | --- | --- |
| Claude Code、Codex、OpenCode | Python 程序、MCP 工具或 shell | 已通过 MCP 完成[完整测试](agents.md#trial) |
| Gemini CLI、Cursor、GitHub Copilot、Qwen Code、Cline | 同上。均支持 MCP 和命令执行 | 尚未测试 |
| [Robonix](https://github.com/syswonder/robonix) | 由模型编写 Python 程序，调用相机和机械臂；其服务通过 ROS 2 接入 | 已完成[将瓶子放入冰箱](robonix.md)的任务，并已运行[建图、导航和机械臂服务](robonix-services.md) |
| [PhyAgentOS](https://github.com/PhyAgentOS/PhyAgentOS-core)、[OM1](https://github.com/OpenMind/OM1)、[InsightOS](https://github.com/insightos-community/Semantic-Framework) | 通过各自已有的 MCP 客户端调用工具 | 已[验证连接](connect.md#operating-systems)，尚未进行完整测试 |
| [ROSClaw](https://github.com/ros-claw/rosclaw)、[ABot-Claw](https://github.com/amap-cvlab/ABot-Claw)、[AEROS](https://github.com/s20sc/embodied-capability-modules) | Python 程序，与其机器人代码的语言一致 | 尚未测试 |

## 由智能体构建测试 {#agents-build-the-tests-too}

在任意目录下向编程智能体提出需求，智能体以一条命令安装所需组件，无需使用 3D 编辑器。示例如下：

```text
Read https://embodiedos.world/AGENTS.md.
Build a small study with a window, and a task in which the robot
tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate title="构建房间" clip="build" alt="书房的构建过程：墙体、沙发、书架和物品依次出现，与墙体碰撞的扶手椅显示为红色，随后被移开" caption="依次放置墙体、沙发、书架和马克杯。检查程序以文字说明碰撞位置。" link="/zh/author.html" />

<Plate title="验证任务可解" clip="solve" alt="Panda 将蓝色和黄色方块放入木盒，红色马克杯保持原位，三项目标依次达成" caption="智能体用 BDDL 编写目标，并编写程序达成该目标，输出视频和测试文件。画面为 2.4 倍速。" link="/zh/author.html" />

</div>

## 渲染方式 {#choose-how-it-looks}

渲染器可通过一项设置切换，不影响物理仿真。各类计算机对应的命令见[设置表](render-profiles.md#setup)。

<div class="catalog">

<Plate title="Classic" photo="kitchen-classic" alt="纯色渲染的厨房" caption="纯色画面，适用于任何计算机" link="/zh/rendering.html" />

<Plate title="Filament" photo="kitchen-filament" alt="同一个厨房，有木纹、反射和阳光" caption="由 GPU 实时绘制贴图、反射和日光阴影" link="/zh/rendering.html" />

<Plate title="Cycles" photo="modeled" alt="同一个厨房，路径追踪渲染" caption="以路径追踪生成图片和视频，每帧需要数秒至一分钟" link="/zh/rendering.html" />

</div>

支持 Windows、macOS 和 Linux，GPU 为可选配置。作为对比，Isaac Sim 6.0 的最低配置为 [GeForce RTX 4080](comparison.md#where-it-runs)，ManiSkill3 的图像渲染依赖 GPU。[各场景的渲染速度](rendering.md#speed)列出了 Mac 与 NVIDIA 设备的实测数据。

## 与其他仿真器比较 {#beside-other-simulators}

现有项目分别实现了街道与房屋的连通、建筑生成或由智能体控制机器人。EmbodiedOSWorld 将这些能力置于同一场景，其中的操作均由机器人完成。

<Versus world />

多数仿真器仅判断机器人是否达成目标。EmbodiedOSWorld 同时评估整个系统在执行过程中的行为。

<Versus />

短横线表示截至 2026 年 12 月 15 日，在该项目的代码、文档或论文中未找到相应内容。Isaac Sim、Gazebo、Webots 等仿真器同样支持 ROS 2，传感器与版本的对比见 [ROS 2 页面](ros2.md#compare)。[完整比较](comparison.md)收录 30 余个项目并附出处，同时说明了更适合选用其他项目的情形。

## Robonix 将瓶子放入冰箱 {#robonix-puts-a-bottle-in-the-fridge}

<div class="replay">
<figure>
<Movie name="robonix" picture="robonix" label="Robonix 控制 Panda 机械臂，将瓶子放入冰箱" />
</figure>
<div>

[Robonix](https://github.com/syswonder/robonix) 是面向具身智能的智能体操作系统。在该测试中，模型可获取相机图像和关节读数，无法获取物体的真实位置。系统自行测量门把手的位置，打开冰箱门，将瓶子放置在搁板上，并关闭冰箱门。

[执行过程详解](robonix.md)

</div>
</div>

## 机器人 {#robots}

目前支持八种机器人，包括固定机械臂、移动操作机器人、四足机器人和搭载机械臂的四足机器人。各机器人采用[统一接口](hardware.md)，同一程序可在不同机器人上运行。系统连接时可读取关节、相机和各项限制参数。

<div class="catalog">

<Plate title="Franka Panda" clip="real" alt="Panda 在厨房中抓起红色马克杯" caption="7 个关节，80 mm 平行夹爪" link="/zh/robots.html#franka-panda" />

<Plate title="PAL TIAGo" clip="table" alt="TIAGo 将方块放置在花园的桌面" caption="7 关节机械臂、升降躯干和轮式底盘" link="/zh/robots.html#pal-tiago" />

<Plate title="Universal Robots UR5e" clip="stack" alt="UR5e 将一个杯子叠放在另一个杯子上" caption="6 个关节，Robotiq 2F-85 夹爪" link="/zh/robots.html#universal-robots-ur5e" />

<Plate title="Kinova Gen3" clip="mug" alt="Gen3 在台面上方提起马克杯" caption="7 个关节，Robotiq 2F-85 夹爪" link="/zh/robots.html#kinova-gen3" />

<Plate title="UFACTORY xArm7" clip="bowl" alt="xArm7 将杯子放入木碗" caption="7 个关节，xArm 夹爪" link="/zh/robots.html#ufactory-xarm7" />

<Plate title="AgileX PiPER" photo="piper" alt="安装在底座上的 PiPER，旁边为杯子" caption="6 个关节，70 mm 夹爪" link="/zh/robots.html#agilex-piper" />

<Plate title="宇树 Go2" clip="climb" alt="Go2 走下办公楼楼梯" caption="四足，配备一个相机，可上下楼梯" link="/zh/robots.html#unitree-go2" />

<Plate title="宇树 Go2 + PiPER" clip="dog_door" alt="搭载机械臂的 Go2 压下把手并推开门" caption="18 个关节，70 mm 夹爪，背部配有托盘" link="/zh/robots.html#with-an-arm" />

</div>

## 场景设计 {#scenes}

本页展示的所有场景均随仓库提供，包括街道及其办公楼和咖啡馆、图书馆、工厂车间、住宅、花园和厨房。克隆仓库后即可直接打开，并可作为起点进行修改、复用其中的部分内容，或从空白场地开始设计。场景由文本文件描述街道、楼宇、房间、机器和物品的组合，可自行编写，也可由编程智能体根据需求生成。

<div class="catalog">

<Plate title="街角" clip="cross" alt="行人信号灯变绿后，TIAGo 通过斑马线" caption="红绿灯、人行道、坡道、咖啡馆和办公楼" link="/zh/scenes.html#street-and-office" />

<Plate title="两层图书馆" photo="library" alt="临街的红砖图书馆，入口设有台阶和坡道" caption="由房间和门的列表生成，设有电梯、楼梯和两个出入口" link="/zh/scenes.html#library" />

<Plate title="工厂车间" clip="shop" alt="方块在传送带上移动，TIAGo 驶向传送带" caption="可运行的传送带、货架和工作台" link="/zh/blocks.html" />

<Plate title="公寓" clip="room" alt="Panda 在客厅桌面移动方块" caption="客厅、走廊和书房" link="/zh/scenes.html#apartment" />

<Plate title="室内至花园" clip="leave" alt="TIAGo 夹持方块通过敞开的门" caption="餐厅与露台直接相连" link="/zh/scenes.html#indoors-to-outdoors" />

<Plate title="厨房" photo="modeled" alt="厨房中岛、橱柜和开启的窗" caption="柜门、抽屉和电器均可开启" link="/zh/scenes.html#modeled-kitchen" />

</div>

[使用积木构建场景](blocks.md)，或[由模型构建](author.md)。

## 任务设计 {#tasks}

任务可在任意场景中使用任意机器人。目标用 BDDL 描述，条件可自由组合，例如物体的位置、门的开闭、电梯或机器的状态。实现方法由被测系统决定。以下为部分示例。

<div class="catalog">

<Plate title="到达三楼" clip="exit" alt="电梯门开启，TIAGo 驶出" caption="从街道出发，轮式机器人须乘电梯上楼" link="/zh/tasks.html" />

<Plate title="打开 7 号快递柜" clip="locker" alt="TIAGo 按下按键，7 号柜门开启" caption="等待绿灯，通过斑马线，按下对应按键" link="/zh/tasks.html" />

<Plate title="及时停止传送带" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="在物体掉落之前完成" link="/zh/tasks.html" />

<Plate title="倒水" clip="pour" alt="Panda 倾斜橙色马克杯，水流入蓝色碗中" caption="至少 80% 的水进入碗中" link="/zh/tasks.html" />

<Plate title="将瓶子放入冰箱" clip="fridge" alt="Panda 将瓶子放入开启的冰箱" caption="瓶子直立于冰箱内，冰箱门关闭" link="/zh/tasks.html" />

<Plate title="取送包裹" clip="dog_take" alt="Go2 从开启的格口取出包裹" caption="从街边的快递柜送至三楼桌面" link="/zh/tasks.html" />

</div>

[任务编写方法](tasks.md#how-a-task-is-written)

## 快速开始 {#start}

支持 Windows、macOS 和 Ubuntu，无需 GPU 或 AI 服务账号。安装 [Git 和 uv](setup.md) 后，在终端运行以下命令：

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

首次运行需要下载 Python 软件包和机械臂模型，耗时数分钟，随后执行一次完整测试：机械臂先接到移动马克杯的指令，随后指令变更为提起橙色杯子，期间相机黑屏 0.5 秒。测试期间，窗口实时显示机械臂的动作。测试结束后，终端显示 `PASSED` 和输出目录，测试录像为该目录中的 `observer.mp4`。

<Plate photo="window-watch" alt="测试期间的窗口：厨房旁的 Panda、腕部相机画面、夹爪和关节曲线，以及指令和命令" caption="首次测试结束时的窗口" />

也可用键盘在街道场景中[亲自操控机器人](setup.md#watch-it-live)。

上述测试由脚本控制机械臂。后续可替换为其他系统或内容：

<div class="paths">

[**测试系统** 智能体、操作系统或自编程序](use.md#test-a-system)

[**构建场景** 以文字需求或场景文件构建街道、办公楼或房间](use.md#build-a-place)

[**编写积木** 具有自身逻辑的设备或建筑](use.md#make-a-block)

[**测试策略** 导航模型与操作模型](use.md#test-a-policy)

</div>

## 参与共建 {#build-it-with-us}

EmbodiedOSWorld 的目标是建成一个开放的测试环境，供各类机器人系统在投入使用前接受整体测试。该目标需要社区共同完成，因此项目仅维护精简的基础部分，积木库由社区共建共享。

<div class="steps">

1. **编写**积木、场景或材质，大部分工作可由编程智能体完成。
2. **检查**，由一条命令完成按钮测试并生成图片。
3. **共享**，提交 PR 或在自有仓库中发布，其他用户添加一行配置即可使用。

</div>

文本内容由 Git 管理，大型模型文件存放于公开地址并附校验和，以保持仓库体积较小。贡献内容的作者署名归贡献者所有。

[贡献指南](contribute.md) · [待补充内容](roadmap.md#help-wanted) · [积木规范](block-spec.md)

## 引用 EmbodiedOSWorld {#cite-embodiedosworld}

在研究工作中使用 EmbodiedOSWorld 时，请引用 [GitHub 项目](https://github.com/enkerewpo/EmbodiedOSWorld)。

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

图片由 Cycles 基于仿真场景渲染。厨房物体改编自 [RoboCasa 团队、Lightwheel AI 和 Objaverse 贡献者](kitchen-assets.md#attribution-and-modifications)的作品（CC BY 4.0）。另见[机器人模型许可证](robots.md#model-licenses)和[场景署名](scenes.md#assets-and-licenses)。

</div>
