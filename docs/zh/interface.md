# gRPC 协议

本页面向客户端的编写者。基本思路见[接入系统](connect.md)。

协议只有一个方法：`embodiedosworld.v1.World/Run`。该方法打开一个双向流，并在整个测试期间保持连接。消息定义见 [`world.proto`](../../src/embodiedosworld/connect/world.proto)。

<Exchange />

## 最小客户端 {#the-smallest-client}

该客户端完成握手并确认指令，但不使机器人运动。启动一个 [worker](connect.md#run-a-pair)，以该客户端代替示例客户端运行，结果为一次有效但失败的运行。

```python
import asyncio
import grpc
from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc

async def main():
    options = [("grpc.max_receive_message_length", 8 << 20)]
    async with grpc.aio.insecure_channel(
            "localhost:50051", options=options) as channel:
        stream = rpc.WorldStub(channel).Run(timeout=120)
        async for packet in stream:
            if packet.finished:
                return
            reply = pb.Input(header=packet.header)
            if packet.HasField("hello"):
                hello = packet.hello
                assert hello.protocol == "embodiedosworld.v1"
                reply.ready.protocol = hello.protocol
                reply.ready.profile_sha256 = hello.profile_sha256
            for event in packet.events:
                reply.acks.add(event_id=event.event_id)
            await stream.write(reply)

asyncio.run(main())
```

最大消息大小应设为至少 8 MB。两张带深度的图像超过 gRPC 默认的 4 MB 上限。

## 流的规则 {#the-rules-of-the-stream}

1. **先读取。** 第一个 `Output` 包含 `hello`。检查协议名称和机器人，然后回复 `ready`，并原样附上收到的 profile 哈希。
2. **按顺序对每个数据包回复一次。** 将其 `header` 复制到 `Input` 中。`header` 错误或延迟，测试即结束。
3. **按需携带内容。** `Input` 可携带确认、命令和状态声明，也可为空。
4. **收到 `finished` 后停止。** 读取最后的回执，关闭流，不再回复。

锁步模式下，worker 最多等待回复 60 s。实时模式下 worker 不等待，若积压 64 个未读数据包，流即结束。

## 发送命令 {#send-a-command}

一条 `Command` 包含一个目标：关节、工具位置、轨迹、夹爪、底盘、头部或躯干。轨迹由依次排列的关节角度和各路径点的时刻组成，时刻以秒为单位，自命令开始时计算。

| 字段 | 含义 |
| --- | --- |
| `id` | 由客户端自行命名，每个名称仅使用一次。再次发送同一 `id` 将返回其最新回执，不会重复动作。 |
| `target_tick` | 命令开始执行的时刻 |
| `expiry_tick` | 命令失效的时刻。到达该时刻后，机械臂保持当前位置，底盘停止，夹爪保持原有设定。 |

命令到达时若已超过 `target_tick`，则立即过期。实时模式下，应自 `sensors.delivery_tick` 起算，并加上规划和发送所需的时间。新的机械臂命令替换正在执行的命令。单位和限值见[机器人](robots.md#command-limits)，零点位置见[坐标系](coordinates.md)。

回执说明每条命令的处理情况。

| 状态 | 含义 |
| --- | --- |
| `accepted` | 等待开始时刻 |
| `applied` | 已交给电机。这不表示机械臂已到位，需通过传感器确认。 |
| `expired` | 到达过晚，或有效期已过 |
| `rejected` | 不允许执行，或设备存在[故障](events.md#faults)。原因见 `reason`。 |

## 读取传感器 {#read-the-sensors}

数据包在决策点、需要发送相机图像时以及出现新指令时到达。`capture_tick` 为测量时刻，`delivery_tick` 为发送时刻。实时模式下两者不同，因为渲染图像需要时间。

关节位置、工具位姿、夹爪、里程计和默认相机无需申请即可获得。其他传感器须在 `Ready.sensors` 中列出：

| 名称 | 每个 `SensorFrame` 增加的内容 |
| --- | --- |
| `joints` | 全部关节的位置和速度，顺序与 `Hello.urdf_joints` 一致 |
| `imu` | 姿态、角速度和加速度 |
| `scan` | 水平激光扫描，720 束，量程 12 m，每秒 10 次 |
| `points` | 16 线三维激光雷达，量程 40 m，每秒 10 次 |
| 相机名称，如 `head_camera` | 该相机的图像，与其他相机一同发送。实时模式下仅提供默认相机 |

`Hello.urdf` 以 URDF 描述机器人，根连杆为 `base_link`。`Hello.srdf` 列出不会相互接触的连杆，供运动规划器使用。

`valid` 为 false 的 `Image` 表示[相机故障](events.md#faults)。图像列表为空仅表示此时没有需要发送的图像。

## 报告状态 {#report-status}

`TaskStatus` 说明任务处于 `running`、`completed`、`canceled`、`blocked` 或 `infeasible` 状态。worker 记录该状态，但不据此计分。

## 其他语言 {#other-languages}

以 `src` 为 include 目录，由 `world.proto` 生成绑定代码。修改 schema 后，按以下命令重新生成 Python 文件：

```sh
uv run python -m grpc_tools.protoc -Isrc \
  --python_out=src --grpc_python_out=src \
  src/embodiedosworld/connect/world.proto
```
