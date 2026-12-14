# 使用方法

首先运行一次示例。所需环境为 Windows、macOS 或 Ubuntu，以及 [Git 和 uv](setup.md)，无需 GPU 或 AI 服务账号。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

机械臂拿起杯子，终端显示 `VALID — PASS` 和一个含有录像的文件夹。如遇问题，参见[安装](setup.md)；运行内容的说明见[第一个测试](first-episode.md)。

随后根据目的选择后续步骤。机器人、模型和贴图在首次使用时自动下载。

| 目标 | 起点 | 所需时间 |
| --- | --- | --- |
| [测试智能体或操作系统](#test-a-system) | 通过 MCP、shell、Python 或 gRPC 接入 | 1 小时 |
| [构建场景](#build-a-place) | 向编程智能体描述需求，或编写 10 行 JSON | 数分钟 |
| [制作新设备或新建筑](#make-a-block) | 复制一个积木并修改，或[从三维模型开始](models.md) | 一个晚上 |
| [测试导航或操作模型](#test-a-policy) | 由模型发送速度或夹爪位姿 | 1 小时 |
| [采集训练数据](#collect-data) | 运行脚本演示 | 数分钟 |

## 测试系统 {#test-a-system}

**编程智能体**（例如 Claude Code 或 Codex）可编写导入机器人库的程序，也可将机器人作为 MCP 工具使用。

```python
from embodiedosworld import Robot

robot = Robot("panda")
picture = robot.camera.capture()
robot.arm.move_tcp(picture.point(350, 341) + [0, 0, .10])
```

```sh
claude mcp add embodiedosworld -- uv run eow mcp --robot panda
```

两种方式以及容器中的评分试验见[接入编程智能体](agents.md)。

**操作系统或自有程序**通过统一的 gRPC 接口接入，不限语言。可先参考[最小客户端](../../examples/minimal_os/client.py)，再阅读[接入系统](connect.md)。基于 ROS 2 的软件可使用[桥接程序](ros2.md)。

两种方式均会得到判定结果、视频和记录。系统运行期间，测试还可以[变更指令并使设备发生故障](events.md)。

## 构建场景 {#build-a-place}

在任意文件夹中向编程智能体提出需求，智能体会自行安装所需命令。

```text
Read https://embodiedos.world/AGENTS.md.
Build a street corner with a crossing, a café and an office on two
stories with an elevator and stairs. Check it and show me the pictures.
```

也可以手写场景文件：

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

检查程序指出所有相互重叠或无法打开的部分，并保存图片。如需自行设计建筑，可[按层描述](author.md#a-building)其房间和门，检查程序还会判断机器人能否从街道到达每个房间。可放入场景的全部内容列于[使用积木构建](blocks.md)。

## 制作积木 {#make-a-block}

手机、收银机、机床等凡具有外形和按钮的物体均可制作为积木。复制[壁灯](../../examples/blocks/wall_lamp)，修改其中的两个文件，然后检查。

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

检查程序逐个按下按钮，并检查说明中承诺的效果是否出现。为 Blender 模型添加按钮和活动部件的方法见[使用自定义模型和贴图](models.md)。完成后可[共享积木](contribute.md)。

## 测试策略 {#test-a-policy}

| 模型 | 接收 | 发送 |
| --- | --- | --- |
| 导航（VLN） | 相机图像、里程计、[卫星定位](positioning.md) | 底盘速度或目标位姿 |
| 操作（VLA） | 相机图像、关节角度 | 关节目标或夹爪目标 |

Python 部分很短，策略在以下循环中运行：

```python
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="examples/street/scene.json") as sim:
    for _ in range(100):
        picture = sim.camera.render()
        position = sim.gnss.read()
        # your model decides here
        sim.step(50)
```

[机器狗](robots.md#unitree-go2)使用同样的循环：输入速度后，机器狗自行确定落脚点，上下楼梯时同样如此。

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

目前尚未尝试公开的 VLN 或 VLA 模型。如已接入此类模型，请[反馈](contribute.md)。在本项目中[训练](training.md)的策略已可使用。

## 采集数据 {#collect-data}

脚本控制的机器人完成内置任务，并记录每张图像、每个关节和每条命令。[采集数据](data.md)说明如何导出为 LeRobot、RLDS 或 robomimic 格式。
