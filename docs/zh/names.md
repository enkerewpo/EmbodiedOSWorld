# 命令行

所有命令均以 `eosworld` 开头，为 EmbodiedOSWorld 的缩写。[安装一次](setup.md)后，即可在任意目录下运行。旧名称 `eow` 仍可使用。`eosworld --help` 列出全部命令，`eosworld check --help` 说明其中一个命令。

## 快速体验 {#try-it}

| 命令 | 作用 |
| --- | --- |
| `eosworld quickstart` | 下载缺少的文件，并运行第一次测试 |
| `eosworld drive` | 用键盘或手柄[操控机器人](data.md#drive-the-robot-yourself) |
| `eosworld run program.py` | 运行使用 EmbodiedOSWorld 库的 Python 程序，文件名之后的内容均传给该程序 |

`quickstart` 可附加 `--json`、`--clock realtime`，以及 `--kitchen legacy` 或 `--scene apartment`、`patio`、`connected`。

## 构建与检查 {#build-and-check}

以下命令输出 JSON。结果正常时退出码为 0，否则为 1。

| 命令 | 作用 |
| --- | --- |
| `eosworld assets` | 列出机器人、房间、地面和积木 |
| `eosworld block NAME` | 构建单个积木并按下其按钮。参数为名称或文件夹 |
| `eosworld add github.com/OWNER/REPO/FOLDER@TAG` | 从 GitHub 安装一个积木 |
| `eosworld check scene.json` | 报告场景存在的问题。添加 `--task goal.bddl` 可同时检查目标 |
| `eosworld try scene.json goal.bddl solve.py` | 运行用户的解法并评分 |
| `eosworld episode scene.json goal.bddl episode.json --text "…"` | 生成测试文件 |

`--output FOLDER` 保存图片，对 `try` 则保存视频。`--robot` 选择机器人。

## 接入系统 {#connect-a-system}

| 命令 | 作用 |
| --- | --- |
| `eosworld urdf go2 FOLDER` | 将机器人及其网格模型导出为 URDF |
| `eosworld mcp --robot panda` | 仿真一台机器人，并提供给 MCP 客户端 |
| `eosworld robot panda` | 仿真一台持续运行的机器人，供以下两条命令、`eosworld mcp` 和 `Robot()` 使用，直至用户停止 |
| `eosworld tools`、`eosworld call TOOL '{…}'` | 列出当前机器人的工具，或[调用其中一个](agents.md#try-the-tools-by-hand) |
| `eosworld serve episode.json OUTPUT` | 运行测试，并等待被测系统通过 gRPC 连接 |

`eosworld robot` 和 `eosworld mcp` 还可附加 `--scene FILE`、`--kitchen real` 和 `--window`。`eosworld serve` 支持以下选项。

| 选项 | 取值 |
| --- | --- |
| `--clock` | `lockstep` 或 `realtime`，省略时沿用任务文件的设置 |
| `--layout` | 1、2 或 3，用于含多种场景布局的任务，默认 1 |
| `--port` | 默认为 50051，设为 0 时选择空闲端口 |
| `--kitchen`、`--scene` | 使用测试文件之外的其他地点 |
| `--record-fps` | 同时[为训练录制数据](data.md)。添加 `--privileged` 可保存真实位置和掩码 |
| `--source` | 记录的来源标签，取 `os` 或 `teleop` |
| `--no-observer-video` | 跳过单独的观察视频及其编码，被测系统接收的传感器帧不变 |
| `--window` | 在窗口中实时显示机器人的执行过程，仅支持锁步时钟，不影响计时和评分 |

`OUTPUT` 必须是新文件夹。`eosworld serve` 的退出码为：0 表示有效且通过，1 表示有效但失败，2 表示运行无效。

## 探测光追 {#check-ray-tracing}

`eosworld render-capabilities` 不加载场景，直接探测硬件光追，并以 JSON 输出结果，见[渲染档位](render-profiles.md)。

| 选项 | 取值 |
| --- | --- |
| `--backend` | `auto`、`ovrtx`、`metal-rt` 或 `vulkan-rt`。默认取 `EOW_RT_BACKEND`，未设置时为 `auto` |
| `--profile` | `realtime-rt` 或 `pathtrace-reference`。默认取当前的 `EOW_RENDER_PROFILE`（须为二者之一），否则为 `realtime-rt` |
| `--require raytrace` | 硬件光追不可用时退出码为 2 |

## 脚本 {#scripts}

| 脚本 | 作用 |
| --- | --- |
| [`fetch_assets.py`](../../src/embodiedosworld/downloads/fetch_assets.py)、[`fetch_kitchen.py`](../../src/embodiedosworld/downloads/fetch_kitchen.py)、[`fetch_render.py`](../../src/embodiedosworld/downloads/fetch_render.py) | 一次性下载全部文件，适用于之后需离线使用的计算机 |
| [`demo.py`](../../scripts/demo.py)、[`showcase.py`](../../scripts/showcase.py) | [脚本演示](showcase.md) |
| [`collect_data.py`](../../scripts/collect_data.py)、[`view_data.py`](../../scripts/view_data.py)、[`export_data.py`](../../scripts/export_data.py) | [采集数据](data.md) |
| [`train_act.py`](../../scripts/train_act.py)、[`evaluate_act.py`](../../scripts/evaluate_act.py) | [训练策略](training.md) |
| [`replay.py`](../../scripts/replay.py)、[`render_gallery.py`](../../scripts/render_gallery.py) | [图片](rendering.md) |
| [`check_tasks.py`](../../scripts/check_tasks.py)、[`check_scenes.py`](../../scripts/check_scenes.py) | 以脚本机器人测试评分 |

可在任意目录下运行，例如 `eosworld run scripts/demo.py --robot panda`。

## 设置 {#settings}

| 变量 | 含义 |
| --- | --- |
| `EOW_RENDERER` | `auto`、`classic` 或 `filament`，见[渲染](rendering.md) |
| `EMBODIEDOSWORLD_CACHE`、`EMBODIEDOSWORLD_ASSETS`、`EMBODIEDOSWORLD_KITCHEN` | [下载文件的存放位置](models.md#where-the-files-are) |
