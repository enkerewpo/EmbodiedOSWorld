"""Photograph the live TIAGo scenes and optionally film the checked delivery."""
import argparse
import json
import os
from pathlib import Path
import time

import imageio_ffmpeg
from PIL import Image

from embodiedosworld import SCENES
from embodiedosworld.sdk import Simulation
from scripts.bench_modeled import wait_for_window
from scripts.check_scenes import run


def crossing(sim, draw, output):
    # 50 simulation ticks per frame at 25 fps gives 1.25x playback.
    video = imageio_ffmpeg.write_frames(
        str(output/"crossing.mp4"), (1280, 720), fps=25, codec="libx264",
        bitrate="1850k", macro_block_size=1, ffmpeg_log_level="error",
        output_params=["-maxrate", "2150k", "-bufsize", "3000k", "-movflags", "+faststart"])
    video.send(None)

    def sample(tick):
        if tick % 50 or tick >= 24000:
            return
        camera = "departure" if tick < 8500 else "delivery"
        video.send(draw(camera).tobytes())

    try:
        verdict = run(sim, "connected", sample=sample)
    finally:
        video.close()
    (output/"crossing.json").write_text(json.dumps(verdict, indent=2))
    if not verdict["success"] or (output/"crossing.mp4").stat().st_size > 6000000:
        raise RuntimeError("Check delivery verdict and clip size")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scene", choices=SCENES, required=True)
    parser.add_argument("--uuid", required=True)
    parser.add_argument("--clip", action="store_true")
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    if args.clip and args.scene != "connected":
        parser.error("Film the connected scene")
    os.environ.update(CUDA_VISIBLE_DEVICES=args.uuid, EOW_AUTO_BAKE="0",
                      VK_ICD_FILENAMES="/usr/share/vulkan/icd.d/nvidia_icd.json")
    from embodiedosworld.rendering.filament import Filament

    args.output.mkdir(exist_ok=True, parents=True)
    deadline = time.monotonic()+600
    with Simulation("tiago", scene=args.scene) as sim:
        if not args.clip and args.scene != "connected":
            sim.step(250)
        size = (1280, 720) if args.clip else (768, 432) if args.preview else (1920, 1080)
        wait_for_window(args.uuid, deadline)
        renderer = Filament(sim.model, sim.data, *size)
        if not renderer.baked:
            raise RuntimeError("Bake the scene before capture")
        frames = 0

        def draw(name):
            nonlocal frames
            if frames % 10 == 0:
                wait_for_window(args.uuid, deadline)
            frames += 1
            return renderer.render(sim.data, name,
                                   before_retry=lambda: wait_for_window(args.uuid, deadline))

        if args.clip:
            crossing(sim, draw, args.output)
        else:
            def photo(name):
                draw(name)
                image = Image.fromarray(draw(name))
                image.save(args.output/f"{args.scene}-{name}.jpg", quality=89, optimize=True)

            def views():
                for name in ("observer", "head_camera", "wrist", "study", "hall"):
                    if name in (sim.model.cam(i).name for i in range(sim.model.ncam)):
                        photo(name)

            if args.scene == "connected":
                def sample(tick):
                    if tick == 0:
                        views()
                    if tick == 9250:
                        photo("approach")
                        photo("threshold")
                    if tick == 14850:
                        photo("delivery")
                    if tick == 10500:
                        photo("garden")

                if not run(sim, "connected", sample=sample)["success"]:
                    raise RuntimeError("Delivery failed during photography")
            else:
                views()


if __name__ == "__main__":
    main()
