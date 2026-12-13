# 脚本演示

三个短脚本分别完成拿起马克杯、倒水和叠放两个杯子。脚本直接读取物体的真实位置，所以只能说明任务做得到，不能说明某个系统有能力完成。可以用它们检查安装，或者制作视频。

## 运行一个演示 {#run-one}

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/showcase.py --robot panda --task pick \
  --kitchen modeled --output out/guide-pick
```

输出目录里的 `observer.mp4` 是视频，`result.json` 写明任务是否成功。每次运行都要换一个新目录。

| `--task` | 结束时必须满足的条件 |
| --- | --- |
| [`pick`](../../tasks/showcase_pick.bddl) | 马克杯直立，被夹在离桌面至少 6 cm 的高度。 |
| [`pour`](../../tasks/showcase_pour.bddl) | 碗里至少有 80% 的水，玻璃杯仍被举着。 |
| [`stack`](../../tasks/showcase_stack.bddl) | 一个杯子放在另一个上面，两个都直立，夹爪已松开。 |

`--robot` 可以是 `panda` 或 `tiago`。

## 视频 {#videos}

<div class="catalog pair">
<figure class="plate">
<video controls playsinline preload="none" poster="../media/panda-pour.jpg" :src="withBase('/media/panda.mp4')" aria-label="Panda 拿起杯子、倒水、叠放杯子"></video>
<figcaption>Panda</figcaption>
</figure>
<figure class="plate">
<video controls playsinline preload="none" poster="../media/tiago-pour.jpg" :src="withBase('/media/tiago.mp4')" aria-label="TIAGo 拿起杯子、倒水、叠放杯子"></video>
<figcaption>TIAGo</figcaption>
</figure>
</div>

<script setup>
import { withBase } from 'vitepress'
</script>

## 制作高清视频 {#make-your-own-in-hd}

要得到 1280 × 720 的视频，先配置 [Filament Vulkan](rendering.md) 和 [Blender](modeled-kitchen.md#render)，再运行全部六段演示。

```sh
uv run scripts/fetch_render.py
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

如果要用 `real` 厨房，去掉两条命令里的 `--kitchen modeled`。只有 `pour` 会用到 `--particles` 和 `--backend`（`auto`、`cpu`、`cuda`），水量是 80 mL。`--video-ticks 40` 按 25 fps 录制。`--camera` 可以选 `external`（动作近景）、`wide` 或 `kitchen`。不加 `--hd` 时分辨率是 640 × 480，垂直视角不变。

### 用 Cycles 渲染一帧 {#render-one-frame-with-cycles}

下面的命令用 [Cycles](replay.md) 渲染第一次倾斜杯子时的静帧。其中先把 tick 换算成采样行号。

```sh
run=out/panda/pour
sample=$(uv run python -c 'import json, sys
ticks = json.load(open(sys.argv[1]))["stage_ticks"]
print(round(ticks["tilt_85"] / 40))' "$run/result.json")
uv run scripts/replay.py --cycles "$run" --camera external \
  --start "$sample" --stop "$((sample + 1))" --samples 32
```

## 抓取和倒水的测量值 {#grasp-and-pour-measurements}

`result.json` 还包含下面这些数值，它们不影响判定结果。

| 字段 | 测量内容 |
| --- | --- |
| `max_finger_overlap_mm` | 所有 tick 中手指嵌入物体的最大深度，没有嵌入时为零 |
| `min_glass_clearance_mm` | 倒水期间，在手指与玻璃杯高度重叠的 tick 中，两者外观间距下界的最小值 |
| `min_frame_clearance_mm` | 同一个下界，只统计采样帧 |
| `stage_ticks`、`end_tick` | 各个动作和整个演示完成时的 tick |
| `volumes_ml` | 结束时水的分布 |

指垫的接触余量是 0.2 mm，玻璃杯壁另加 0.45 mm。计算间距时，先按玻璃杯的高度截取手指的三角面，再沿夹爪闭合方向投影，与包住杯子的圆柱比较。正值说明两者确实分开。玻璃杯上下粗细不同，出现负值时需要进一步查看。间距不影响评分。
