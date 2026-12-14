# 脚本演示

三个短脚本分别完成抓起马克杯、倒水和叠放两个杯子。脚本直接读取物体的真实位置，因此只能说明任务可以完成，不能说明被测系统具备完成该任务的能力。脚本可用于检查安装，或制作视频。

## 运行一个演示 {#run-one}

```sh
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run scripts/showcase.py --robot panda --task pick \
  --kitchen modeled --output out/guide-pick
```

输出目录中的 `observer.mp4` 为视频，`result.json` 记录任务是否成功。每次运行均须使用新的输出目录。

| `--task` | 结束时必须满足的条件 |
| --- | --- |
| [`pick`](../../tasks/showcase_pick.bddl) | 马克杯直立，并被夹持在距桌面至少 6 cm 的高度。 |
| [`pour`](../../tasks/showcase_pour.bddl) | 碗中至少有 80% 的水，玻璃杯仍被举起。 |
| [`stack`](../../tasks/showcase_stack.bddl) | 一个杯子叠放在另一个上面，两个杯子均直立，夹爪已松开。 |

`--robot` 可取 `panda` 或 `tiago`。

## 视频 {#videos}

<div class="catalog pair">
<figure class="plate">
<Movie name="panda" picture="panda-pour" label="Panda 抓起杯子、倒水并叠放杯子" />
<figcaption>Panda</figcaption>
</figure>
<figure class="plate">
<Movie name="tiago" picture="tiago-pour" label="TIAGo 抓起杯子、倒水并叠放杯子" />
<figcaption>TIAGo</figcaption>
</figure>
</div>

## 制作高清视频 {#make-your-own-in-hd}

如需 1280 × 720 的视频，先配置 [Filament Vulkan](rendering.md) 和 [Blender](modeled-kitchen.md#render)，再运行全部六段演示。

```sh
uv run python -m embodiedosworld.downloads.fetch_render
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for robot in panda tiago; do
  uv run python -m scripts.bake_kitchen --robot "$robot" --kitchen modeled
  for task in pick pour stack; do
    uv run scripts/showcase.py --robot "$robot" --task "$task" \
      --kitchen modeled --hd --backend cpu --particles 5000 \
      --output "out/$robot/$task"
  done
done
```

使用 `real` 厨房时，删去两条命令中的 `--kitchen modeled`。仅 `pour` 使用 `--particles` 和 `--backend`（`auto`、`cpu`、`cuda`），水量为 80 mL。`--video-ticks 40` 以 25 fps 录制。`--camera` 可选 `external`（动作近景）、`wide` 或 `kitchen`。省略 `--hd` 时恢复为 640 × 480，垂直视角不变。

### 用 Cycles 渲染一帧 {#render-one-frame-with-cycles}

以下命令使用 [Cycles](replay.md) 渲染第一次倾斜杯子时的静帧，其中先将 tick 换算为采样行号。

```sh
run=out/panda/pour
sample=$(uv run python -c 'import json, sys
ticks = json.load(open(sys.argv[1]))["stage_ticks"]
print(round(ticks["tilt_85"] / 40))' "$run/result.json")
uv run scripts/replay.py --cycles "$run" --camera external \
  --start "$sample" --stop "$((sample + 1))" --samples 32
```

## `result.json` 里的其他数值 {#more-values-in-result-json}

`result.json` 还包含以下数值，它们不影响判定结果。

| 字段 | 含义 |
| --- | --- |
| `max_finger_overlap_mm` | 所有 tick 中手指嵌入物体的最大深度，无嵌入时为零 |
| `min_glass_clearance_mm` | 倒水期间，在手指与玻璃杯高度重叠的 tick 中，两者外观间距下界的最小值 |
| `min_frame_clearance_mm` | 同一下界，仅统计采样帧 |
| `stage_ticks`、`end_tick` | 各动作及演示完成时的 tick |
| `volumes_ml` | 结束时水的分布 |

指垫的接触余量为 0.2 mm，玻璃杯壁另加 0.45 mm。间距检验先按玻璃杯高度截取手指的三角面，再沿夹爪闭合方向将其投影到包围杯体的圆柱上。正值表示两者已分离。由于玻璃杯上下粗细不同，出现负值时需要进一步检查。间距不影响评分。
