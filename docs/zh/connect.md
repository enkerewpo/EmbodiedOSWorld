# 接入系统

被测系统与 EmbodiedOSWorld 的通信方式与其和真实机器人的通信方式相同：接收关节位置、相机图像和指令，发送运动命令。连接为单条 [gRPC](https://grpc.io/) 流，因此可使用 gRPC 支持的任意语言。基于 ROS 2 的系统可使用 [ROS 2 桥接](ros2.md)。

本页先手动启动两端，再说明被测系统的接入位置。

## 手动运行两端 {#run-a-pair}

先运行一次[第一个测试](first-episode.md)，以完成文件下载。然后在仓库目录中打开两个终端。

**终端 A** 启动 worker。在 Ubuntu 上须先运行 `export MUJOCO_GL=osmesa`。

```sh
export EOW_RENDERER=classic
uv run eow serve episodes/changes.json out/my-first-run
```

worker 打印 `Listening` 后，在**终端 B** 启动示例客户端：

```sh
uv run examples/minimal_os/client.py localhost:50051
```

测试结束时两个程序均退出，评分保存在 `out/my-first-run/result.json` 中。每次运行均须使用新的输出目录。若 50051 端口已被占用，为 worker 添加 `--port 0`，并使用其打印的地址。

以下客户端仅应答而不动作，其运行有效，但结果为失败。

```sh
uv run scripts/client.py --noop
```

## 两端的通信内容 {#what-the-two-sides-say}

<Exchange />

worker 先发送消息，说明机器人的配置。此后每发送一次传感器数据，便等待客户端应答一次。应答可以为空，有命令或确认时再附加。

全部消息见[协议参考](interface.md)。[示例客户端](../../examples/minimal_os/client.py)约 100 行 Python 代码。

## 编写客户端 {#write-your-client}

1. **读取机器人配置。** 第一条消息列出关节、相机、各项限制和夹爪宽度。应使用这些信息，而不在代码中固定某一种机器人。见[机器人](robots.md)。
2. **确认每一条指令。** 即使尚未确定处理方式，也须先告知 worker 已收到。在第一个测试中，确认时限为 150 ms 仿真时间。
3. **模型推理期间继续接收数据。** 在单独的任务中运行模型。若答案返回之前指令已变更，则丢弃该答案。
4. **以新命令替换不再需要的动作。** 取消任务不会使机械臂停止，系统须发送新的命令。

## 接入智能体操作系统 {#operating-systems}

以 Python 实现的系统可导入[机器人库](agents.md#write-a-program)。对于已支持 MCP 的系统，在其自身配置中注册[机器人工具](agents.md)即可。

**OM1**，在 JSON5 配置中设置：

```json
"mcp_servers": [{
  "name": "embodiedosworld", "transport": "stdio",
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eow", "mcp", "--robot", "panda"]
}]
```

**PhyAgentOS**，在配置的 `tools` 下设置：

```json
"mcpServers": {"embodiedosworld": {
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eow", "mcp", "--robot", "panda"]
}}
```

**InsightOS**，在 `configs/semantic-server.yaml` 中设置：

```yaml
mcp_servers:
  - name: embodiedosworld
    transport: stdio
    command: uv
    args: [--directory, /path/to/EmbodiedOSWorld,
           run, eow, mcp, --robot, panda]
```

[Robonix](robonix.md) 采用另一种方式：由其模型编写调用相机和机械臂的 Python 代码。其[建图、导航和机械臂服务](robonix-services.md)通过 ROS 2 接入。

## 保证测试公平 {#keep-the-test-fair}

仅向被测系统提供地址和[消息定义](../../src/embodiedosworld/connect/world.proto)。任务文件、物体的真实位置和评分保留在 worker 一侧。系统一旦能够读取这些内容，即不再构成有效测试。

该连接未加密，仅适用于单台机器内使用。测试不可信的系统时，应在无法访问 worker 文件的容器中运行该系统。[编程智能体指南](agents.md)提供了此类容器。
