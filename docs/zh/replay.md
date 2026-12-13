# 离线渲染

一份记录由一个 glTF 场景和一条位姿轨迹组成。离线渲染的画面用于展示；评测传感器时，请使用当时记录下来的观测。

## 用 Blender 渲染 {#render-with-blender}

假设 `out/run` 中有一份厨房记录。在 `PATH` 中安装带 glTF 和 Cycles 的 Blender 4.x，或者把 `EOW_BLENDER_PYTHON` 设为带 `bpy` 的 Python。

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 101 \
  --stride 40
```

这条命令渲染第 0、40 和 80 行。`--stop` 指定的行不包括在内。用 `--start` 从中间继续，去掉 `--stop` 则渲染到结尾。记录为 1 kHz 时，步幅 40 对应 25 fps。[演示](showcase.md)记录中的 tick 0、40 和 80，对应第 0、1 和 2 行。回放会覆盖 `frames/<nine-digit-tick>.png`，每个 tick 使用在它之前（含它本身）最近的液体网格。

[脚本](../../scripts/replay.py)会清空 Blender 的启动场景。较早的记录也可以直接在后台回放。

```sh
blender --background --factory-startup --python-exit-code 1 \
  --python scripts/replay.py -- out/run --camera kitchen --stop 101 \
  --stride 40
```

默认相机 `external` 使用 1280 × 960。如果记录中有，也可以选择 `kitchen`、`wrist` 或 `observer`。用 `--size WIDTH HEIGHT` 设置分辨率，用 `--samples` 设置 Cycles 每个像素的采样数。

## 直接录制 {#record-directly}

使用一个新的目录。关闭导出器时，压缩的轨迹文件才算写完。

```python
from contextlib import closing
import mujoco as mj
from embodiedosworld.rendering.export import Exporter
from embodiedosworld.scenes.compose import build

model, data = build("panda", cloth=True)
with closing(Exporter(model, "out/drop")) as output:
    output.record(data, 0)
    for tick in range(1, 201):
        mj.mj_step(model, data)
        output.record(data, tick)
```

## 使用其他渲染器 {#use-another-renderer}

把下面的文件一起复制。用 Blender 回放时，还需要脚本使用的 [HDR 素材](../../src/embodiedosworld/render_assets/)。素材原来的许可证仍然适用。

| 文件 | 内容 |
| --- | --- |
| `scene.gltf` | 第一个采样、节点、相机和材质（glTF 2.0） |
| `scene.bin` | 顶点位置、已有的法线、UV 和三角形索引 |
| `poses.jsonl.gz` | 每个记录的 tick 一行 JSON |
| `liquid/<nine-digit-tick>.npz` | 可选，世界坐标系下的液面 |

`Exporter.record(data, tick, liquid=None)` 保存整数 `tick` 和以秒为单位的 `time`。把 `bodies` 和 `flex` 的键与节点名对应起来。

- 替换刚体的绝对变换 `[x,y,z,qw,qx,qy,qz]`，保留局部子节点和固定的世界节点。`wrist` 朝向 −Z，+Y 向上。
- 按网格顺序替换世界坐标系下的 flex 顶点，并重新计算双面法线。液体数组是 `vertices`、`faces` 和可选的 `normals`。
- 从 Z 轴朝上、以米为单位的坐标转到 glTF 原生坐标，使用 `[x,z,-y]` 和 `[qx,qz,-qy,qw]`。Blender 会自动完成这个转换。

导出时会省略隐藏的组和 site，把无限长的轴截断到 ±5 m，并使用现有的材质参数、盒体的平面纹理和带索引的网格 UV。
