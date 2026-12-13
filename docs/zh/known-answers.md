# 评分准不准？

只有评分正确，基准才有用。我们用事先知道结果的运行来测试评分。其中 39 次脚本运行正确完成任务，必须通过。另外 55 次故意犯错，例如拿错杯子，或者短暂洒出，必须失败。

## 运行一项检查 {#run-one-check}

[安装模型](setup.md#more-examples)后，可以运行 CPU 上的那部分测试，也可以单独运行一次倒水。

```sh
uv run pytest -q tests/test_known_answers.py
uv run scripts/check_tasks.py --robot panda --task pour_water \
  --output out/pour-check
```

结果应该是一次参考运行通过，两次反例失败。在 `nested_cup` 中，把装满的杯子放进碗里，算作没有倒出任何珠子。一颗珠子只计入包含它的最窄的那个容器。

## 运行全部检查 {#run-all-of-them}

安装[贴图素材](setup.md#more-examples)和一个 RGB-D 渲染器。在 macOS 上使用 `uv run scripts/check_tasks.py`。在无显示器、带 NVIDIA EGL 和 CUDA 的 Linux 上使用：

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=classic uv run \
  scripts/check_tasks.py
```

如果要在[建模厨房](modeled-kitchen.md)里使用同样的目标和期限，运行：

```sh
uv run scripts/check_tasks.py --kitchen modeled --no-video \
  --output out/known-modeled
```

`--modeled` 是 `--kitchen modeled` 的简写。默认按各测试文件的设置选择厨房。`--no-video` 不编码视频，但相机故障仍会用到 RGB-D。

打开 `out/known-answers/` 或你指定的输出目录下的 `results.md`。每一行都链接到判定结果，有视频时也链接到视频。出现异常、判定与预期不符，或者反例没有触发它要测试的条件时，脚本返回非零值。

## 覆盖范围 {#coverage}

Panda 和 TIAGo 使用与 worker 相同的静置和恢复流程。每毫秒先处理事件，再做检查。自动生成的测试中，应当达成的目标要在最后 200 个采样中都成立。测试过程中，不会直接改写任何物体的位姿。

- **操作**覆盖[厨房目标](tasks.md#the-tasks)、两种叠放顺序、八颗珠子，以及 [80 mL、5,000 个粒子](../../episodes/pour.json)。
- **变更**包括在 tick 50 取消、替换，以及一种需要收尾的情况：在 9,000 取消，要求不晚于 12,000（含）关好。
- **故障**在 `[100, 300)` 内让每个相机丢帧，并检查恢复。TIAGo 延迟的底盘命令在 100 提交，必须在 150 生效，并产生里程计读数。
- **反例**包括拿错物体、去做已失效的目标、漏掉收尾、只保持 199 个采样、短暂倾倒，以及期限为 150 个 tick 时在 tick 151 才确认。见[边界测试](../../tests/test_episode.py)。

## 可达范围的限制 {#reach-limits}

运行脚本会在静置之前调整[抽屉](../../scripts/reference_drawer.py)和[冰箱](../../scripts/reference_fridge.py)的位置。要重现这些工位，请使用其中的设置函数。原来的抽屉把手距 Panda 底座约 0.99 m。

冰箱脚本会移开桌子以留出空间，TCP 速度最高用到 1.85 m/s。TIAGo 还用到了躯干执行器，而 gRPC 不提供这个执行器。脚本运行通过，只说明从这个起点、用 SDK 控制时够得到。公开命令的 TCP 速度上限是 1 m/s。
