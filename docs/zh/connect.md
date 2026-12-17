# 接入系统

被测系统与 EmbodiedOSWorld 的通信方式与其和真实机器人的通信方式相同：接收关节位置、相机图像和指令，发送运动命令。连接为单条 [gRPC](https://grpc.io/) 流，因此可使用 gRPC 支持的任意语言。基于 ROS 2 的系统可使用 [ROS 2 桥接](ros2.md)。

运行前，先选择接入方式：

| 目标 | 入口 | 结果 |
| --- | --- | --- |
| 单独试用机器人 | `Robot("panda")`、`eosworld mcp --robot panda` 或 [`eosworld robot panda`](agents.md#try-the-tools-by-hand) | 新建仿真，不下发指令，不评分 |
| 通过 gRPC 运行带评分的测试 | `eosworld serve` 加客户端，见下文 | worker 输出目录中的 `result.json` |
| 使用[智能体测试](scoreboard.md#submit)提供的机器人 | `Robot()` 或 `eosworld mcp`，**不加** `--robot` | 测试程序提供连接，写入 `run.json` 和 `verdict.json` |

## 手动运行两端 {#run-a-pair}

先运行一次[第一个测试](first-episode.md)，以完成文件下载。然后在同一目录下打开两个终端。

**终端 A** 启动 worker。在 Ubuntu 上先运行 `export MUJOCO_GL=osmesa`。在 PowerShell 中，将下方 `export` 一行改为 `$env:EOW_RENDERER = "classic"`。

```sh
export EOW_RENDERER=classic
eosworld serve episodes/changes.json out/my-first-run
```

worker 打印 `Listening` 后，在**终端 B** 启动示例客户端：

```sh
eosworld run examples/minimal_os/client.py 127.0.0.1:50051
```

终端 A 应输出 `PASSED`。评分见 `out/my-first-run/result.json`。随后两个程序均退出：每个 worker **只接受一个客户端**，每次运行都需要新的输出目录。若 50051 端口已被占用，为 `eosworld serve` 添加 `--port 0`，并将客户端命令中的 `127.0.0.1:50051` 换成该 worker 打印的地址。

为 `eosworld serve` 或 `eosworld mcp` 添加 `--window`，可在系统控制机器人时观察其执行过程。外部画面跟随移动机器人，观察视频单独录制。

接下来验证仅确认收到指令不足以通过测试。**在终端 A 重新启动 worker**，换用新的输出目录：

```sh
eosworld serve episodes/changes.json out/noop
```

看到新的 `Listening` 消息后，在**终端 B** 运行：

```sh
eosworld run scripts/client.py --noop --address 127.0.0.1:50051
```

机械臂保持不动。终端 A 应输出 `FAILED` 并以退出码 1 结束：客户端已应答，但未拿起杯子。`INVALID`（退出码 2）表示本次测试无法评分。

## 两端的通信内容 {#what-the-two-sides-say}

<Exchange />

worker 先发送机器人配置。客户端用 `ready` 确认，然后按顺序逐一应答每次观测，即使应答中没有命令。[锁步模式](world.md)下，worker 会等待每次应答；实时模式下，系统规划期间物理仿真仍在推进。收到 `finished` 后不再应答。

全部消息见[协议参考](interface.md)。[示例客户端](../../examples/minimal_os/client.py)约 100 行 Python 代码。

## 编写客户端 {#write-your-client}

1. **读取机器人配置。** 第一条消息列出关节、相机、各项限制和夹爪宽度。应使用这些信息，而不在代码中固定某一种机器人。见[机器人](robots.md)。
2. **确认每一条指令。** 即使尚未确定处理方式，也须先告知 worker 已收到。在第一个测试中，确认时限为 150 ms 仿真时间。
3. **模型推理期间继续接收数据。** 在单独的任务中运行模型。若答案返回之前指令已变更，则丢弃该答案。
4. **以新命令替换不再需要的动作。** 取消任务不会使机械臂停止。请发送新目标，并检查传感器反馈。`accepted` 表示命令已入队；`applied` 表示目标已设置，不代表机械臂已经到位。

## 接入智能体操作系统 {#operating-systems}

以下配置为每个 MCP 服务启动一个**独立的** Panda 仿真，不会连接到 `eosworld serve`。可先调用 `state` 工具。此处 `inbox` 为空是正常现象。如需接收带评分的测试指令，请[在智能体测试中](agents.md#library-in-a-trial)启动客户端，使用不带 `--robot` 的 `eosworld mcp`。

**OM1**，在 JSON5 配置中设置：

```json
"mcp_servers": [{
  "name": "embodiedosworld", "transport": "stdio",
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eosworld", "mcp", "--robot", "panda"]
}]
```

**PhyAgentOS**，在配置的 `tools` 下设置：

```json
"mcpServers": {"embodiedosworld": {
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eosworld", "mcp", "--robot", "panda"]
}}
```

**InsightOS**，在 `configs/semantic-server.yaml` 中设置：

```yaml
mcp_servers:
  - name: embodiedosworld
    transport: stdio
    command: uv
    args: [--directory, /path/to/EmbodiedOSWorld,
           run, eosworld, mcp, --robot, panda]
```

[Robonix](robonix.md) 采用另一种方式：由其模型编写调用相机和机械臂的 Python 代码。其[建图、导航和机械臂服务](robonix-services.md)通过 ROS 2 接入。

## 保证测试公平 {#keep-the-test-fair}

通过 gRPC 测试时，仅向被测系统提供地址和[消息定义](../../src/embodiedosworld/connect/world.proto)。任务文件、物体的真实位置和评分保留在 worker 一侧。示例客户端已知杯子的位置，适合验证连接，不宜作为感知基线。

智能体试验和 gRPC 试验以相同方式下达指令和故障。例如，`episodes/scoreboard/cafe.change.json` 在底盘运动满 15 个仿真秒后变更指令。对比不同系统时，请沿用任务文件规定的时钟模式。

该连接未加密，仅适用于单台机器内使用。测试不可信的系统时，应在无法访问 worker 文件的容器中运行该系统。[编程智能体指南](agents.md)提供了此类容器。
