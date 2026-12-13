# Train a policy with LeRobot

Start with a [LeRobot v3 export](data.md#train-and-evaluate-randomized-lifts)
of successful Panda lifts. Install the training dependencies in the
[data guide](data.md#setup). Run the trainer from the repository root with
a new output directory.

```sh
.venv/bin/python scripts/train_act.py out/lifts-v3 out/act --steps 5000
```

The wrapper defaults to ACT. Use `--policy diffusion` or
`--policy smolvla --base PATH` with the matching LeRobot extra. For SmolVLA,
`PATH` points to a local pretrained model with processors and empty input
and output feature maps, so LeRobot can infer the dataset dimensions.
See the [rollout example](data.md#train-and-evaluate-randomized-lifts) to
evaluate a saved checkpoint with disjoint seeds.

## Multi-node SmolVLA

The [launcher](../scripts/spark/train.sh) runs one BF16 worker per Linux
host with PyTorch distributed training. Reserve one GPU per host. Prepare
the same checkout at `~/EmbodiedOSWorld` on each host with Bash, tmux,
GNU coreutils, NVIDIA drivers, a CUDA-enabled training environment and the
SmolVLA dependencies. Give each host local copies of the same dataset,
base model and tokenizer. Use separate output directories on local disks.

Create an untracked `out/train.env` in each checkout. Adjust the activation
command, paths and GPU UUID for that host. Find the reserved UUID with
`nvidia-smi -L`. Keep this file silent and set any site-specific network
variables here.

```sh
source .venv/bin/activate
DATASET="$PWD/out/lifts-v3"
BASE="$PWD/out/base"
GPU_UUID=GPU-replace-with-reserved-uuid
```

From the controller, provide an `sshb HOST COMMAND` executable on PATH
that runs a Bash command in the remote home directory, returns its exit
status and forwards stdout unchanged. Replace `host1,host2` with distinct
host names in rank order. The first host must be reachable from every
rank, or set `MASTER_ADDR` to its reachable address. Choose a free
`MASTER_PORT` and a new run name.

```sh
NODES=host1,host2 MASTER_PORT=29500 STEPS=20000 GLOBAL_BATCH=64 bash scripts/spark/train.sh lift-01
```

The global batch must divide evenly across hosts. The launcher checks for
active compute processes and compares hashes of the dataset and base
files before starting tmux sessions. It checks the GPU again at launch.
These checks cannot reserve a device. Inspect `out/runs/lift-01/train.log`
and the `done` or `failed` marker on each host. Rank zero saves checkpoints
under `out/runs/lift-01/model/checkpoints/`. If a host fails during launch,
check the sessions already started before retrying.

## Measured scaling

On NVIDIA DGX Spark (GB10, aarch64), one BF16 SmolVLA worker per host
trained on 200 demonstrations with cached vision features. At global batch
64, [updates 21–100](../scripts/compare/results/timing.json) averaged
1.09025 s on one host, 0.54375 s on two and 0.2815 s on four, or **3.87×**
the single-host update rate. Each mean covers four 20-update windows.
One and two hosts stopped at update 100. The four-host run completed
20,000 updates in [5,917 seconds](../scripts/compare/results/seconds)
including startup and checkpoint writes. Cache preparation and evaluation
were separate. The short-window ratio measures training throughput and
does not predict rollout success or the duration of an uncached run.
