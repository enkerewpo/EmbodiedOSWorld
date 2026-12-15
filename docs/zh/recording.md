# 记录

每次测试都会留下一个目录，其中包含评分、视频，以及回放所需的数据。

## 查看结果 {#start-with-the-result}

```sh
uv run python -m json.tool out/my-first-run/result.json | less
```

| 字段 | 含义 |
| --- | --- |
| `success` | 机器人通过了测试。 |
| `passed`、`active` | 达成目标的任务数，以及结束时仍然有效的任务数。 |
| `violations` | 被违反的规则及违反时的 tick，按先后顺序排列。 |

[该示例](../../episodes/changes.result.json)为首次测试通过时的结果。

如果运行失败，记录违反规则时的 tick。随后在 `commands.jsonl` 中查找同一 tick，可得知系统当时发出的命令；在 `events.jsonl` 中查找同一 tick，可得知系统当时收到的指令。

## 全部文件 {#all-the-files}

| 文件 | 内容 |
| --- | --- |
| `result.json` | 目标、规则、时间数据和判定结果 |
| `observer.mp4` | 预览视频。仅包含部分仿真步，可能遗漏短暂的接触。 |
| `events.jsonl` | 指令、确认，以及系统报告的任务状态 |
| `commands.jsonl` | 系统发出的命令及每条命令的处理结果 |
| `sensors.jsonl` | 每张图像的拍摄时间、送达时间和有效性 |
| `manifest.json`、`start.npy` | 测试设置、版本、文件校验值和初始状态 |
| `truth.npz` | 按固定间隔保存的完整仿真器状态 |
| `scene.gltf`、`scene.bin`、`poses.jsonl.gz` | 用于[回放](replay.md)的形状和运动数据 |
| `volumes.json`、`liquid/` | 存在[液体](liquid.md)时的水量和水面数据 |

gRPC worker 在 `result.json` 的 `rendering` 字段中记录实际使用的渲染配置。比较实验时须固定渲染器和观测设置；渲染器名称相同不代表像素完全一致。`manifest.json` 的输入校验值使用带命名空间的键（`code/`、`inputs/`），旧记录则只使用文件名。

如需保存相机图像用于训练，在 worker 上添加 `--record-fps 10`。`--privileged` 还会保存物体的真实位置和分割掩码，这两类数据对被测系统均不可见。两者的用法见[采集数据](data.md)。
