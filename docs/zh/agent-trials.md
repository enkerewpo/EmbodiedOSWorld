# 运行智能体试验

本页说明如何在封闭容器中，使用 Claude Code、OpenCode 和 Codex 运行[编程智能体试验](agents.md#trial)，并限制花费。如需在自己的计算机上试用某个智能体，并[将其成绩加入成绩榜](scoreboard.md#submit)，一条命令即可。本页先使用预设回复运行，该方式不产生费用。使用真实模型需要 API 密钥，并会产生费用。

## 使用预设回复运行 {#run-with-scripted-replies}

该测试夹具使用预设回复，不需要模型凭据，但每次试验前仍会检查代理出口。须先准备三种角色。

| 角色 | 要求 |
| --- | --- |
| 控制端 | Bash、Python 3.11+、OpenSSH、已固定的主机密钥和免交互登录。将 `sshb` 放入 PATH。它须能运行由 stdin 或第二个参数传入的 Bash 脚本，并将 `SSH_SAFE_OPTS` 传给 SSH。 |
| Worker | 专用的 Linux ARM64 代码目录，已安装项目依赖、机器人素材、贴图厨房（`python -m embodiedosworld.downloads.fetch_kitchen --real`）、Docker，以及带 `50_mesa.json` 和 llvmpipe 的 Mesa EGL。 |
| 存储端 | 专用的本机回环 HTTP CONNECT 代理，出口位于新加坡。两个 SSH 会话均须支持 Unix socket 转发。 |

在 worker 的代码根目录中使用 Go 1.26.10 构建。辅助程序在镜像之外运行。交叉编译时，设置 `GOOS=linux GOARCH=arm64 CGO_ENABLED=0`，并将二进制文件复制到 worker 上相同的相对路径。

```bash
mkdir -p out/agents
cd agents/bridge
go build -mod=readonly -trimpath -o ../../out/agents/bridge .
go mod verify
cd ../..
python3 agents/build.py
```

构建脚本将[机器人库](agents.md#write-a-program)复制到镜像中，校验 npm 的 SHA-512 摘要，并将镜像 ID 和输入文件的哈希记录到 `out/agents/images/`。使用镜像仓库的镜像源时，设置 `PYTHON_BASE`，并保留 Dockerfile 中的摘要。

在控制端，将示例中的 SSH 别名和代理端口替换为实际值。`WORKDIR` 可取相对于 worker 主目录的路径，也可取绝对路径。`PYTHON` 和每个**新的**输出目录均相对于该代码目录。先运行 Panda 的脚本客户端。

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

在 worker 上查看 `run.json`，确认其中有 `valid: true` 和 `success: true`。随后在同一个控制端 shell 中运行全部八种组合，以及提问和预算两类情形。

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

每个目录均包含各自的 `run.json` 和 `verdict.json`。

## 时间的计算方式 {#how-time-is-counted}

仿真频率为 1 kHz。每次成功的工具调用推进 100 ms，`wait` 除外，它仅推进实际等待的时间。列出工具和被拒绝的请求不占用 tick。马克杯须全程保持直立。取消后 1.5 s 内，须连续 200 ms 满足以下条件：马克杯已松开并立于桌面，夹爪开度超过 96%，机器人静止。结束时也须保持该状态。此前的目标在被替换或取消时失效。

智能体提前退出后，worker 继续运行至 12 s。如果交互进行到 12 s 时仍未结束，则记为超时，可计为有效的失败。另有按实际时间计时的看门狗，默认为一小时。

## 使用真实模型运行 {#run-with-a-real-model}

仅在花费获得批准后使用。将 Anthropic 密钥存放在存储端的 `~/.config/eow-agents/anthropic.key`。该文件须为普通文件，属于 SSH 用户，权限为 0600。启动器通过 SSH 读取一次密钥，并交给计费器。CLI 仅获得临时令牌。如需在不进行付费推理的情况下检查模型是否可用，在控制端运行 `trial script panda out/agents/availability --check-model`。该命令仅授权访问 `GET /v1/models`。

按顺序**每次运行一行**，并使用同一个批次目录。检查每次运行的结果后再继续。出现出口未通过验证、隔离失败、接口地址或模型错误、服务商持续报错或预算被拒时，应立即停止。

```bash
trial claude   panda out/approved-batch/claude   --live
trial opencode panda out/approved-batch/opencode --live
trial codex    panda out/approved-batch/codex    --live
```

[计费器](../../agents/budget.py)限制每次试验 0.30 美元、每个批次 1.00 美元，并设有 400 次请求的紧急上限。保留带锁且仅可追加的 `ledger.jsonl`。重复启动或同时启动均会失败。运行中止后，先核对已扣费用和预留金额，在另行获得授权后再继续。不得为重置上限而重试启动或删除日志。

- 转发付费请求之前，worker 检查隔离情况和新加坡代理出口。请求仅发往 Anthropic Messages 的 `claude-haiku-5-5`。出口检查仅反映其自身线路和检查时刻的情况。中继拒绝远程工具和 URL 资源，并移除对采样和推理参数的覆盖。
- 计费器对规范化后的提示词计数，按缓存完全未命中，再加 2,048 个输出 token 预留金额。提示词超过 100,000 token 后，费率升为五倍。计数失败时按字节数估算，并使用长上下文费率。CLI 的每次重试均须重新预留。仅当能证明请求在写出之前失败时，预留金额才会自动释放。未收到最终用量时，预留金额保持占用。
- 检查 `exit.json`、`isolation.json`、`stdout.jsonl`、`tools.json`、`requests.json` 和 `verdict.json`。检查 `run.json` 时，先看 `valid`，再看 `success`。`accounting.meter` 给出按标价计算的总额，包括辅助请求。缺失的费用表示未知。预设回复的费用为零。

运行产物应保密，其中包含指令和相机图像。每个容器均为只读，以 UID 65534 运行，仅有回环网络，socket 以只读方式挂载，临时存储有上限，并限制为两个 CPU、3 GiB 内存和 192 个进程。素材、评分和源码保留在容器外的 worker 上。该隔离依赖于宿主机和共用内核可信。

### 运行成绩榜的任务 {#episodes}

`--episode` 指定 [`episodes/scoreboard`](../../episodes/scoreboard) 中的一个文件，以替代放置杯子的试验；`--layout` 选择其三种布局之一。模型思考期间仿真是否继续运行由任务文件规定。`--total-usd` 为同一批次目录中所有试验的总上限，每次试验均须使用新名称。

```bash
trial claude panda  out/board/tidy          --live --total-usd 2 --episode episodes/scoreboard/tidy.json
trial claude tiago  out/board/cafe.change  --live --total-usd 2 --episode episodes/scoreboard/cafe.change.json --layout 2
```

`python agents/results.py pack` 将该目录转换为[任何人均可核对的文件](scoreboard.md#check)。

## 接入其他智能体 {#add-another-agent}

固定其[容器镜像](../../agents/build.py)版本，配置[启动器](../../agents/launch.py)，并使[中继](../../agents/relay.py)支持其 API。容器中的 [`eosworld mcp`](../../src/embodiedosworld/connect/mcp.py) 和 Python 库须能访问 worker 的 socket。

`uv run pytest tests/test_agents.py` 用于测试适配器，不需要 Docker、SSH 或模型密钥。
