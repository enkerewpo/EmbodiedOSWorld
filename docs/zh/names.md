# 命令行

在仓库目录下运行命令。启动脚本会检查 OpenGL，下载并校验素材，然后运行一次带评分的 Panda 测试。需要预先安装什么，见[安装](setup.md)。

```sh
uv run eow quickstart --help
./quickstart --scene apartment
```

## 启动脚本与 worker {#launcher-and-worker}

`./quickstart` 是 `uv run --locked eow quickstart` 的封装。要运行自己的测试，请启动一个 [worker 和一个客户端](connect.md#run-a-pair)。

```sh
uv run python -m embodiedosworld.server --help
```

| 选项 | 取值 |
| --- | --- |
| `--clock` | `lockstep`（默认）或 `realtime` |
| `--kitchen` | `legacy`（启动脚本的默认值）、`episode`（worker 的默认值）或 `modeled`（两者都可用） |
| `--scene` | `apartment`、`patio` 或 `connected`，用来代替 `--kitchen` |
| `--port` | worker 端口，默认 50051。设为 0 时自动选择。 |
| `--record-fps` | worker 的[录制帧率](data.md)。加上 `--privileged` 可保存位姿和掩码。 |
| `--source` | worker 录制数据的来源标签，`os` 或 `teleop` |

worker 的参数是 `episode output`。输出目录必须是新的。退出码 0 表示测试有效且通过，1 表示测试有效但失败，2 表示测试无效。准备阶段出错时也返回非零值。

## 脚本 {#scripts}

在每个路径前加上 `uv run`。

| 脚本 | 选项 |
| --- | --- |
| [scripts/client.py](../../scripts/client.py) | `--address`、`--noop` |
| [scripts/demo.py](../../scripts/demo.py) | 选择 `--robot`、`--pour` 或 `--cloth`。用 `--particles` 和 `--radius` 设置珠子。 |
| [scripts/check_tasks.py](known-answers.md) | `--robot`、`--task`、`--output`、`--no-video`、`--kitchen` |
| [scripts/bench.py](../../scripts/bench.py) | `--steps`、`--frames`、`--robot`、`--particles`、`--radius` |
| [scripts/profile_particles.py](../../scripts/profile_particles.py) | `--steps` |
| [scripts/bench_kitchen.py](../../scripts/bench_kitchen.py) | `--robot`、`--steps`、`--frames`、`--backend`、`--kitchen` |

用 `EMBODIEDOSWORLD_ASSETS` 指定 Menagerie 模型的位置，用 `EMBODIEDOSWORLD_KITCHEN` 指定厨房设施的位置。另见[素材安装](setup.md#more-examples)、[渲染器](rendering.md)、[演示](showcase.md)和 [Blender 回放](replay.md)。
