# gRPC 协议

这一页写给要编写客户端的人。[接入你的系统](connect.md)先讲了基本思路。

协议只有一个方法：`embodiedosworld.v1.World/Run`。它打开一个双向流，在整次测试中保持连接。消息定义在 [`world.proto`](../../src/embodiedosworld/connect/world.proto) 中。

<Exchange />

## 最小的客户端 {#the-smallest-client}

这个客户端完成握手，确认指令，但从不让机器人运动。启动一个 [worker](connect.md#run-a-pair)，用它代替示例客户端运行。得到的是一次有效但失败的运行。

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

把最大消息大小设为至少 8 MB。两张带深度的图像会超过 gRPC 默认的 4 MB 上限。

## 流的规则 {#the-rules-of-the-stream}

1. **先读。** 第一个 `Output` 包含 `hello`。检查协议名称和机器人，然后回复 `ready`，并原样带上收到的 profile 哈希。
2. **每个数据包按顺序回复一次。** 把它的 `header` 复制到你的 `Input` 中。`header` 错误或来得太晚，测试就会结束。
3. **有什么就带什么。** `Input` 可以携带确认、命令和状态声明，也可以是空的。
4. **收到 `finished` 就停下。** 读完最后的回执，关闭流，不要再回复。

锁步模式下，worker 最多等待 60 秒。实时模式下它不等待，如果积压了 64 个未读数据包，流就会结束。

## 发送命令 {#send-a-command}

一条 `Command` 只包含一个目标：关节、工具位置、夹爪或底盘。

| 字段 | 含义 |
| --- | --- |
| `id` | 你自己取的名字，每个只用一次。再次发送同一个 `id` 会返回它最新的回执，不会重复动作。 |
| `target_tick` | 命令应该开始的时刻 |
| `expiry_tick` | 命令失效的时刻。到时机械臂保持当前位置，底盘停下，夹爪保持原来的设定。 |

如果命令到达时已经过了 `target_tick`，它会立即过期。实时模式下，从 `sensors.delivery_tick` 算起，再加上规划和发送所需的时间。新的机械臂命令会替换正在执行的命令。单位和限值见[机器人](robots.md#command-limits)，零点在哪里见[坐标系](coordinates.md)。

回执告诉你每条命令的处理情况。

| 状态 | 含义 |
| --- | --- |
| `accepted` | 等待开始时刻 |
| `applied` | 已交给电机。这不表示机械臂已经到位，要看传感器确认。 |
| `expired` | 到得太晚，或者有效期已过 |
| `rejected` | 不允许执行，或者设备有[故障](events.md#faults)。原因写在 `reason` 中。 |

## 读取传感器 {#read-the-sensors}

数据包在三种时候到达：决策点、相机图像该发送时、有新指令时。`capture_tick` 是测量的时刻，`delivery_tick` 是发送的时刻。实时模式下两者不同，因为绘制图像需要时间。

`valid` 为 false 的 `Image` 表示[相机故障](events.md#faults)。图像列表为空只表示这时没有该发送的图像。

## 报告状态 {#report-status}

`TaskStatus` 说明任务处于 `running`、`completed`、`canceled`、`blocked` 还是 `infeasible`。worker 会记录它，但不会因此加分。

## 其他语言 {#other-languages}

以 `src` 为 include 目录，从 `world.proto` 生成绑定代码。修改 schema 后，这样重新生成 Python 文件。

```sh
uv run python -m grpc_tools.protoc -Isrc \
  --python_out=src --grpc_python_out=src \
  src/embodiedosworld/connect/world.proto
```
