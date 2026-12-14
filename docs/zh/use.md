# 怎么用

先让它跑一次。你需要一台 Mac 或装了 Ubuntu 的电脑，以及 [Git 和 uv](setup.md)。不需要显卡，也不需要 AI 账号。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

一个机械臂会拿起杯子，终端显示 `VALID — PASS` 和一个文件夹，里面有录像。出了问题就看[安装](setup.md)，想知道刚才发生了什么就看[第一次测试](first-episode.md)。

然后选你想做的事。机器人、模型和贴图在第一次用到时自动下载。

| 我想 | 从这里开始 | 需要多久 |
| --- | --- | --- |
| [测试我的智能体或操作系统](#test-a-system) | 通过 MCP、shell、Python 或 gRPC 接入 | 一小时 |
| [搭一个地方](#build-a-place) | 用一句话告诉编程智能体，或者写 10 行 JSON | 几分钟 |
| [做一种新设备或新建筑](#make-a-block) | 复制一个积木，再修改，或者[从三维模型开始](models.md) | 一个晚上 |
| [测试导航或操作模型](#test-a-policy) | 用你的模型发送速度或夹爪位姿 | 一小时 |
| [采集训练数据](#collect-data) | 运行脚本演示 | 几分钟 |

## 测试一个系统 {#test-a-system}

**编程智能体**，例如 Claude Code 或 Codex，写程序导入机器人库，直接控制机器人。它也可以把机器人当作 MCP 工具来用。

```python
from embodiedosworld import Robot

robot = Robot("panda")
picture = robot.camera.capture()
robot.arm.move_tcp(picture.point(350, 341) + [0, 0, .10])
```

```sh
claude mcp add embodiedosworld -- uv run eow mcp --robot panda
```

两种方式和容器里的正式测试都见[接入编程智能体](agents.md)。

**操作系统或你自己的程序**通过同一个 gRPC 接口接入，任何语言都可以。先看[最小的客户端](../../examples/minimal_os/client.py)，再读[接入你的系统](connect.md)。

两种方式都会得到判定结果、视频和记录。你的系统工作时，测试还可以[变更指令、让设备出故障](events.md)。

## 搭一个地方 {#build-a-place}

在任何文件夹里对你的编程智能体说。它会自己装好命令。

```text
Read https://embodiedos.world/AGENTS.md.
Build a street corner with a crossing, a café and an office on two
stories with an elevator and stairs. Check it and show me the pictures.
```

也可以自己写场景。

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "at": [0, 0]},
    {"block": "crosswalk", "at": [0, 0]},
    {"block": "office", "name": "office", "at": [0, 16]}
  ]
}
```

```sh
uv run eow check my-scene.json --output out/my-scene
```

检查程序会指出哪些东西互相重叠、哪些打不开，并保存图片。想自己设计建筑，就[逐层描述](author.md#a-building)它的房间和门。检查程序还会说明机器人能不能从街道走到每个房间。可以放进场景的东西都列在[用积木搭建](blocks.md)里。

## 做一个积木 {#make-a-block}

手机、收银机、机床，凡是有外形和按钮的东西都可以做成积木。复制[壁灯](../../examples/blocks/wall_lamp)，修改里面的两个文件，然后检查。

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

检查程序会逐个按下按钮，看说明里写的效果是否出现。怎样给 Blender 里的模型加上按钮和活动部件，见[使用自己的模型和贴图](models.md)。之后就可以[分享出来](contribute.md)。

## 测试一个策略 {#test-a-policy}

| 模型 | 接收 | 发出 |
| --- | --- | --- |
| 导航（VLN） | 相机图像、里程计、[卫星定位](positioning.md) | 底盘速度或目标位姿 |
| 操作（VLA） | 相机图像、关节角度 | 关节目标或夹爪目标 |

Python 部分很短，策略就在这个循环里运行。

```python
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="examples/street/scene.json") as sim:
    for _ in range(100):
        picture = sim.camera.render()
        position = sim.gnss.read()
        # your model decides here
        sim.step(50)
```

[机器狗](robots.md#unitree-go2)用同样的循环：你给速度，它自己落脚，上下楼梯也一样。

```python
from embodiedosworld import Simulation

scene = "examples/street/scene.json"
with Simulation("go2", scene=scene, start=(0, 6.5, 1.57)) as sim:
    for _ in range(100):
        picture = sim.cameras["head"].capture()
        # your model decides here
        sim.base.set_velocity(.6, 0)  # forward, turning
        sim.step(20)
```

目前还没有试过公开的 VLN 或 VLA 模型。如果你接入了一个，[请告诉我们](contribute.md)。[在这里训练](training.md)的策略已经可以用了。

## 采集数据 {#collect-data}

由脚本控制的机器人完成自带的任务，并记录每一张图像、每一个关节和每一条命令。[采集数据](data.md)说明怎样导出为 LeRobot、RLDS 或 robomimic 格式。
