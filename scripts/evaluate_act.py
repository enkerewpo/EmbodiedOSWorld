"""Roll out a LeRobot Panda lift policy using only public device messages."""
import argparse
from collections import Counter
from contextlib import ExitStack
from math import sqrt
from statistics import NormalDist
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image
import torch

import check_tasks as refs
from collect_data import instructions, setup
from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.scenes import randomization
from embodiedosworld.episodes.collection import Collection, sample_tick
from embodiedosworld.episodes.episode import Checker, modeled_episode, scene_options
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.simulation import Simulation


class Controller:
    """The policy receives only a public profile and SensorFrame messages."""

    def __init__(self, checkpoint, device=None):
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import get_policy_class, make_pre_post_processors

        config = PreTrainedConfig.from_pretrained(checkpoint)
        if device:
            config.device = device
        self.policy = get_policy_class(config.type).from_pretrained(checkpoint, config=config)
        self.policy.eval()
        self.pre, self.post = make_pre_post_processors(
            config, pretrained_path=checkpoint,
            preprocessor_overrides={"device_processor": {"device": config.device}})

    @torch.inference_mode()
    def commands(self, profile, sensors, end):
        observation = {"observation.state": torch.tensor([*sensors.position_rad, sensors.width_m])}
        if self.policy.config.type == "smolvla":
            observation["task"] = "Lift the orange cup and hold it upright."
        for image in sensors.images:
            if not image.valid:
                raise ValueError("Lift evaluation expects both cameras")
            c = image.calibration
            key = f"observation.images.{c.name}"
            _, h, w = self.policy.config.image_features[key].shape
            rgb = Image.frombytes("RGB", (c.width, c.height), image.rgb8)
            rgb = rgb.resize((w, h), Image.Resampling.BILINEAR)
            observation[key] = torch.from_numpy(np.array(rgb)).permute(2, 0, 1).float() / 255
        actions = self.post(self.policy.select_action(self.pre(observation)))
        action = actions.cpu().numpy().reshape(-1)
        n = len(profile.joints)
        if action.shape != (n+3,) or not np.isfinite(action).all():
            raise ValueError("Invalid policy output")
        lower = [joint.lower_rad for joint in profile.joints]
        upper = [joint.upper_rad for joint in profile.joints]
        q = np.clip(action[:n], lower, upper)
        width = np.clip(float(action[n]), 0., profile.max_width_m)
        tick = sensors.capture_tick
        yield pb.Command(id=f"arm-{tick}", target_tick=tick, expiry_tick=end,
                         joints=pb.JointTarget(position_rad=q, speed_rad_s=profile.max_joint_speed_rad_s))
        yield pb.Command(id=f"grip-{tick}", target_tick=tick, expiry_tick=end,
                         gripper=pb.Gripper(width_m=width, force_n=18))


def wilson(successes, attempts):
    z = NormalDist().inv_cdf(.975)
    p = successes / attempts
    center = p + z*z/(2*attempts)
    radius = z * sqrt((p*(1-p) + z*z/(4*attempts)) / attempts)
    return [max(0., (center-radius)/(1+z*z/attempts)),
            min(1., (center+radius)/(1+z*z/attempts))]


