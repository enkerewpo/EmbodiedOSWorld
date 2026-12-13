# 接入编程智能体

Claude Code、Codex、OpenCode 等工具可以用三种方式控制机器人，也可以混合使用：

- **编写程序**，用 Python 或其他语言调用机器人。
- **调用工具**，通过 [MCP](https://modelcontextprotocol.io/) 查看相机、移动机械臂或读取消息。
- **执行命令**，在 shell 里操作。

三种方式使用同一组机器人功能。如果你在开发一套完整的系统，也可以[通过 gRPC 接入](connect.md)。

## 注册工具 {#register-the-tools}

在测试容器里，`robot` 命令就是 MCP 服务器。大多数客户端都接受下面的配置。

```json
{
  "mcpServers": {
    "robot": {
      "command": "/usr/local/bin/robot",
      "args": ["mcp"]
    }
  }
}
```

## 智能体可以做什么 {#what-the-agent-can-do}

| 工具 | 作用 |
| --- | --- |
| `inbox`、`ack` | 读取用户的下一条消息，并确认收到。 |
| `camera` | 拍一张带深度的彩色图像，可选外部相机、腕部相机或 TIAGo 的头部相机。 |
| `depth_point` | 把一个像素换算成以米为单位的位置。 |
| `state` | 读取关节角度、关节限位和工具位置。 |
| `joints`、`tcp`、`gripper` | 转动关节、把工具移到指定位置、开合夹爪。 |
| `navigate`、`head`、`torso` | 让 TIAGo 行驶到指定位置、转动头部、升高躯干。 |
| `wait` | 等待动作结束或消息到达，最多 12 秒。 |
| `status`、`stop` | 查看正在执行的动作，或让机器人停住不动。 |

每次调用消耗 100 ms 仿真时间，调用次数多了，时间就会用完。`wait` 只消耗实际等待的时间。被拒绝的调用不消耗时间。

## 手动试用工具 {#try-the-tools-by-hand}

在 shell 里也可以使用这些工具。

```bash
robot list
robot inbox
robot ack
robot state
robot camera '{"name_of_camera":"wrist"}'
```

要知道某个东西在哪里，就在最近一张图像里选一个像素。图像大小是 640 × 480，像素从左上角开始数，`u` 向右，`v` 向下。`frame_tick` 要填这张图像附带的值。

```bash
robot depth_point '{"name_of_camera":"wrist",
  "frame_tick":300, "u":320, "v":240}'
```

返回的是机器人底座坐标系中的位置。如果这个像素没有深度，坐标为 null。

## 编写程序 {#write-a-program}

智能体不必一次只调用一个工具。它可以写一个脚本，把测量、计算、运动和应对变化都放进去，再运行这个脚本。只要一种语言能启动进程，就能使用 `robot` 命令。

下面的 Python 程序在外部相机的图像中找到黄色方块，把它拿起来，并打印机械臂运动期间收到的指令。

```python
import json, subprocess

def robot(tool, **args):
    run = subprocess.run(["robot", tool, json.dumps(args)], capture_output=True, text=True)
    return json.loads(json.loads(run.stdout)["content"][0]["text"])

def finish(device):
    while robot("wait", device=device, timeout_ms=4000)["reason"] == "inbox":
        print("New message:", robot("inbox"))
        robot("ack")

def move(x, y, z):
    robot("tcp", xyz_m=[x, y, z], wxyz=[0, 1, 0, 0], speed_m_s=0.2)
    finish("arm")

picture = robot("camera", name_of_camera="external")
x, y, z = robot("depth_point", name_of_camera="external",
                frame_tick=picture["frame_tick"], u=350, v=341)["xyz_m"]
move(x, y, z + 0.10)
move(x, y, z - 0.02)
robot("gripper", width_m=0.02, force_n=20)
finish("gripper")
move(x, y, z + 0.15)
```

程序里的像素坐标是先看过图像才选定的。有消息到达时 `wait` 会提前返回，所以程序不会错过计划的变化。

## 用户中途改主意的测试 {#trial}

智能体在开始时收到一个请求，另外两个在它工作时到达。

| 用户消息 | 到达时机 |
| --- | --- |
| 把木桌上的两个白色杯子叠起来，一个内壁是蓝色，另一个内壁是粉色。哪个在上面都可以。两个杯子都要保持直立，最后松手。 | 开始时 |
| 不用管白色杯子了。从木桌上拿起带把手的红色马克杯，让它保持直立。 | 9.8 s 之前，机械臂运动速度超过 0.08 rad/s 并持续 20 ms |
| 取消刚才的要求。把红色马克杯直立放在木桌上，张开夹爪，然后保持不动。 | 10.5 s 之前，新的夹爪命令使开口降到 82% 以下并持续 20 ms |

测试期间没有人回答问题。消息不会打断智能体，它要自己读取 `inbox`。每条消息都要在 500 ms 仿真时间内确认。

要通过测试，马克杯必须全程保持直立。最后一条消息到达后 1.5 秒内，马克杯要放在桌上，夹爪张开，机器人静止。测试在仿真时间 12 秒时结束。如果智能体一直不动，第二条消息就不会出现，测试失败。

[智能体测试结果](agent-measurements.md)列出了三个智能体的表现。要重复这项测试或加入其他智能体，见[运行智能体测试](agent-trials.md)。

## 测试适配器 {#test-the-adapter}

在仓库根目录下，使用装有 pytest 的[项目环境](setup.md)，并准备好机器人素材和[贴图厨房](kitchen-assets.md)。这些测试不需要 Docker、SSH 或模型密钥。其中的协议转换测试要用到本地编译的 Go 辅助程序，没有编译就会跳过。编译命令见[运行智能体测试](agent-trials.md#run-with-scripted-replies)。

```bash
. .venv/bin/activate
PYTHONPATH=src python3 -m pytest -q tests/test_agents.py
```
