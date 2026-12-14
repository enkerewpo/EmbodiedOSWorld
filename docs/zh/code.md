# 代码和接口

这一页是一张地图：该用哪个接口，它背后发生了什么，每个文件夹和文件是做什么的。

## 该用哪个接口 {#interfaces}

| 你想做什么 | 用什么 | 能看到什么 | 位置属于哪个坐标系 |
| --- | --- | --- | --- |
| 写程序或智能体来控制机器人 | Python 的 [`Robot`](agents.md#write-a-program) | 真实机器人能知道的：相机、关节、用户消息 | 机器人底座 |
| 让现成的智能体使用机器人 | [MCP 工具](agents.md#register-the-tools)，`eow mcp` | 同上 | 机器人底座 |
| 接入一套完整的系统，语言不限 | [gRPC](interface.md)，`eow serve` | 同上，以数据流的形式 | 机器人底座 |
| 写测试、演示或训练代码 | Python 的 [`Simulation`](motion.md) | 一切，包括每个物体的真实位置 | 世界 |
| 做一个放在世界里的东西 | Python 的 [`Block`](inside-a-block.md) | 它自己的按钮、电机和传感器 | 积木自己 |

`Robot`、MCP 工具和 shell 用的是同一套函数。`robot.arm.move_tcp(…)`、MCP 工具 `move_tcp` 和命令 `eow call move_tcp …` 做的是同一件事。被测系统只能用这些接口或 gRPC，因为 `Simulation` 会让它看到答案。

### Robot {#robot}

```python
from embodiedosworld import Robot

with Robot("panda") as robot:
    picture = robot.camera.capture()      # .rgb .depth .K .T
    robot.arm.move_tcp(picture.point(350, 341) + [0, 0, .1])
    robot.gripper.close()
```

### Simulation {#simulation}

```python
from embodiedosworld import Simulation

scene = "examples/studio/scene.json"
with Simulation("tiago", scene=scene) as sim:
    sim.step(500)                          # 毫秒
    # 真实位置
    print(sim.data.body("basket.n.01_1").xpos)
```

`sim.model` 和 `sim.data` 就是 MuJoCo 自己的对象，MuJoCo 能做的都可以做。`sim.arm`、`sim.gripper`、`sim.base` 和 `sim.camera` 的方法与 `Robot` 上的相同，[每种机器人](hardware.md)都一样。

### Block {#block}

```python
from embodiedosworld.blocks import Block

class Bell(Block):
    size = (.2, .1, 1.2)
    def build(self, a):                    # 只运行一次：由什么组成
        a.box("steel", (0, .01, .6), (.2, .08, 1.2))
        self.key = a.button("ring", (0, -.03, 1.1))
    def step(self):                        # 每毫秒运行一次：做什么
        self.key.light.on = self.key.down
        self.state = {"bell": "ringing" if self.key.down else "quiet"}
```

接下来可以看[使用自己的模型和贴图](models.md)和[积木的原理](inside-a-block.md)。[Python API](api.md) 列出了全部方法。

## 只有一个命令 {#one-command}

终端里的所有功能都是 `eow` 的子命令，`eow` 是 EmbodiedOSWorld 的缩写。

| 命令 | 作用 |
| --- | --- |
| `eow quickstart` | 下载缺少的文件，运行第一次测试 |
| `eow assets` | 列出房间、地面和积木 |
| `eow block`、`eow add` | 检查一个积木，从 GitHub 安装一个积木 |
| `eow check`、`eow try`、`eow episode` | 检查场景，试一个解法，写出测试文件 |
| `eow mcp` | 把机器人提供给 MCP 客户端 |
| `eow serve` | 运行测试，等待你的系统通过 gRPC 连接 |
| `eow tools`、`eow call` | 在正式测试里列出机器人的工具，或使用其中一个 |

## 运行时发生了什么 {#paths}

**检查一个场景。** `cli.py` 读取命令。`author/scene.py` 载入文件，`scenes/checks.py` 查找里面的错误，`scenes/files.py` 把每个积木放到位置上。`blocks/store.py` 找到积木并下载它的文件，积木的 `build` 再通过 `blocks/builder.py` 加入形状和电机。MuJoCo 编译整个模型。最后 `author/problems.py` 查找碰撞，`author/plan.py` 画出平面图，`author/routes.py` 寻找通往每个房间的路线。

**程序移动机器人。** `robot.py` 把每次调用交给 `connect/tools.py`，由它检查参数，再调用机器人的某个设备。`robots/` 里这个设备的驱动把调用变成电机命令。`simulation.py` 每次把世界推进一毫秒，其间 `blocks/running.py` 运行每个积木的 `step`。在正式测试里，`robot.py` 通过 socket 发出同样的调用。

**测试一套系统。** `connect/server.py` 接受 gRPC 连接。`episodes/trial.py` 掌管时钟：发出传感器数据和指令，把收到的命令交给 `episodes/hardware.py`，并按 `episodes/faults.py` 制造故障。每过一毫秒，`episodes/episode.py` 就用 `predicates.py` 检查规则。`episodes/record.py` 写出视频和各种文件。

## 每个文件 {#files}

### `src/embodiedosworld`，整个软件包 {#package}

| 文件 | 用途 |
| --- | --- |
| `robot.py` | `Robot`，给程序和智能体用的库 |
| `interfaces.py` | [机械臂、夹爪、底盘和相机能做什么](hardware.md)，对所有机器人都一样 |
| `simulation.py` | `Simulation`，背后的整个世界 |
| `camera.py` | 任何相机的彩色图和深度图，三种渲染器都从这里走 |
| `predicates.py` | 读取 BDDL 目标，测量目标是否成立 |
| `navigation.py` | 规划绕过障碍的路线 |
| `gnss.py` | 卫星定位接收机 |
| `cli.py` | `eow` 命令 |
| `quickstart.py` | 第一次测试 |
| `downloads.py` | 在需要时下载机器人和厨房模型 |
| `domain_embodiedosworld.bddl` | BDDL 目标里可以使用的条件 |

### `connect/`，系统怎样接到机器人 {#connect}

| 文件 | 用途 |
| --- | --- |
| `tools.py` | 机器人的各个函数和它们的限制。`Robot`、MCP 和 shell 最后都走到这里 |
| `mcp.py` | 处理 MCP 协议 |
| `depth.py` | 把深度转换成模型看得懂的图片 |
| `server.py` | 处理 gRPC |
| `world.proto` | gRPC 的消息定义，`world_pb2.py` 和 `world_pb2_grpc.py` 由它生成 |

### `blocks/`，万物的组成 {#blocks}

| 文件 | 用途 |
| --- | --- |
| `block.py` | 所有积木都继承的类 |
| `builder.py` | `build(self, a)` 里的 `a`：模型、材质、电机、按钮、屏幕 |
| `shapes.py` | 几个积木共用的细节，例如窗框，以及门口的台阶和坡道 |
| `floors.py` | 读取 `building` 的描述：房间、门、电梯和楼梯。指出每一处错误，并算出墙的位置 |
| `devices.py` | `step` 读取和设置的东西：关节、按钮、电机、灯、显示屏、传送带、传感器 |
| `running.py` | 每毫秒调用一次所有积木的 `step` |
| `store.py` | 按名字查找积木，安装积木，下载它们的文件 |
| `library/` | 64 个积木，分为 `buildings`、`street`、`furniture`、`objects`、`devices` 和 `industry` |

### `scenes/`，各种地点 {#scenes}

| 文件 | 用途 |
| --- | --- |
| `files.py`、`checks.py` | 读取场景文件，说明里面有什么错误 |
| `compose.py` | 把机器人、支架、桌子和地点合成一个 MuJoCo 模型 |
| `assembly.py`、`materials.py` | 基本形状，以及 `oak`、`steel` 等材质 |
| `gltf.py` | 读取三维模型和贴图 |
| `environments.py`、`furniture.py` | 公寓、庭院和带花园的房子 |
| `joinery.py`、`garden.py`、`pantry.py`、`pastry.py`、`cloth.py` | 建模厨房：橱柜、窗外景色、食物和毛巾 |
| `kitchen.py`、`kitchen_assets.py`、`appliances.py` | 两个使用 RoboCasa 模型的厨房 |
| `randomization.py` | 训练用的随机变化 |

### `robots/`，机器人 {#robots}

| 文件 | 用途 |
| --- | --- |
| `__init__.py` | 每种机器人一条：模型文件、驱动、关节、初始姿态 |
| `drivers.py` | 驱动机械臂、夹爪、轮子、头部和躯干 |
| `grippers.py` | 组装模型：装上夹爪、电机和相机 |
| `finishes.py`、`tiago_finishes.py` | 颜色和材质 |
| `go2.py`、`go2_gait.npz` | 会走路的 Go2，以及训练好的步态 |
| `go2_piper.py`、`go2_piper_skills.py`、`go2_piper_gait.npz` | 带机械臂的 Go2、它会做的动作和它的步态 |

### `author/`，各项检查 {#author}

| 文件 | 用途 |
| --- | --- |
| `scene.py` | `eow check`、`eow try` 和 `eow episode` |
| `block.py` | `eow block`：单独搭出一个积木，逐个按下按钮 |
| `problems.py` | 找出互相重叠的东西和打不开的门 |
| `plan.py` | 画平面图 |
| `routes.py` | 找出轮式和腿式机器人能走到哪里，并画出每层楼的地图 |

### `episodes/`，一次计分的测试 {#episodes}

| 文件 | 用途 |
| --- | --- |
| `trial.py` | 主循环 |
| `episode.py` | 读取测试文件并计分 |
| `hardware.py` | gRPC 消息和机器人设备之间的分界线，只有机器人可能知道的内容才能通过 |
| `faults.py` | 相机失灵、轮子延迟、卫星丢失 |
| `instructions.py` | 指令的措辞 |
| `realtime.py` | 时钟不停时拍摄图像 |
| `record.py`、`verdict.py` | 文件、视频和便于阅读的结果 |
| `collection.py` | 训练用的记录 |

### `rendering/`，画面 {#rendering}

| 文件 | 用途 |
| --- | --- |
| `filament.py`、`studio.py`、`optics.py`、`contact.py`、`ibl.py` | 实时画面：场景、材质、玻璃、接触阴影、天空光 |
| `lightmap.py`、`cycles_room.py`、`blender_joinery.py`、`patina.py` | 用 Blender 计算的光照和图片 |
| `export.py` | 把记录写成 glTF |

`liquid/` 模拟并绘制水。`render_assets/` 是随代码提供的小图片和小模型。

### 软件包之外 {#beside-the-package}

| 文件夹 | 内容 |
| --- | --- |
| [`examples/`](../../examples) | 建议从这里看起：积木、带任务和解法的场景、一个程序和一个小的 gRPC 客户端 |
| [`episodes/`](../../episodes)、[`tasks/`](../../tasks) | 内置的测试，以及它们的 BDDL 目标 |
| [`agents/`](../../agents) | 在没有网络的容器里运行编程智能体。主文件是 `run.py`，其余见[运行智能体测试](agent-trials.md) |
| [`scripts/`](../../scripts) | 手动运行的工具：下载、演示、训练和渲染。软件包从不导入它们 |
| [`tests/`](../../tests) | 每个主题一个文件，用 `uv run pytest` 运行 |
| [`docs/`](../../docs) | 本网站 |

## 谁依赖谁 {#what-depends-on-what}

`blocks` 不知道机器人和测试的存在。`scenes` 把积木和机器人放进同一个模型，`simulation.py` 让它运行。`episodes` 加上指令、故障和评分。`connect` 是系统接入的入口。`robots` 以上的代码只知道[接口](hardware.md)，不知道是哪种机器人。`predicates.py` 只读取，不修改。

所以，增加一个积木不用改别处，修改评分方式也不用碰任何积木。
