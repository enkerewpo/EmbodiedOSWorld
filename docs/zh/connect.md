# 接入你的系统

你的系统与 EmbodiedOSWorld 通信，就像与一台机器人通信：接收关节位置、相机图像和指令，发出运动命令。双方只用一条 [gRPC](https://grpc.io/) 流，gRPC 支持的语言都可以用。

本页先带你手动启动两端，再说明你的系统接在哪里。

## 手动运行两端 {#run-a-pair}

先跑一遍[第一次测试](first-episode.md)，把文件下载好。然后在仓库目录里打开两个终端。

**终端 A** 启动 worker。在 Ubuntu 上先运行 `export MUJOCO_GL=osmesa`。

```sh
export EOW_RENDERER=classic
uv run eow serve episodes/changes.json out/my-first-run
```

worker 打印 `Listening` 后，在**终端 B** 启动示例客户端。

```sh
uv run examples/minimal_os/client.py localhost:50051
```

测试结束时两个程序都会退出，评分在 `out/my-first-run/result.json` 里。每次运行都要换一个新的输出目录。如果 50051 端口已被占用，给 worker 加上 `--port 0`，再使用它打印出来的地址。

再试一个只应答、不动作的客户端。这次运行有效，但结果是失败。

```sh
uv run scripts/client.py --noop
```

## 两端怎样通信 {#what-the-two-sides-say}

<Exchange />

worker 先发消息，介绍机器人。之后它每发一次传感器数据，就等你应答一次。应答可以是空的，有命令或确认时再附上。

全部消息见[协议参考](interface.md)。[示例客户端](../../examples/minimal_os/client.py)大约 100 行 Python。

## 编写客户端 {#write-your-client}

1. **读取机器人信息。** 第一条消息列出关节、相机、各项限制和夹爪宽度。使用这些信息，不要把某一种机器人写死在代码里。见[机器人](robots.md)。
2. **确认每一条指令。** 即使还没想好怎么做，也要先告诉 worker 已经收到。在第一次测试里，确认时限是 150 ms 仿真时间。
3. **模型思考时继续接收数据。** 把模型放在单独的任务里运行。如果答案返回之前指令变了，就丢弃这个答案。
4. **用新命令替换不再需要的动作。** 取消任务不会让机械臂停下，你的系统必须发出新的命令。

## 接入智能体操作系统 {#operating-systems}

如果系统已经支持 MCP，就不用再写 gRPC 客户端。在它自己的配置里注册[机器人工具](agents.md)即可。

**OM1**，写在 JSON5 配置里：

```json
"mcp_servers": [{
  "name": "embodiedosworld", "transport": "stdio",
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eow", "mcp", "--robot", "panda"]
}]
```

**PhyAgentOS**，写在配置的 `tools` 下：

```json
"mcpServers": {"embodiedosworld": {
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eow", "mcp", "--robot", "panda"]
}}
```

**InsightOS**，写在 `configs/semantic-server.yaml` 里：

```yaml
mcp_servers:
  - name: embodiedosworld
    transport: stdio
    command: uv
    args: [--directory, /path/to/EmbodiedOSWorld,
           run, eow, mcp, --robot, panda]
```

[Robonix](robonix.md) 采用另一种方式：由模型编写 Python，调用相机和机械臂。

## 保证测试公平 {#keep-the-test-fair}

只把地址和[消息定义](../../src/embodiedosworld/connect/world.proto)交给你的系统。任务文件、物体的真实位置和评分都留在 worker 一侧。如果系统能读到这些内容，测试就失去了意义。

这条连接没有加密，只适合在一台机器内使用。如果要测试不可信的系统，把它放进无法访问 worker 文件的容器里运行。[编程智能体指南](agents.md)提供了这样一个容器。
