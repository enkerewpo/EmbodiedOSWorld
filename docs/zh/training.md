# 训练策略

本指南训练一个小型策略以抬起杯子，并在其未见过的场景中进行测试。训练通过 [LeRobot](https://github.com/huggingface/lerobot) 使用 [ACT](https://github.com/tonyzhaozh/act)，需要一块 NVIDIA GPU。

## 1. 安装 LeRobot {#_1-install-lerobot}

```sh
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
```

```sh
uv pip install 'lerobot[training]==0.7.1' 'torch==2.13.0' \
  'torchvision==0.28.0' 'datasets==4.8.4' 'pyarrow==23.0.1' \
  'pandas==2.3.3' 'dill==0.3.8' 'multiprocess==0.70.16' 'av==15.1.0'
```

此后直接调用 `.venv/bin/python`，因为 `uv run` 会再次移除这些软件包。在没有显示器的机器上，需设置 `MUJOCO_GL=egl`、`EGL_PLATFORM=surfaceless` 和 `EOW_RENDERER=classic`。

## 2. 采集 200 次成功的抬起 {#_2-collect-200-successful-lifts}

```sh
mkdir -p out
.venv/bin/python scripts/collect_data.py out/lifts --seed 10000 \
  --count 200 --randomize all --fps 30 --camera-width 128 \
  >out/lifts.jsonl
.venv/bin/python scripts/view_data.py out/lifts
```

`out/lifts.jsonl` 的每一行对应一次尝试，其中部分尝试会失败。使用新的种子继续采集，直到累计 200 次成功，并保留失败的记录。

## 3. 导出并训练 {#_3-export-and-train}

```sh
.venv/bin/python scripts/export_data.py out/lifts --output out/lifts-v3 \
  --success-only --verify --preview out/lifts.png
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

`out/lifts.png` 显示导出数据中的示例图像。在投入数小时训练之前，应先查看该图像。整个过程不上传任何内容。

## 4. 在新场景上测试 {#_4-test-on-new-scenes}

第一次运行使用新的种子，取值范围与训练数据相同。第二次将杯子放在比策略见过的位置更远处。

```sh
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/in-range \
  --seed 20000 --count 50 --randomize all --record
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/outside \
  --seed 30000 --count 50 --randomize all --outer-mm 100 --record
```

`summary.json` 给出成功率及 95% 置信区间。评测脚本拒绝使用训练时用过的种子。应在查看任何结果之前确定要测试的检查点，并报告每一次尝试。

策略接收两个相机的图像、关节位置和夹爪宽度，在仿真器进程内运行，不经过 gRPC。仅当杯子在最后 200 ms 内持续保持抬起时，抬起才算成功。

抬起失败时，评测脚本给出第一个适用的原因。

| 原因 | 现象 |
| --- | --- |
| 碰撞 | 机械臂接触了杯子以外的物体。 |
| 从未抓住 | 两根手指从未同时接触杯子。 |
| 掉落 | 结束时杯子不在夹爪中。 |
| 保持失败 | 杯子仍被夹持，但位置过低、倾斜或保持时间不足。 |

## 训练其他策略 {#train-another-policy}

安装 LeRobot 中该策略对应的 extra，并替换 `--steps 5000`。

- Diffusion policy：`--policy diffusion --steps 2000`
- SmolVLA：`--policy smolvla --base PATH --batch-size 2 --steps 500`

对于 SmolVLA，`PATH` 为 `lerobot/smolvla_base` 的本地副本，并包含 SmolVLM2 的 processor 和 tokenizer。在其配置中将 `input_features` 和 `output_features` 设为 `{}`，使尺寸从用户数据中读取。SmolVLA 还接收指令文本，ACT 不接收。
