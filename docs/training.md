# Train a policy with LeRobot

Train ACT on [successful Panda lifts](data.md#train-and-evaluate-randomized-lifts) in LeRobot v3. Install [dependencies](data.md#setup). Run from the repository root with fresh output.

```sh
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

The wrapper disables Hub uploads and tracking in `lerobot.scripts.lerobot_train`. `duration.json` includes startup and checkpoint writes.

Install the matching policy extra before replacing `--steps 5000`.

- `--policy diffusion --steps 2000`
- `--policy smolvla --base PATH --batch-size 2 --steps 500`

In the local `lerobot/smolvla_base` config at `PATH`, set `input_features` and `output_features` to `{}` for dimension inference. Preserve weights and processors. Supply the SmolVLM2 processor and tokenizer.

Match robot, normalization statistics, joints, units, rate and camera keys when adapting policies. TIAGo navigation may need public odometry.

## Evaluate a checkpoint

[Test held-out seeds](data.md#train-and-evaluate-randomized-lifts). The saved policy and processors receive both RGB views, joints and gripper width. SmolVLA also receives the instruction. ACT executes 12 of 16 steps before replanning.

The evaluator seeds Torch per episode, ignores base speeds, clips targets and submits joint and 18 N gripper commands via `Hardware.submit/apply` without gRPC. Object poses, checker state, scripts and seeds stay private.

Success requires an upright lift throughout the final 200 ticks at 1 kHz. Final progress alone is insufficient. The [checker](../src/embodiedosworld/episode.py) diagnoses failures in priority order.

1. **Collision** — active contact within 1 mm between a moving link and its environment, excluding the cup and self-contact.
2. **Never grasped** — no simultaneous two-finger contact.
3. **Dropped** — grasp lost by the end, even after momentary contact.
4. **Missed hold** — still grasped. Check height, tilt and hold duration.

## Multi-node SmolVLA

Reserve one GPU per Linux host for one BF16 worker. Install Bash, tmux, GNU coreutils, NVIDIA drivers and CUDA training dependencies. Use identical checkouts at `~/EmbodiedOSWorld`. Copy the same dataset, model and tokenizer locally.

Adapt this silent, untracked `out/train.env` per host. Find the reserved UUID with `nvidia-smi -L`. Add network settings here.

```sh
source .venv/bin/activate
DATASET="$PWD/out/lifts-v3"
BASE="$PWD/out/base"
GPU_UUID=GPU-replace-with-reserved-uuid
```

Put `sshb HOST COMMAND` on the controller’s PATH. It must run Bash from the remote home directory and forward stdout and exit status. Choose distinct hosts in rank order, a free port and fresh run name. All ranks must reach rank zero by name or `MASTER_ADDR`. Divide the batch evenly.

```sh
NODES=host1,host2 MASTER_PORT=29500 STEPS=20000 GLOBAL_BATCH=64 bash scripts/spark/train.sh lift-01
```

The [launcher](../scripts/spark/train.sh) compares dataset/model hashes and rechecks GPU availability. Check each host’s `out/runs/lift-01/` for `train.log` and `done` or `failed`. Rank zero writes `model/checkpoints/`. Inspect existing tmux sessions before retrying a partial launch.

See [measured SmolVLA throughput](data-measurements.md#measured-scaling).
