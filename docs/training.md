# Train a policy

This guide trains a small policy to lift a cup and then tests it on scenes it has never seen. It uses [ACT](https://github.com/tonyzhaozh/act) through [LeRobot](https://github.com/huggingface/lerobot). You need an NVIDIA GPU.

## 1. Install LeRobot

```sh
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
```

```sh
uv pip install 'lerobot[training]==0.7.1' 'torch==2.13.0' \
  'torchvision==0.28.0' 'datasets==4.8.4' 'pyarrow==23.0.1' \
  'pandas==2.3.3' 'dill==0.3.8' 'multiprocess==0.70.16' 'av==15.1.0'
```

From here on, call `.venv/bin/python` directly. `uv run` would remove these packages again. On a machine without a display, set `MUJOCO_GL=egl`, `EGL_PLATFORM=surfaceless` and `EOW_RENDERER=classic`.

## 2. Collect 200 successful lifts

```sh
mkdir -p out
.venv/bin/python scripts/collect_data.py out/lifts --seed 10000 \
  --count 200 --randomize all --fps 30 --camera-width 128 \
  >out/lifts.jsonl
.venv/bin/python scripts/view_data.py out/lifts
```

Each line of `out/lifts.jsonl` is one attempt. Some fail. Continue with new seeds until 200 have succeeded, and keep the failures.

## 3. Export and train

```sh
.venv/bin/python scripts/export_data.py out/lifts --output out/lifts-v3 \
  --success-only --verify --preview out/lifts.png
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

`out/lifts.png` shows sample images from the exported data. Look at it before you spend hours on training. Nothing is uploaded.

## 4. Test on new scenes

The first run uses new seeds from the same range as the training data. The second puts the cup further out than the policy has ever seen it.

```sh
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/in-range \
  --seed 20000 --count 50 --randomize all --record
.venv/bin/python scripts/evaluate_act.py \
  out/act/checkpoints/last/pretrained_model out/lifts-v3 out/outside \
  --seed 30000 --count 50 --randomize all --outer-mm 100 --record
```

`summary.json` gives the success rate with a 95% confidence interval. The evaluator refuses seeds that were used for training. Decide which checkpoint to test before you look at any results, and report every attempt.

The policy receives both camera images, the joint positions and the gripper width. It runs inside the simulator process, not over gRPC. A lift succeeds only if the cup stays up for the last 200 ms.

When a lift fails, the evaluator names the first reason that applies.

| Reason | What happened |
| --- | --- |
| Collision | The arm touched something other than the cup. |
| Never grasped | The two fingers never touched the cup at the same time. |
| Dropped | The cup was not in the gripper at the end. |
| Missed hold | The cup was still held, but too low, tilted or not for long enough. |

## Train another policy

Install LeRobot's extra for the policy, then replace `--steps 5000`.

- Diffusion policy: `--policy diffusion --steps 2000`
- SmolVLA: `--policy smolvla --base PATH --batch-size 2 --steps 500`

For SmolVLA, `PATH` is a local copy of `lerobot/smolvla_base` together with the SmolVLM2 processor and tokenizer. Set `input_features` and `output_features` to `{}` in its config so that the sizes are read from your data. SmolVLA also receives the instruction text. ACT does not.
