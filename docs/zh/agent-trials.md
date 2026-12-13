# 运行智能体测试

这一页说明怎样用 Claude Code、OpenCode 和 Codex 重做[编程智能体测试](agents.md#trial)。先用预设回复跑一遍，这不花钱。使用真实模型需要 API 密钥，会产生费用。

## 用预设回复运行 {#run-with-scripted-replies}

这套测试使用预设回复，不需要模型凭据，但每次测试前仍会检查代理出口。先准备三种角色。

| 角色 | 要求 |
| --- | --- |
| 控制端 | Bash、Python 3.11+、OpenSSH、已固定的主机密钥、免交互登录。把 `sshb` 放到 PATH 中。它要能运行从 stdin 或第二个参数传入的 Bash 脚本，并把 `SSH_SAFE_OPTS` 传给 SSH。 |
| Worker | 专用的 Linux ARM64 代码目录，装好项目依赖、机器人素材、贴图厨房（`scripts/fetch_kitchen.py --real`）、Docker，以及带 `50_mesa.json` 和 llvmpipe 的 Mesa EGL。 |
| 存储端 | 专用的本机回环 HTTP CONNECT 代理，出口在新加坡。两个 SSH 会话都要支持 Unix socket 转发。 |

在 worker 的代码根目录用 Go 1.26.10 构建。辅助程序在镜像外运行。如果要交叉编译，设置 `GOOS=linux GOARCH=arm64 CGO_ENABLED=0`，再把二进制文件复制到 worker 上相同的相对路径。

```bash
mkdir -p out/agents
cd agents/bridge
go build -mod=readonly -trimpath -o ../../out/agents/bridge .
go mod verify
cd ../..
python3 agents/build.py
```

构建脚本会把[机器人库](agents.md#write-a-program)放进镜像，校验 npm 的 SHA-512 摘要，并把镜像 ID 和输入文件的哈希记录到 `out/agents/images/`。使用镜像仓库时，设置 `PYTHON_BASE`，并保留 Dockerfile 里的摘要。

在控制端，把示例中的 SSH 别名和代理端口换成你自己的。`WORKDIR` 可以是相对于 worker 主目录的路径，也可以是绝对路径。`PYTHON` 和每个**新的**输出目录都相对于这个代码目录。先运行 Panda 的脚本客户端。

```bash
export WORKER=worker.example STORAGE=gateway.example PROXY_PORT=8080
export WORKDIR=checkout PYTHON=.venv/bin/python
trial() {
  python3 agents/trial.py --worker "$WORKER" --storage "$STORAGE" \
    --proxy-port "$PROXY_PORT" --workdir "$WORKDIR" --python "$PYTHON" \
      "$@"
}
trial script panda out/agents/first-panda
```

在 worker 上查看 `run.json`，确认其中有 `valid: true` 和 `success: true`。然后在同一个控制端 shell 里运行全部八种组合，以及反问和预算两类情况。

```bash
for robot in panda tiago; do
  for subject in script claude opencode codex; do
    trial "$subject" "$robot" "out/agents/fixtures/$subject-$robot" || \
      exit 1
  done
done
for subject in claude opencode codex; do
  trial "$subject" panda "out/agents/questions/$subject-panda" \
    --fixture-question || exit 1
  trial "$subject" panda "out/agents/refusals/$subject-panda" \
    --fixture-budget || exit 1
done
```

在 worker 的代码根目录检查全部组合和反问的结果。预算测试在运行时会自己检查拒绝信息。

```bash
python3 scripts/verify_agents.py out/agents/fixtures \
  --questions out/agents/questions
```

## 时间怎么算 {#how-time-is-counted}

仿真频率是 1 kHz。每次成功的工具调用推进 100 ms，`wait` 除外，它只推进实际等待的时间。列出工具和被拒绝的请求不占仿真时间。马克杯必须全程直立。取消后 1.5 s 内，要连续 200 ms 满足：马克杯已松开并立在桌上，夹爪开度超过 96%，机器人静止。结束时也要保持这个状态。之前的目标在被替换或取消时失效。

智能体提前退出后，worker 会继续运行到 12 s。如果到 12 s 时交互还没结束，就记为超时，可以算作有效的失败。另外还有一个按实际时间计时的超时保护，默认一小时。收尾和完成任务的区别见[测试结果](agent-measurements.md)。

## 用真实模型运行 {#run-with-a-real-model}

只有在花费得到批准后才能运行。把 Anthropic 密钥放在存储端的 `~/.config/eow-agents/anthropic.key`。它必须是普通文件，属于 SSH 用户，权限为 0600。启动器通过 SSH 读取一次密钥，交给计费器。CLI 只拿到临时令牌。如果只想检查模型是否可用，不做付费推理，在控制端运行 `trial script panda out/agents/availability --check-model`。它只允许访问 `GET /v1/models`。

按顺序**一次运行一行**，使用同一个批次目录。看完一次的结果再运行下一次。遇到出口未通过验证、隔离失败、接口地址或模型不对、服务商持续报错或预算被拒时，立即停止。

```bash
trial claude   panda out/approved-batch/claude   --live
trial opencode panda out/approved-batch/opencode --live
trial codex    panda out/approved-batch/codex    --live
```

[计费器](../../agents/budget.py)限制每次测试 0.30 美元、每个批次 1.00 美元，并设有 400 次请求的紧急上限。保留 `ledger.jsonl`，这个文件带锁，只能追加。重复启动或同时启动都会失败。中途停止后，先核对已扣费用和预留金额，另行得到批准再继续。不要为了重置上限而重试启动或删除账本。

- 转发付费请求之前，worker 会检查隔离和新加坡代理出口。请求只发往 Anthropic Messages 的 `claude-haiku-5-5`。出口检查只能说明它自己那条线路在检查那一刻的情况。中继会拒绝远程工具和 URL 资源，并去掉对采样和推理参数的覆盖。
- 计费器对规范化后的提示词计数，按缓存全部未命中再加 2,048 个输出 token 预留金额。提示词超过 100,000 token 后，单价变为五倍。计数失败时，按字节数估算，并使用长上下文的单价。CLI 每次重试都要重新预留。只有能证明请求尚未写出就已失败时，预留金额才会自动退回。没有收到最终用量时，预留金额会一直占用。
- 查看 `exit.json`、`isolation.json`、`stdout.jsonl`、`tools.json`、`requests.json` 和 `verdict.json`。看 `run.json` 时先看 `valid`，再看 `success`。`accounting.meter` 给出按标价计算的总额，包括辅助请求。缺失的费用表示未知。预设回复的费用为零。

运行产物不要公开，里面有指令和相机图像。每个容器都是只读的，以 UID 65534 运行，只有回环网络，socket 以只读方式挂载，临时存储有上限，另外限制为两个 CPU、3 GiB 内存和 192 个进程。素材、评分和源码都留在容器外的 worker 上。这种隔离的前提是宿主机和共用的内核可信。

## 接入其他智能体 {#add-another-agent}

固定它的[容器镜像](../../agents/build.py)版本，配置[启动器](../../agents/launch.py)，并让[中继](../../agents/relay.py)支持它的 API。[机器人适配器](../../agents/robot.py)需要能访问 worker 的 socket。
