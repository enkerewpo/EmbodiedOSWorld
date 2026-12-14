# 命令行

所有命令都以 `eow` 开头，它是 EmbodiedOSWorld 的缩写。在仓库目录里用 `uv run eow …` 运行。`uv run eow --help` 列出全部命令，`uv run eow check --help` 说明其中一个。

## 试一试 {#try-it}

| 命令 | 作用 |
| --- | --- |
| `./quickstart` | 找到 OpenGL，然后运行 `eow quickstart` |
| `eow quickstart` | 下载缺少的文件，运行第一次测试 |

两者都可以加 `--clock realtime`，以及 `--kitchen modeled` 或 `--scene apartment`、`patio`、`connected`。

## 搭建和检查 {#build-and-check}

这些命令输出 JSON。结果没有问题时退出码为 0，否则为 1。

| 命令 | 作用 |
| --- | --- |
| `eow assets` | 列出房间、地面和积木 |
| `eow block NAME` | 单独搭出一个积木，按下它的按钮，拉开它的门。参数是名字或文件夹 |
| `eow add github.com/OWNER/REPO/FOLDER@TAG` | 从 GitHub 安装一个积木 |
| `eow check scene.json` | 指出场景哪里有问题。加上 `--task goal.bddl` 同时检查目标 |
| `eow try scene.json goal.bddl solve.py` | 运行你的解法并评分 |
| `eow episode scene.json goal.bddl episode.json --text "…"` | 写出测试文件 |

`--output FOLDER` 保存图片，`try` 保存的是视频。`--robot` 选择机器人。

## 接入系统 {#connect-a-system}

| 命令 | 作用 |
| --- | --- |
| `eow mcp --robot panda` | 启动一台仿真机器人，提供给 MCP 客户端 |
| `eow serve episode.json OUTPUT` | 运行测试，等待你的系统通过 gRPC 连接 |
| `eow tools`、`eow call TOOL '{…}'` | 在[正式测试](agents.md#trial)里列出机器人的工具，或使用其中一个 |

`eow mcp` 还可以加 `--scene FILE` 或 `--kitchen real`。`eow serve` 有下面这些选项。

| 选项 | 取值 |
| --- | --- |
| `--clock` | `lockstep`（默认）或 `realtime` |
| `--port` | 默认 50051，设为 0 时自动选择 |
| `--kitchen`、`--scene` | 换掉测试文件里的地点 |
| `--record-fps` | 同时[为训练录制](data.md)。加上 `--privileged` 保存真实位置和掩码 |
| `--source` | 录制数据的来源标签，`os` 或 `teleop` |

`OUTPUT` 必须是新文件夹。`eow serve` 的退出码：0 表示有效且通过，1 表示有效但失败，2 表示无效。

## 脚本 {#scripts}

| 脚本 | 作用 |
| --- | --- |
| [`fetch_assets.py`](../../scripts/fetch_assets.py)、[`fetch_kitchen.py`](../../scripts/fetch_kitchen.py)、[`fetch_render.py`](../../scripts/fetch_render.py) | 一次下载全部文件，适合之后要断网的电脑 |
| [`demo.py`](../../scripts/demo.py)、[`showcase.py`](../../scripts/showcase.py) | [脚本演示](showcase.md) |
| [`collect_data.py`](../../scripts/collect_data.py)、[`view_data.py`](../../scripts/view_data.py)、[`export_data.py`](../../scripts/export_data.py)、[`teleop.py`](../../scripts/teleop.py) | [采集数据](data.md) |
| [`train_act.py`](../../scripts/train_act.py)、[`evaluate_act.py`](../../scripts/evaluate_act.py) | [训练策略](training.md) |
| [`replay.py`](../../scripts/replay.py)、[`render_gallery.py`](../../scripts/render_gallery.py)、[`bake_kitchen.py`](../../scripts/bake_kitchen.py) | [图片和视频](rendering.md) |
| [`check_tasks.py`](../../scripts/check_tasks.py)、[`check_scenes.py`](../../scripts/check_scenes.py) | 用脚本机器人测试评分 |

在前面加上 `uv run` 运行。

## 设置 {#settings}

| 变量 | 含义 |
| --- | --- |
| `EOW_RENDERER` | `auto`、`classic` 或 `filament`，见[渲染](rendering.md) |
| `EMBODIEDOSWORLD_CACHE`、`EMBODIEDOSWORLD_ASSETS`、`EMBODIEDOSWORLD_KITCHEN` | [下载的文件放在哪里](models.md#where-the-files-are) |
