#!/usr/bin/env bash
# Run from the repository root on a reserved Linux node.
set -euo pipefail
mode=$1 job=$2
run=out/runs/$job
source out/train.env
: "${DATASET:?}" "${BASE:?}" "${GPU_UUID:?}"
export CUDA_VISIBLE_DEVICES="$GPU_UUID"
check_device() {
    local pids
    pids=$(nvidia-smi -i "$GPU_UUID" --query-compute-apps=pid --format=csv,noheader)
    if [[ -n $pids ]]; then
        echo "Reserved GPU is busy" >&2
        return 1
    fi
}
case "$mode" in
    check)
        test ! -e "$run"
        command -v tmux >/dev/null
        test -f "$DATASET/meta/info.json"
        test -f "$BASE/model.safetensors"
        check_device
        # Paths relative to each input allow different mount points.
        for dir in "$DATASET" "$BASE"; do
            (cd "$dir" && find -L . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum)
        done | sha256sum | cut -d' ' -f1
        exit 0 ;;
    start)
        check_device
        mkdir -p out/runs
        mkdir "$run"
        shift
        tmux new-session -d -s "train-$job" "bash scripts/spark/worker.sh run $* >$run/train.log 2>&1 && touch $run/done || touch $run/failed"
        exit 0 ;;
    run) check_device ;;
    *) exit 2 ;;
esac
world=$3 rank=$4 master=$5 port=$6 batch=$7 steps=$8
exec python -m torch.distributed.run --nnodes="$world" --node-rank="$rank" --nproc-per-node=1 \
    --master-addr="$master" --master-port="$port" --max-restarts=0 -m lerobot.scripts.lerobot_train \
    --dataset.repo_id=local/embodiedosworld --dataset.root="$DATASET" --dataset.video_backend=pyav \
    --policy.device=cuda --policy.push_to_hub=false --trackio.enable=false --seed=42 \
    --policy.path="$BASE" --policy.input_features='{}' --policy.load_vlm_weights=false \
    --steps="$steps" --batch_size="$batch" --output_dir="$run/model" \
    --parallelism.dp_replicate="$world" --accelerator.mixed_precision=bf16 \
    --num_workers=8 --persistent_workers=true --log_freq=20 --save_freq=5000
