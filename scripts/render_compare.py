"""Assemble lossless before/live/reference strips from render_check outputs."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def read(path):
    return json.loads(path.read_text())


def row(images, labels):
    w, h = images[0].size
    assert all(im.size == (w, h) for im in images)
    gap, header = 6, 58 if w > 800 else 42
    sheet = Image.new("RGB", ((w+gap)*len(labels)-gap, h+header), "#172228")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=header//2)
    for i, (im, label) in enumerate(zip(images, labels)):
        x = i*(w+gap)
        sheet.paste(im, (x, header))
        draw.text((x+14, header//2), label, fill="#f7faf8", anchor="lm", font=font)
    return sheet


def compare(root):
    before, after = (root/k/"tiago" for k in ("before", "after"))
    poses = read(before/"cameras.json")
    assert poses == read(after/"cameras.json")
    for view in ("room", "robot", "table", "head_camera"):
        images = [Image.open(path/f"{view}.png") for path in (before, after, root/"cycles")]
        assert list(images[0].size) == poses[view]["size"]
        row(images, ["Before", "Filament", "Cycles"]).save(root/f"{view}.png")
    sensors = []
    for current in sorted((root/"after").glob("*/timings.json")):
        robot = current.parent.name
        previous = root/"before"/robot
        assert read(previous/"cameras.json") == read(current.parent/"cameras.json")
        old, new = read(previous/"timings.json"), read(current)
        assert new["baked"]
        for camera, times in new.items():
            if isinstance(times, dict):
                assert times["depth_sha256"] == old[camera]["depth_sha256"]
        images = [Image.open(current.parent/f"{cam}.png") for cam in ("external", "wrist")]
        sensors.append(row(images, [f"{robot}   /   external", f"{robot}   /   wrist"]))
    sheet = Image.new("RGB", (sensors[0].width, sum(r.height for r in sensors)))
    for i, strip in enumerate(sensors):
        sheet.paste(strip, (0, i*strip.height))
    sheet.save(root/"cameras.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
