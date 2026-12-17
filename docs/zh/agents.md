# 接入编程智能体

Claude Code、Codex、OpenCode 等工具可通过三种方式控制机器人，各方式可混合使用：

- **编写程序**：导入[机器人库](#write-a-program)，直接使用机械臂、夹爪和相机。
- **调用工具**：通过 [MCP](https://modelcontextprotocol.io/) 查看相机画面、移动机械臂或读取消息。
- **执行命令**：在 shell 中操作。

三种方式使用同一组机器人功能。开发完整系统时，也可以[通过 gRPC 接入](connect.md)。

## 注册工具 {#register-the-tools}

首先[安装 EmbodiedOSWorld](setup.md)，然后运行以下命令，向 Claude Code 添加一台仿真机器人：

```sh
claude mcp add embodiedosworld -- eosworld mcp --robot panda
```

其他客户端使用 JSON 配置，内容与上述命令等价。若应用找不到 `eosworld`，将其替换为 `which eosworld` 输出的完整路径，在 Windows 上为 `where eosworld`。示例如下：

```json
{
  "mcpServers": {
    "embodiedosworld": {
      "command": "eosworld",
      "args": ["mcp", "--robot", "panda"]
    }
  }
}
```

`--robot` 可取任意一种机械臂或 `tiago`。添加 `--scene my-scene.json` 可使用自定义场景，添加 `--kitchen modeled` 可使用厨房场景。

不指定 `--robot` 时，`eosworld mcp` 提供已在运行的机器人，即用户[自行启动](#try-the-tools-by-hand)的机器人，或[试验](#trial)中的机器人。

## 智能体的可用功能 {#what-the-agent-can-do}

工具名称与 [Python 方法](#write-a-program)相同。

| 工具 | 作用 |
| --- | --- |
| `inbox`、`ack` | 读取用户的下一条消息，并确认收到。 |
| `capture` | 获取带深度的彩色图像，相机可选旁观相机 `external`、腕部相机 `wrist` 或 TIAGo 的头部相机 `head`。 |
| `depth_point` | 将最近一张图像中的一个像素换算为以米为单位的位置。 |
| `state` | 读取关节角度、关节限位和工具位置。 |
| `move_joints`、`move_tcp`、`set_gripper` | 转动关节，将工具移动到指定位置，或开合夹爪。 |
| `navigate`、`move_base` | 绕过障碍到达指定位置，或以给定速度移动一段时间，后者同样适用于坡道和楼梯。适用于带轮子或腿的机器人。 |
| `turn_head`、`move_torso` | 转动 TIAGo 的头部，或升降其躯干。 |
| `wait` | 等待动作结束或消息到达，最多 12 秒。 |
| `status`、`stop` | 查看正在运行的动作，或令机器人保持静止。 |

位置均以[机器人底盘坐标系](coordinates.md#robot-base)表示。每次调用消耗 100 ms 仿真时间，因此工具调用次数过多的智能体会耗尽时间。`wait` 仅消耗实际等待的时间。被拒绝的调用不消耗时间，并会说明原因。

## 在 shell 中使用工具 {#try-the-tools-by-hand}

首先启动一台机器人，并使其保持运行。输出 `Ready` 后即可使用。

```sh
eosworld robot panda --window
```

此后，在其他终端中执行的命令均作用于该机器人。

```bash
eosworld tools
eosworld call state
eosworld call capture '{"camera": "wrist"}'
eosworld call set_gripper '{"width_m": 0.02, "force_n": 10}'
eosworld call wait '{"device": "gripper", "timeout_ms": 3000}'
```

`tools` 列出全部工具及其参数。`call` 以 JSON 输出结果。`capture` 将图像保存为 PNG 文件并输出文件路径，智能体可按需打开。两次调用之间，仿真世界保持静止。按 Ctrl+C 可停止机器人。

| 退出码 | 含义 |
| --- | --- |
| 0 | 机器人接受调用 |
| 1 | 机器人拒绝调用，原因见标准错误输出 |
| 2 | 没有正在运行的机器人，或命令有误 |

用户、通过 `eosworld mcp` 接入的 MCP 客户端以及使用 `Robot()` 的程序可共用这台机器人。`eosworld robot` 支持与 `eosworld mcp` 相同的 `--scene`、`--kitchen` 和 `--window` 选项。

在[试验](#trial)中，机器人已处于运行状态。此时可通过 `eosworld call inbox` 和 `eosworld call ack` 读取和确认用户消息。

要获取物体的位置，需在最近一张图像中选定一个像素：以左上角为原点，`u` 向右，`v` 向下。`frame_tick` 取该图像附带的值。

```bash
eosworld call depth_point '{"camera": "wrist", "frame_tick": 300,
  "u": 320, "v": 240}'
```

若该像素没有深度，则坐标为 null。

## 编写程序 {#write-a-program}

机器人以 Python 库的形式提供。程序可以获取图像，将像素作为 NumPy 数组处理，进行计算和运动，并检查执行结果。以下程序按颜色识别两个方块并将其叠放：

```python
import numpy as np
from PIL import Image

from embodiedosworld import Robot


def find(picture, color):
    """Middle of a block's top face, and its height."""
    image = Image.fromarray(picture.rgb).convert("HSV")
    hue, strength, light = np.moveaxis(np.int16(image), 2, 0)
    near = abs((hue - color + 128) % 256 - 128) < 8
    on_table = picture.depth < 2  # m, so grass in the background is left out
    rows, columns = np.nonzero(near & on_table & (strength > 130) & (light > 70))
    points = np.array([picture.point(u, v)
                       for u, v in zip(columns, rows)])
    low, high = points[:, 2].min(), points[:, 2].max()
    top = points[points[:, 2] > high - .004]
    middle = (top.min(axis=0) + top.max(axis=0)) / 2
    return middle, high - low


YELLOW, RED = 32, 248  # hue, from 0 to 255

with Robot("panda") as robot:
    robot.gripper.open()
    picture = robot.camera.capture()
    yellow, size = find(picture, YELLOW)
    red, _ = find(picture, RED)

    grasp = yellow - [0, 0, size / 2]
    robot.arm.move_tcp(grasp + [0, 0, .12])
    robot.arm.move_tcp(grasp)
    if not robot.gripper.close(force=20):
        raise SystemExit("Missed the yellow block")
    robot.arm.move_tcp(grasp + [0, 0, .12])

    place = red + [0, 0, size / 2 + .004]
    robot.arm.move_tcp(place + [0, 0, .08])
    robot.arm.move_tcp(place, speed=.1)
    robot.gripper.open()
    robot.arm.move_tcp(place + [0, 0, .12])

    yellow, _ = find(robot.camera.capture(), YELLOW)
    rise = 1000 * (yellow - red)[2]
    print(f"Yellow now sits {rise:.0f} mm above red")
```

运行 `eosworld run examples/stack_blocks.py` 即可执行该程序。

| 机器人部件 | 可调用的接口 |
| --- | --- |
| `robot.camera`、`robot.wrist` | `capture()` 返回一张图像，包含 `rgb`、以米为单位的 `depth`、标定参数，以及换算单个像素位置的 `point(u, v)` 和换算全部像素位置的 `points()`。 |
| `robot.arm` | `move_tcp(position, quaternion)`、`move_joints(angles)`、`get_tcp_pose()`、`get_joint_positions()` |
| `robot.gripper` | `open()`、`set_width(width)`、`get_width()`，以及 `close()`。当夹爪手指之间有物体时，`close()` 返回真。 |
| `robot.base` | 带轮子或腿的机器人：`navigate(x, y, yaw)`、`move(linear, angular, sideways, seconds)`、`get_odometry()` |
| `robot.head`、`robot.torso` | 仅 TIAGo：`turn(pan, tilt)`、`move(height)` |
| `robot` | `read()` 读取用户的下一条消息，另有 `state()` 和 `stop()` |

运动默认在完成后才返回。设置 `blocking=False` 时，程序继续执行，之后可调用 `wait()` 等待。未到达目标的运动会抛出 `RobotError`，并说明原因。

### 在试验中运行同一程序 {#library-in-a-trial}

`Robot("panda")` 在当前进程中启动仿真，选项与 [`Simulation`](api.md) 相同，例如 `scene="my-scene.json"`。`Robot()` 使用程序所在试验中的机器人。其余代码无需修改。

在试验中，用户可能在机械臂运动期间变更指令，此时程序会收到 `NewMessage`。

```python
from embodiedosworld import NewMessage, Robot

robot = Robot()
print("Order:", robot.read())
position, _ = robot.arm.get_tcp_pose()
try:
    robot.arm.move_tcp(position + [0, .1, 0])
except NewMessage as order:
    robot.stop()
    print("New order:", order)
```

容器内提供 Python、NumPy 和 Pillow，不提供网络。仿真器、物体的真实位置和评分均不在容器内。

## 用户中途变更指令的试验 {#trial}

智能体在开始时收到一条请求，另外两条在其工作期间到达。

| 用户消息 | 到达时机 |
| --- | --- |
| 将木桌上的两个白色杯子叠放，其中一个内壁为蓝色，另一个内壁为粉色，上下顺序不限。两个杯子均保持直立，并松开夹爪。 | 开始时 |
| 不再处理白色杯子。从木桌上拿起带把手的红色马克杯，并保持其直立。 | 9.8 s 之前，运动中的机械臂速度超过 0.08 rad/s 并持续 20 ms |
| 取消上一条指令。将红色马克杯直立放在木桌上，张开夹爪，并保持静止。 | 10.5 s 之前，新的夹爪命令使开口降到 82% 以下并持续 20 ms |

试验期间无人回答问题。消息不会打断智能体，智能体需读取 `inbox`。每条消息须在 500 ms 仿真时间内确认。

通过试验的条件为：马克杯全程保持直立；最后一条消息到达后 1.5 秒内，马克杯放在桌上，夹爪张开，机器人静止。试验在仿真时间 12 秒时结束。若智能体始终不动，第二条消息不会出现，试验失败。

重复该试验或加入其他智能体的方法，见[运行智能体试验](agent-trials.md)。
