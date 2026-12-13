# 场景测量

锁步速率按一次带评分的测试计算。每帧耗时按绘制一次 RGB 计算。没有另外注明的表格，数据都来自同一台 20 核 Arm Linux 计算机（NVIDIA GB10）。在你的 x86 Linux 或 macOS 机器上，数字会不同。

## 锁步 {#lockstep}

[每格五次成功运行](../../scripts/compare/results/scenes-lockstep.csv)，使用 MuJoCo 4.1.0，运行带八颗珠子的指令变更测试，共 2,600 个 tick。杯子的初始位置随机器人而定。表中是每秒 tick 数的中位数。

| 场景 | 机器人 | 较早的版本 | 串行（默认） | 视频并行 |
| --- | --- | ---: | ---: | ---: |
| 公寓 | Panda | 408 | 895 | 1,231 |
| 公寓 | TIAGo | 437 | 944 | 1,315 |
| 露台 | Panda | 504 | 845 | 1,136 |
| 露台 | TIAGo | 535 | 872 | 1,231 |
| 室内外连通 | Panda | 382 | 737 | 976 |
| 室内外连通 | TIAGo | 405 | 764 | 1,026 |
| 建模厨房 | Panda | 506 | 510 | 646 |
| 建模厨房 | TIAGo | 510 | 517 | 667 |

