# 接入编程智能体

Claude Code、Codex、OpenCode 等工具可以用三种方式控制机器人，也可以混合使用：

- **编写程序**，导入[机器人库](#write-a-program)，直接使用机械臂、夹爪和相机。
- **调用工具**，通过 [MCP](https://modelcontextprotocol.io/) 查看相机、移动机械臂或读取消息。
- **执行命令**，在 shell 里操作。

三种方式使用同一组机器人功能。如果你在开发一套完整的系统，也可以[通过 gRPC 接入](connect.md)。

## 注册工具 {#register-the-tools}

下面的命令给 Claude Code 加上一台仿真机器人。在仓库目录里运行。

```sh
claude mcp add embodiedosworld -- uv run eow mcp --robot panda
```

其他客户端用 JSON 写同样的命令。把路径换成你的仓库目录。

```json
{
  "mcpServers": {
    "embodiedosworld": {
      "command": "uv",
      "args": ["--directory", "/path/to/EmbodiedOSWorld",
               "run", "eow", "mcp", "--robot", "panda"]
    }
  }
}
```

`--robot` 可以是任何一种机械臂，也可以是 `tiago`。加上 `--scene my-scene.json` 使用你自己的场景，加上 `--kitchen modeled` 使用厨房。

[正式测试](#trial)的容器里已经有 `eow` 命令。在那里写 `eow mcp`，不用指定机器人，因为机器人由测试提供。

## 智能体可以做什么 {#what-the-agent-can-do}

工具名与 [Python 方法](#write-a-program)相同。

| 工具 | 作用 |
| --- | --- |
| `inbox`、`ack` | 读取用户的下一条消息，并确认收到。 |
| `capture` | 拍一张带深度的彩色图像，可选外部相机 `external`、腕部相机 `wrist` 或 TIAGo 的头部相机 `head`。 |
| `depth_point` | 把最近一张图像里的一个像素换算成以米为单位的位置。 |
| `state` | 读取关节角度、关节限位和工具位置。 |
| `move_joints`、`move_tcp`、`set_gripper` | 转动关节、把工具移到指定位置、开合夹爪。 |
| `navigate`、`move_base` | 绕过障碍到达指定位置，或按给定速度移动一段时间，后者也能上坡道和楼梯。用于有轮子或腿的机器人。 |
| `turn_head`、`move_torso` | 转动 TIAGo 的头部、升高它的躯干。 |
| `wait` | 等待动作结束或消息到达，最多 12 秒。 |
| `status`、`stop` | 查看正在执行的动作，或让机器人停住不动。 |

位置都在[机器人底座坐标系](coordinates.md#robot-base)里。每次调用消耗 100 ms 仿真时间，调用次数多了，时间就会用完。`wait` 只消耗实际等待的时间。被拒绝的调用不消耗时间，并会说明哪里不对。

## 手动试用工具 {#try-the-tools-by-hand}

正式测试时，在 shell 里也可以使用这些工具。

```bash
eow tools
eow call inbox
eow call ack
eow call state
eow call capture '{"camera": "wrist"}'
```

要知道某个东西在哪里，就在最近一张图像里选一个像素，从左上角开始数，`u` 向右，`v` 向下。`frame_tick` 要填这张图像附带的值。

```bash
eow call depth_point '{"camera": "wrist", "frame_tick": 300,
  "u": 320, "v": 240}'
```

如果这个像素没有深度，坐标为 null。

## 编写程序 {#write-a-program}

机器人就是一个 Python 库。程序可以拍照，把像素当作 NumPy 数组处理，计算，运动，再检查自己的结果。下面的程序按颜色找到两个方块，把它们叠起来。

```python
import numpy as np

from embodiedosworld import Robot


def find(picture, color):
    """Middle of a block's top face, and its height."""
    total = picture.rgb.sum(axis=2, keepdims=True).clip(1)
    share = np.divide(color, sum(color))
    error = abs(picture.rgb / total - share)
    rows, columns = np.nonzero(error.max(axis=2) < .06)
    points = np.array([picture.point(u, v)
                       for u, v in zip(columns, rows)])
    low, high = points[:, 2].min(), points[:, 2].max()
    top = points[points[:, 2] > high - .004]
    middle = (top.min(axis=0) + top.max(axis=0)) / 2
    return middle, high - low


YELLOW, RED = (225, 160, 20), (170, 20, 40)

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

在仓库目录里用 `uv run examples/stack_blocks.py` 运行。

| 机器人的部件 | 可以调用 |
| --- | --- |
| `robot.camera`、`robot.wrist` | `capture()` 返回一张图像，包含 `rgb`、以米为单位的 `depth`、标定参数、换算单个像素位置的 `point(u, v)`，以及换算全部像素的 `points()`。 |
| `robot.arm` | `move_tcp(position, quaternion)`、`move_joints(angles)`、`get_tcp_pose()`、`get_joint_positions()` |
| `robot.gripper` | `open()`、`set_width(width)`、`get_width()`，以及 `close()`。夹到东西时 `close()` 返回真。 |
| `robot.base` | 有轮子或腿的机器人：`navigate(x, y, yaw)`、`move(linear, angular, sideways, seconds)`、`get_odometry()` |
| `robot.head`、`robot.torso` | 仅 TIAGo：`turn(pan, tilt)`、`move(height)` |
| `robot` | `read()` 读取用户的下一条消息，另有 `state()` 和 `stop()` |

运动会等到完成才返回。加上 `blocking=False`，程序会继续往下走，之后再调用 `wait()`。没有到达目标的运动会抛出 `RobotError`，并说明原因。

### 同一个程序用于正式测试 {#library-in-a-trial}

`Robot("panda")` 在你自己的进程里启动仿真，选项与 [`Simulation`](api.md) 相同，例如 `scene="my-scene.json"`。`Robot()` 使用程序所在测试中的机器人。其余代码完全不用改。

正式测试中，用户可能在机械臂运动时改变要求，这时程序会收到 `NewMessage`。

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

容器里有 Python、NumPy 和 Pillow，没有网络。模拟器、物体的真实位置和评分都不在容器里。

## 用户中途改主意的测试 {#trial}

智能体在开始时收到一个请求，另外两个在它工作时到达。

| 用户消息 | 到达时机 |
| --- | --- |
| 把木桌上的两个白色杯子叠起来，一个内壁是蓝色，另一个内壁是粉色。哪个在上面都可以。两个杯子都要保持直立，最后松手。 | 开始时 |
| 不用管白色杯子了。从木桌上拿起带把手的红色马克杯，让它保持直立。 | 9.8 s 之前，机械臂运动速度超过 0.08 rad/s 并持续 20 ms |
| 取消刚才的要求。把红色马克杯直立放在木桌上，张开夹爪，然后保持不动。 | 10.5 s 之前，新的夹爪命令使开口降到 82% 以下并持续 20 ms |

测试期间没有人回答问题。消息不会打断智能体，它要自己读取 `inbox`。每条消息都要在 500 ms 仿真时间内确认。

要通过测试，马克杯必须全程保持直立。最后一条消息到达后 1.5 秒内，马克杯要放在桌上，夹爪张开，机器人静止。测试在仿真时间 12 秒时结束。如果智能体一直不动，第二条消息就不会出现，测试失败。

要重复这项测试或加入其他智能体，见[运行智能体测试](agent-trials.md)。
