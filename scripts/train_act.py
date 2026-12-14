"""Run the official LeRobot trainer for two-camera Panda lifts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--steps", type=int, default=500)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--policy", choices=("act", "diffusion", "smolvla"), default="act")
    parser.add_argument("--base", type=Path, help="Local SmolVLA pretrained model and processors")
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()
    if args.policy == "smolvla" and not args.base:
        parser.error("SmolVLA requires --base")
    if args.output.exists() or args.steps < 1:
        parser.error("Use a new run directory and a positive step count")
    act = [
        "--policy.type=act", "--policy.pretrained_backbone_weights=null",
        "--policy.dim_model=128", "--policy.dim_feedforward=512", "--policy.n_encoder_layers=2",
        "--policy.use_vae=false", "--policy.chunk_size=16", "--policy.n_action_steps=12",
        "--policy.optimizer_lr=0.0003", "--policy.optimizer_lr_backbone=0.00005",
        "--policy.dropout=0.0",
    ]
    diffusion = [
        "--policy.type=diffusion", "--policy.pretrained_backbone_weights=null",
        "--policy.horizon=16", "--policy.n_action_steps=8", "--policy.down_dims=[64,128,256]",
        "--policy.use_separate_rgb_encoder_per_camera=false", "--policy.use_group_norm=true",
        "--policy.noise_scheduler_type=DDIM", "--policy.num_inference_steps=10",
        "--policy.scheduler_warmup_steps=100",
    ]
    smolvla = [
        f"--policy.path={args.base}", "--policy.input_features={}", "--policy.load_vlm_weights=false",
        "--policy.n_action_steps=12", "--policy.scheduler_warmup_steps=25",
    ]
    settings = {"act": act, "diffusion": diffusion, "smolvla": smolvla}
    command = [
        sys.executable, "-m", "lerobot.scripts.lerobot_train",
        "--dataset.repo_id=local/embodiedosworld", f"--dataset.root={args.dataset}",
        "--dataset.video_backend=pyav", *settings[args.policy], "--policy.push_to_hub=false",
        f"--policy.device={args.device}", f"--batch_size={args.batch_size}", f"--num_workers={args.workers}",
        "--log_freq=25", f"--steps={args.steps}", f"--save_freq={args.steps}",
        f"--output_dir={args.output}", "--seed=42", "--trackio.enable=false",
    ]
    start = time.perf_counter()
    subprocess.run(command, check=True)
    elapsed = time.perf_counter() - start
    metrics = dict(wall_seconds=elapsed, steps=args.steps, device=args.device, command=command)
    (args.output / "duration.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics))


if __name__ == "__main__":
    main()