[CPU 计时区间](#speed-beside-other-simulators)包括 gRPC、设备数据交换、经典 RGB-D、物理、检查和视频写入，不包括准备阶段和编码器最后的刷新。每个 OSMesa 上下文使用一个线程。`--pipeline-video` 在第二个上下文中并行绘制一帧旁观画面，并在评分前把它写完。命令、轨迹、传感器哈希和视频都与串行运行一致。最多有三次测试同时运行。视频并行时，TIAGo 在室内外连通场景中的速率为 994 到 1,047 tick/s。中位数不能保证每次都赶上时限。

[场景检查](scenes.md)另外在 macOS 和 Linux aarch64 上，对每种布局测试了一个起点。所有参考运行都通过，所有反例都按预期失败。[测试代码](../../tests/test_environments.py)还覆盖了关节和通行。

## Filament 每帧耗时 {#filament-frame-time}

[绘制测试](../../scripts/compare/results/scenes.csv)使用 tick 250 时的 TIAGo、烘焙过的 fast 旁观相机，以及同步回读的 1280 × 720 RGB。每个场景合并三次运行的数据，每次先预热五次，再绘制 40 次。计时不包括准备、烘焙、物理步进、深度和编码。

| 场景 | 平均，ms | p95，ms |
| --- | ---: | ---: |
| 公寓 | 6.74 | 9.44 |
| 露台 | 6.18 | 8.41 |
| 室内外连通 | 6.99 | 9.83 |

## 建模厨房 {#modeled-kitchen}

对[整个房间](../media/modeled-kitchen.jpg)按同样的方法测量，结果是[平均 5.54 ms，p95 为 7.08 ms](../../scripts/compare/results/paired.csv)（`optimized`）。[另一次运行](../../scripts/compare/results/busy.json)绘制 40 次，平均 11.28 ms。

下表使用 tick 250 时 TIAGo 的单张视图。Filament 使用软件 Vulkan，Cycles 使用 96 个采样、种子 23 和 Open Image Denoise。上面的计时只针对整个房间的视图。

| 相机 | Filament quality | Filament fast | 离线 Cycles |
| --- | ---: | ---: | ---: |
| 房间 · 1280 × 720 | 0.0414 | 0.0437 | 0.0399 |
| 头部 · 640 × 480 | 0.2307 | 0.2263 | 0.3274 |

表中是 CLIP-IQA 分数。CLIP-IQA 在图像中心裁剪出的 224 像素区域上使用 ViT-B/32。分数是 “Natural photo.” 相对于 “Synthetic photo.” 的 softmax 概率，用余弦相似度 × 100 计算。房间视图裁剪后，窗户的大部分不在其中。分数会随取景和措辞变化，不能用来评价深度或抓取。

## 贴图厨房 {#textured-kitchen}

六种机器人的 1280 × 720 房间 RGB，quality 预设平均 15.96–21.20 ms，fast 预设平均 7.79–8.64 ms。在 640 × 480 下，quality 预设的外部/腕部相机平均耗时，Panda 为 12.05/9.67 ms，TIAGo 为 12.63/9.90 ms。每个平均值都是预热五次后同步绘制 40 次的结果，不包括准备、烘焙和编码。

TIAGo 场景的烘焙连同准备，在 Apple 芯片的 CPU 上用了 29 s（Blender 4.2.0，无显示器封装脚本），在 GB10 CUDA 上用了 148 s（Blender 4.0.2，调整过 launch bounds，含首次编译内核）。随后的五种布局各用了 6.5–6.8 s。

## 精简厨房 {#compact-kitchen}

测试在一台共用的 arm64 机器上进行，使用 Python 3.12.13 和 MuJoCo 4.1.0。场景中没有液体和珠子，六种机器人都保持初始姿态，各运行 500 步，每步 1 ms，不渲染。运行中没有出现警告。每种只运行一次，构建用时 0.235–1.590 s，步进用时 0.193–0.482 s。另一项检查用 14 N 抓住杯子，抬高 100 mm 并保持 200 步，杯子实际升高 99.78–99.91 mm。直接对抽屉施加 9 N 的力 0.4 s，抽屉和里面的积木移动了约 88 mm。这些检查没有测试通过拉手开抽屉。

## 演示 {#demonstrations}

[录制的倒水](showcase.md)使用 5,000 个 CPU 粒子、80 mL 水和软件 Vulkan。Panda 倒入 80 mL。TIAGo 倒入 79.984 mL，洒出 0.016 mL。

## 重现 {#reproduce}

测量锁步时，使用 [Linux OSMesa](setup.md#more-examples)，并下载[厨房素材](kitchen-assets.md)。

```sh
scene=connected
uv run python -m scripts.compare.measure lockstep "out/$scene.json" \
  --scene "$scene" --robot tiago
uv run python -m scripts.compare.measure lockstep \
  "out/$scene-overlap.json" --scene "$scene" --robot tiago \
  --pipeline-video
uv run python -m scripts.compare.measure lockstep out/modeled.json \
  --kitchen modeled --robot tiago
```

测量 Filament 时，先[烘焙每个场景](scenes.md)和[建模厨房](modeled-kitchen.md#render)。每次运行都使用新的目录。在只有一块 GPU 的机器上，从 `nvidia-smi -L` 查到 `GPU_UUID` 并设置好。

```sh
. .venv/bin/activate
scene=connected
for run in 1 2 3
do
    uv run python -m scripts.bench_modeled "out/$scene-$run" \
      --scene "$scene" \
        --room-only --presets fast --uuid "$GPU_UUID"
done
python -m scripts.bench_modeled out/modeled/bench --uuid "$GPU_UUID" \
  --wait 1800
python -m scripts.render_rates episodes/changes.json out/rates.json \
  --kitchen modeled
```

在准备之前，以及每连续绘制十次之前，基准脚本都会等待，直到 GPU 占用率的两次读数都低于 30%。用 `--burst 40` 可以合并为一个计时区间。`render_rates` 命令测量完整的相机时间表。

## 与其他仿真器的速度比较 {#speed-beside-other-simulators}

[![几个 Panda 场景的物理原始步速中位数和 RGB-D 耗时](../media/comparison.png)](../media/comparison.svg)

| EmbodiedOSWorld · 桌面 | robosuite · Lift | Playground · PandaPickCube |
| --- | --- | --- |
| ![Panda 与杯子和积木](../../scripts/compare/results/eow.png) | ![有墙的房间里，Panda 与方块](../../scripts/compare/results/robosuite.png) | ![反光地面上，Panda 与方块](../../scripts/compare/results/playground.png) |

测量使用一个 CPU 核，不使用 GPU。各场景的模型和步长不同，不能直接排名。

| 场景 | Geom 数 | 步长 | 原始步数/s | RGB-D，ms |
| --- | ---: | ---: | ---: | ---: |
| [EmbodiedOSWorld 桌面](../../scripts/compare/results/eow.json) | 141 | 1 ms | 70,415 | 73.9 |
| [robosuite Lift](../../scripts/compare/results/robosuite.json) | 90 | 2 ms | 56,225 | 128.2 |
| [Playground PandaPickCube](../../scripts/compare/results/playground.json) | 83 | 5 ms | 136,214 | 393.9 |

- **物理**在一个核上使用原生 `mj_step`，控制量固定。预热 250 步后，运行五组、每组 2,000 步，取中位数。EmbodiedOSWorld 使用 MuJoCo 4.1.0，其余使用 3.3.7。
- **RGB-D** 使用 OSMesa，1280 × 720，复位位姿，45° 视场角，关闭 MSAA。预热三次后绘制十对图像，取中位数，包括场景更新和回读。
- **带评分的测试**：Panda 不绑定 CPU 核，锁步运行五次，达到 [906 tick/s](../../scripts/compare/results/lockstep.json)（898–916）。每次 2,600 个 tick，带八颗珠子，包括感知、与客户端的数据交换和检查，不包括准备阶段和最后的刷新。
- **单位不同的结果**：[Genesis](../../scripts/compare/results/genesis.json) 的 Python 场景步进为 7,604 步/s（1 ms，近似的手指腱模型）。Playground 的 JIT MJX 策略步进为 1,848 步/s（20 ms，动作全为零）。
- **安装**：较早时在全新环境中测试，从克隆仓库到测试通过，[Linux arm64 用了 105.76 s](../../scripts/compare/results/linux.times)，[Apple 芯片用了 49.35 s](../../scripts/compare/results/mac.times)，其中 Linux 包括在本地安装 OSMesa。当时使用的是开发版启动脚本，现在的安装时间没有测量。[软件包检查](../../scripts/compare/results/install.txt)记录了缺少 ARM wheel、需要 GPU 和无法下载 RoboCasa 素材的情况。这些结论只适用于我们试过的安装方式。

要重现这些结果，请按[重现说明](../../scripts/compare/README.md)操作。另有[测量脚本](../../scripts/compare/measure.py)、[原始数据](../../scripts/compare/results/)和[绘图脚本](../../scripts/compare/chart.py)。
