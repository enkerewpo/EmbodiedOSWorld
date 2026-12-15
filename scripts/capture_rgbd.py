"""Capture fixed-tick RGB-D observations for renderer qualification."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess

from embodiedosworld.episodes.record import integration
from embodiedosworld.simulation import Simulation
from embodiedosworld.validation.rgbd import save_observation

import mujoco as mj
import numpy as np


def _checkout_revision():
    root = Path(__file__).resolve().parents[1]
    try:
        rev = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
        changed = subprocess.check_output(
            ["git", "status", "--porcelain", "--", "src", "scripts/capture_rgbd.py", "uv.lock"],
            cwd=root, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return f"{rev}-dirty" if changed else rev


def _compiled_model_hash(model):
    buf = np.empty(mj.mj_sizeModel(model), dtype=np.uint8)
    mj.mj_saveModel(model, None, buf)
    return sha256(buf).hexdigest()


def capture(output, robot, scene, ticks, revision):
    options = ({"kitchen": "modeled"} if scene == "modeled-kitchen" else
               {"scene": scene} if scene != "tabletop" else {})
    output.mkdir(parents=True, exist_ok=False)
    records = []
    with Simulation(robot, **options) as sim:
        scene_sha256 = _compiled_model_hash(sim.model)
        cameras = [sim.camera]
        secondary = sim.wrist or sim.cameras.get("head")
        if secondary is not None:
            cameras.append(secondary)
        at = 0
        for tick in ticks:
            if tick > at:
                sim.step(tick-at)
            at = tick
            # Canonical little-endian float64 integration vector. Reject rather
            # than treating different physics states as a renderer difference.
            state = integration(sim).astype("<f8", copy=False)
            state_sha256 = sha256(state.tobytes()).hexdigest()
            for camera in cameras:
                picture = camera.capture()
                profile = camera.render_profile()
                # A path is not an identity. Record content provenance above and
                # use a portable fixture label for matching reports.
                scene_id = f"{robot}/{Path(scene).name}"
                target = output/f"{tick:08d}-{camera.name}.npz"
                save_observation(
                    target, rgb=picture.rgb, depth_m=picture.depth,
                    intrinsics=camera.K, world_from_camera=camera.T_world_camera,
                    scene_id=scene_id, scene_sha256=scene_sha256, state_sha256=state_sha256,
                    camera_id=camera.name,
                    provenance={"renderer": profile["rgb"],
                                "render_profile": str(profile.get("profile") or profile.get("quality", "classic")),
                                "effective_profile": json.dumps(profile, sort_keys=True),
                                "mujoco_version": mj.__version__, "revision": revision,
                                "platform": f"{platform.system()} {platform.machine()}"})
                records.append(dict(tick=tick, camera=camera.name, file=target.name))
    (output/"index.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory")
    parser.add_argument("--robot", default="panda")
    parser.add_argument("--scene", default="tabletop",
                        help="tabletop, modeled-kitchen, a named scene or a scene JSON file")
    parser.add_argument("--ticks", type=int, nargs="+", default=[0, 200, 400])
    parser.add_argument("--revision", help="override source revision label for a packaged install")
    args = parser.parse_args()
    if args.ticks != sorted(set(args.ticks)) or args.ticks[0] < 0:
        parser.error("--ticks must be nonnegative and strictly increasing")
    records = capture(args.output, args.robot, args.scene, args.ticks, args.revision or _checkout_revision())
    print(json.dumps({"observations": len(records), "index": str(args.output/"index.json")}))


if __name__ == "__main__":
    main()
