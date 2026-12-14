# 训练策略

这篇指南训练一个小策略来拿起杯子，然后在它从没见过的场景里测试它。训练通过 [LeRobot](https://github.com/huggingface/lerobot) 使用 [ACT](https://github.com/tonyzhaozh/act)。你需要一块 NVIDIA GPU。

## 1. 安装 LeRobot {#_1-install-lerobot}

```sh
uv run scripts/fetch_kitchen.py --real
```

```sh
uv pip install 'lerobot[training]==0.7.1' 'torch==2.13.0' \
  'torchvision==0.28.0' 'datasets==4.8.4' 'pyarrow==23.0.1' \
  'pandas==2.3.3' 'dill==0.3.8' 'multiprocess==0.70.16' 'av==15.1.0'
```

从这里开始，直接调用 `.venv/bin/python`，因为 `uv run` 会把这些软件包删掉。在没有显示器的机器上，设置 `MUJOCO_GL=egl`、`EGL_PLATFORM=surfaceless` 和 `EOW_RENDERER=classic`。

## 2. 采集 200 次成功的抬升 {#_2-collect-200-successful-lifts}

```sh
mkdir -p out
.venv/bin/python scripts/collect_data.py out/lifts --seed 10000 \
  --count 200 --randomize all --fps 30 --camera-width 128 \
  >out/lifts.jsonl
.venv/bin/python scripts/view_data.py out/lifts
```

`out/lifts.jsonl` 的每一行是一次尝试，其中有些会失败。换新的种子继续采集，直到有 200 次成功。失败的也要保留。

## 3. 导出并训练 {#_3-export-and-train}

```sh
.venv/bin/python scripts/export_data.py out/lifts --output out/lifts-v3 \
  --success-only --verify --preview out/lifts.png
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

`out/lifts.png` 是导出数据中的示例图像。先看一眼，再花几个小时去训练。整个过程不会上传任何内容。

## 4. 在新场景上测试 {#_4-test-on-new-scenes}

第一次运行使用新的种子，取值范围与训练数据相同。第二次把杯子放到更靠外的位置，超出策略见过的范围。

```sh
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/in-range \
  --seed 20000 --count 50 --randomize all --record
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/outside \
  --seed 30000 --count 50 --randomize all --outer-mm 100 --record
```

`summary.json` 给出成功率和 95% 置信区间。评测脚本会拒绝训练时用过的种子。在看任何结果之前，先决定测试哪一份模型权重，并报告每一次尝试。

策略接收两个相机的图像、关节位置和夹爪宽度。它在仿真器进程内运行，不经过 gRPC。只有杯子在最后 200 ms 内一直保持抬起，才算成功。

抬升失败时，评测脚本会给出第一个符合的原因。

| 原因 | 发生了什么 |
| --- | --- |
| 碰撞 | 机械臂碰到了杯子以外的东西。 |
| 从未抓住 | 两根手指从来没有同时接触杯子。 |
| 掉落 | 结束时杯子不在夹爪里。 |
| 没保持住 | 杯子仍被夹着，但太低、倾斜，或者保持的时间不够。 |

## 训练其他策略 {#train-another-policy}

安装 LeRobot 中该策略对应的 extra，再替换 `--steps 5000`。

- Diffusion policy：`--policy diffusion --steps 2000`
- SmolVLA：`--policy smolvla --base PATH --batch-size 2 --steps 500`

对于 SmolVLA，`PATH` 是 `lerobot/smolvla_base` 的本地副本，其中还要有 SmolVLM2 的 processor 和 tokenizer。在它的配置中，把 `input_features` 和 `output_features` 设为 `{}`，这样就会从你的数据中读取尺寸。SmolVLA 还接收指令文本，ACT 不接收。