def rollout(controller, seed, jitter_mm, fps, record=None, privileged=False,
            options=None, camera_width=None, modeled=False):
    case = refs.Case("lift_cup", "panda")
    cfg = refs.episode(case)
    if modeled:
        cfg = modeled_episode(cfg)
    hz = cfg["physics_hz"]
    # Allow requests on every tick for fractional strides, sample only at scheduled times.
    period = hz // fps if hz % fps == 0 else 1
    domain = randomization.sample(seed, **(options or {}))
    torch.manual_seed(seed)
    cfg.update(seed=seed, camera_ticks=period, decision_ticks=period)
    instructions(case, cfg)
    controller.policy.reset()
    with Simulation("panda", **scene_options(cfg), domain=domain,
                    camera_width=camera_width) as sim, ExitStack() as stack:
        setup(sim, case, cfg, jitter_mm)
        checker = Checker(sim, cfg, refs.EPISODES)
        hw = Hardware(sim, cfg, "lockstep")
        recorder = None
        if record is not None:
            recorder = stack.enter_context(Collection(
                record / str(seed), hw, checker, fps, "policy", privileged, case.name))
        history = []
        for tick in range(cfg["end_tick"] + 1):
            for event in cfg["events"]:
                if event["tick"] == tick:
                    checker.event(event)
                    checker.ack(event["seq"], tick)
            checker.sample(tick)
            if tick == cfg["end_tick"]:
                break
            if tick == sample_tick(len(history), hz, fps):
                sensors = hw.sensors(tick, [])
                if recorder:
                    recorder.frame = sensors
                commands = list(controller.commands(hw.hello.profile, sensors, cfg["end_tick"]))
                for cmd in commands:
                    hw.submit(cmd, tick, [])
                history.append(dict(tick=tick, q=list(sensors.position_rad), width=sensors.width_m,
                                    target=list(commands[0].joints.position_rad),
                                    opening=commands[1].gripper.width_m))
            hw.apply(tick)
            sim.step()
        if sim.data.warning.number.any():
            raise RuntimeError("Simulation warning")
        applied = sum(r.state == "applied" for r in hw.receipts)
        if applied != 2 * len(history):
            raise RuntimeError("A public command did not reach the device")
        verdict = checker.verdict()
        if recorder:
            recorder.finish(verdict)
        return dict(seed=seed, offset_m=cfg.get("object_offset_m"), applied=applied,
                    domain=domain, verdict=verdict, decisions=history)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=2000)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--device", help="Override the saved inference device, for example cpu")
    parser.add_argument("--jitter-mm", type=float)
    randomization.arguments(parser)
    parser.add_argument("--record", action="store_true", help="Save viewable policy episodes")
    parser.add_argument("--privileged", action="store_true", help="Also record poses and masks")
    args = parser.parse_args()
    train = [json.loads(p.read_text(encoding="utf-8")) for p in (args.dataset / "originals").glob("*/metadata.json")]
    seeds = range(args.seed, args.seed + args.count)
    if not train or any(r["robot"] != "panda" or r["task"] != "lift_cup" for r in train):
        parser.error("Expected a Panda lift_cup export including originals")
    if args.count < 1 or args.seed < 0 or set(seeds).intersection(r["seed"] for r in train):
        parser.error("Provide a positive count and seeds disjoint from training")
    if args.jitter_mm is None:
        args.jitter_mm = 0 if args.randomize else 2
    if any(r["config"].get("domain") for r in train) and not args.randomize:
        parser.error("Specify --randomize for a randomized dataset")
    settings = {(r["fps"], r["config"].get("camera_width"), r["config"].get("kitchen", True))
                for r in train}
    if len(settings) != 1:
        parser.error("Training recordings must share frame rate, camera width and kitchen")
    fps, camera_width, kitchen = settings.pop()
    controller = Controller(args.checkpoint, args.device)
    args.output.mkdir(parents=True, exist_ok=False)
    passed = 0
    failures = Counter(dict.fromkeys(("never grasped", "dropped", "missed hold", "collision"), 0))
    for seed in seeds:
        record = args.output / "recordings" if args.record or args.privileged else None
        result = rollout(controller, seed, args.jitter_mm, fps, record, args.privileged,
                         randomization.options(args), camera_width, kitchen == "modeled")
        if not result["verdict"]["success"]:
            failures[result["verdict"]["failure_category"]] += 1
        (args.output / f"{seed}.json").write_text(json.dumps(result, allow_nan=False) + "\n", encoding="utf-8")
        passed += int(result["verdict"]["success"])
        print(seed, result["verdict"]["success"], flush=True)
    digest = sha256((args.checkpoint / "model.safetensors").read_bytes()).hexdigest()
    summary = dict(model_sha256=digest, task="lift_cup", robot="panda", fps=fps,
                   policy=controller.policy.config.type, randomization=randomization.options(args),
                   failures=failures, wilson95=wilson(passed, len(seeds)),
                   jitter_mm=args.jitter_mm, train_seeds=sorted(r["seed"] for r in train),
                   seeds=list(seeds), successes=passed, attempts=len(seeds), rate=passed/len(seeds))
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
