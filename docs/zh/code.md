# 代码和接口

本页概述各接口的适用对象、接口背后的处理流程，以及每个文件夹和文件的用途。

## 接口选择 {#interfaces}

| 目标 | 使用的接口 | 可获取的信息 | 位置所属坐标系 |
| --- | --- | --- | --- |
| 编写控制机器人的程序或智能体 | Python 的 [`Robot`](agents.md#write-a-program) | 真实机器人可获得的信息：相机、关节、消息 | 机器人底座 |
| 将机器人提供给已有的智能体 | [MCP 工具](agents.md#register-the-tools)，`eosworld mcp` | 同上 | 机器人底座 |
| 接入以任意语言实现的完整系统 | [gRPC](interface.md)，`eosworld serve` | 同上，以数据流形式提供 | 机器人底座 |
| 编写测试、演示或训练代码 | Python 的 [`Simulation`](motion.md) | 全部信息，包括每个物体的真实位置 | 世界 |
| 制作放置在世界中的物体 | Python 的 [`Block`](inside-a-block.md) | 积木自身的按钮、电机和传感器 | 积木自身 |

`Robot`、MCP 工具和 shell 使用同一套函数。`robot.arm.move_tcp(…)`、MCP 工具 `move_tcp` 和命令 `eosworld call move_tcp …` 的作用相同。被测系统仅可使用这些接口或 gRPC，因为 `Simulation` 会向其暴露真实状态。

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

`sim.model` 和 `sim.data` 是 MuJoCo 的原生对象，MuJoCo 的全部功能均可使用。`sim.arm`、`sim.gripper`、`sim.base` 和 `sim.camera` 的方法与 `Robot` 上的相同，[所有机器人](hardware.md)均适用。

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

后续内容见[使用自定义模型和贴图](models.md)和[积木的工作原理](inside-a-block.md)。[Python API](api.md) 列出了全部方法。

## 统一命令 {#one-command}

终端中的全部功能均为 `eosworld` 的子命令，`eosworld` 是 EmbodiedOSWorld 的缩写。

| 命令 | 作用 |
| --- | --- |
| `eosworld quickstart` | 下载缺失的文件，并运行第一个测试 |
| `eosworld drive` | 用键盘或手柄操控机器人 |
| `eosworld run` | 运行使用 EmbodiedOSWorld 库的 Python 程序 |
| `eosworld assets` | 列出机器人、房间、地面与积木 |
| `eosworld block`、`eosworld add` | 检查积木，从 GitHub 安装积木 |
| `eosworld check`、`eosworld try`、`eosworld episode` | 检查场景，试运行解法，写出测试文件 |
| `eosworld mcp` | 将机器人提供给 MCP 客户端 |
| `eosworld serve` | 运行测试，等待用户的系统通过 gRPC 连接 |
| `eosworld urdf` | 将机器人导出为带网格的 URDF，供 RViz 等工具显示 |
| `eosworld robot` | 仿真一台持续运行的机器人，直至用户停止 |
| `eosworld tools`、`eosworld call` | 列出当前机器人的工具，或调用其中一个工具 |

## 运行流程 {#paths}

**检查场景。** `cli.py` 读取命令。`author/scene.py` 载入文件，`scenes/checks.py` 查找其中的错误，`scenes/files.py` 将每个积木放置到相应位置。`blocks/store.py` 查找积木并下载其文件，积木的 `build` 再通过 `blocks/builder.py` 添加形状和电机。MuJoCo 编译整个模型。随后，`author/problems.py` 查找碰撞，`author/plan.py` 绘制平面图，`author/routes.py` 查找通往每个房间的路线。

**程序控制机器人。** `robot.py` 将每次调用交给 `connect/tools.py`，由其检查参数，再调用机器人的相应设备。`robots/` 中该设备的驱动将调用转换为电机命令。`simulation.py` 每次将世界推进 1 ms，其间 `blocks/running.py` 运行每个积木的 `step`。在试验中，`robot.py` 改为通过 socket 发送同样的调用。

**测试系统。** `connect/server.py` 接受 gRPC 连接。`episodes/trial.py` 控制时钟：发送传感器数据和指令，将收到的命令交给 `episodes/hardware.py`，并按 `episodes/faults.py` 注入故障。每过 1 ms，`episodes/episode.py` 使用 `predicates.py` 检查规则。`episodes/record.py` 写出视频和各类文件。

## 文件说明 {#files}

### `src/embodiedosworld`，软件包主体 {#package}

| 文件 | 用途 |
| --- | --- |
| `robot.py` | `Robot`，供程序和智能体使用的库 |
| `interfaces.py` | [机械臂、夹爪、底盘和相机的功能](hardware.md)，各机器人通用 |
| `simulation.py` | `Simulation`，其背后的整个世界 |
| `window.py` | 将机器人执行过程的画面发送到独立进程中的窗口 |
| `panel.py` | 观察窗口和操控窗口的界面，使用 Dear ImGui |
| `camera.py` | 任意相机的彩色图和深度图，支持任意渲染器 |
| `predicates.py` | 读取 BDDL 目标，测量目标是否成立 |
| `navigation.py` | 规划绕过障碍物到达目的地的路线 |
| `gnss.py` | 卫星定位接收机 |
| `cli.py` | `eosworld` 命令 |
| `quickstart.py` | 第一个测试 |
| `downloads.py` | 按需下载机器人和厨房模型 |
| `domain_embodiedosworld.bddl` | BDDL 目标可使用的条件 |

### `connect/`，系统与机器人的连接 {#connect}

| 文件 | 用途 |
| --- | --- |
| `tools.py` | 机器人的各个函数及其限制。`Robot`、MCP 和 shell 的调用最终均经由此处 |
| `mcp.py` | 实现 MCP 协议 |
| `local.py` | 维持 `eosworld robot` 启动的机器人运行 |
| `drive.py` | 供用户操控机器人，作为 `server.py` 的客户端 |
| `depth.py` | 将深度数据转换为模型可读取的图片 |
| `server.py` | 实现 gRPC 服务 |
| `world.proto` | gRPC 消息定义。`world_pb2.py` 和 `world_pb2_grpc.py` 由其生成 |

### `blocks/`，世界的组成单元 {#blocks}

| 文件 | 用途 |
| --- | --- |
| `block.py` | 所有积木继承的基类 |
| `builder.py` | `build(self, a)` 里的 `a`：模型、材质、电机、按钮、屏幕 |
| `shapes.py` | 多个积木共用的细节，例如窗框，以及入口处的台阶和坡道 |
| `floors.py` | 读取 `building` 的描述，包括房间、门、电梯和楼梯。指出每一处错误，并计算墙体位置 |
| `devices.py` | `step` 读取和设置的对象：关节、按钮、电机、灯、显示屏、传送带、传感器 |
| `running.py` | 每 1 ms 调用一次所有积木的 `step` |
| `store.py` | 按名称查找积木，安装积木，下载积木文件 |
| `library/` | 64 个积木，分为 `buildings`、`street`、`furniture`、`objects`、`devices` 和 `industry` |

### `scenes/`，场景 {#scenes}

| 文件 | 用途 |
| --- | --- |
| `files.py`、`checks.py` | 读取场景文件，并说明其中的错误 |
| `compose.py` | 将机器人、支架、桌子和场地合成为一个 MuJoCo 模型 |
| `assembly.py`、`materials.py` | 基本形状，以及 `oak`、`steel` 等表面材质 |
| `gltf.py` | 读取三维模型及其贴图 |
| `environments.py`、`furniture.py` | 公寓、露台和带花园的房屋 |
| `joinery.py`、`garden.py`、`pantry.py`、`pastry.py`、`cloth.py` | 建模厨房：橱柜、窗外景观、食物和毛巾 |
| `kitchen.py`、`kitchen_assets.py`、`appliances.py` | 两个使用 RoboCasa 模型的厨房 |
| `randomization.py` | 用于训练的随机化变体 |

### `robots/`，机器人 {#robots}

| 文件 | 用途 |
| --- | --- |
| `__init__.py` | 每种机器人对应一个入口：模型文件、驱动、关节、起始姿态 |
| `drivers.py` | 驱动机械臂、夹爪、轮子、头部和躯干 |
| `grippers.py` | 构建模型：安装夹爪、电机和相机 |
| `finishes.py`、`tiago_finishes.py` | 颜色和材质 |
| `go2.py` | 可行走的 Go2，以及训练得到的步态 |
| `go2_piper.py`、`go2_piper_skills.py` | 带机械臂的 Go2、其可执行的动作及其步态 |

### `author/`，检查工具 {#author}

| 文件 | 用途 |
| --- | --- |
| `scene.py` | `eosworld check`、`eosworld try` 和 `eosworld episode` |
| `block.py` | `eosworld block`：单独构建一个积木，并依次按下其按钮 |
| `problems.py` | 找出相互重叠的物体和无法打开的门 |
| `plan.py` | 绘制平面图 |
| `routes.py` | 找出轮式和腿式机器人可到达的位置，并绘制每层楼的地图 |

### `episodes/`，带评分的测试 {#episodes}

| 文件 | 用途 |
| --- | --- |
| `trial.py` | 主循环 |
| `episode.py` | 读取测试文件并评分 |
| `hardware.py` | gRPC 消息与机器人设备之间的边界，仅机器人可能获知的内容可以通过 |
| `driving.py` | 手动操控时的画面，以及跟随机器人的相机 |
| `faults.py` | 相机故障、车轮延迟、卫星信号丢失 |
| `instructions.py` | 指令的措辞 |
| `realtime.py` | 在时钟持续运行时采集图像 |
| `record.py`、`verdict.py` | 文件、视频和可读的判定结果 |
| `collection.py` | 用于训练的记录 |

### `rendering/`，渲染 {#rendering}

| 文件 | 用途 |
| --- | --- |
| `filament.py`、`studio.py`、`optics.py`、`contact.py` | 实时画面：场景、材质、玻璃、接触阴影、天空光照 |
| `cycles_room.py`、`blender_joinery.py`、`patina.py` | 由 Blender 生成的图片 |
| `usd_scene.py`、`ovrtx_scene.py` | 保留的 USD Stage、网格与材质生成、数组视图及 OVRTX 导出 |
| `lighting.py`、`ibl.py` | UsdLux 场景光源、用于间接光照和反射的全景图，以及独立的显示设置 |
| `export.py` | 把记录写成 glTF |

`liquid/` 模拟并绘制水。模型和贴图不存入 Git，由 `downloads/` 在场景首次需要时从 release 下载。

### 软件包之外的目录 {#beside-the-package}

| 文件夹 | 内容 |
| --- | --- |
| [`examples/`](../../examples) | 入门起点：积木、带任务和解法的场景、一个程序和一个小型 gRPC 客户端 |
| [`episodes/`](../../episodes)、[`tasks/`](../../tasks) | 内置的测试，及其 BDDL 目标 |
| [`agents/`](../../agents) | 在无网络访问的容器中运行编程智能体。主文件为 `run.py`，其余内容见[运行智能体试验](agent-trials.md) |
| [`scripts/`](../../scripts) | 手动运行的工具：下载、演示、训练和渲染。软件包不导入这些脚本 |
| [`tests/`](../../tests) | 每个主题对应一个文件，使用 `uv run pytest` 运行 |
| [`docs/`](../../docs) | 本网站 |

## 依赖关系 {#what-depends-on-what}

`blocks` 不涉及机器人和测试。`scenes` 将积木和机器人合成为同一个模型，由 `simulation.py` 运行。`episodes` 增加指令、故障和评分。`connect` 是系统接入的入口。`robots` 以上的各层仅依赖[接口](hardware.md)，与具体机器人无关。`predicates.py` 仅读取，不修改。

因此，增加积木无需修改其他部分，修改测试的评分方式也无需改动任何积木。
