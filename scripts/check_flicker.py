"""Decode every frame and inspect the largest within-shot changes."""
import argparse
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw


def inspect(path, out, cuts):
    out.mkdir(parents=True, exist_ok=True)
    frames = imageio_ffmpeg.read_frames(str(path), pix_fmt="gray", bits_per_pixel=8)
    meta = next(frames)
    rows = []
    last = None
    for i, raw in enumerate(frames):
        y = np.frombuffer(raw, np.uint8).reshape(meta["size"][::-1]).astype(np.int16)
        diff = np.abs(y-last) if last is not None else np.zeros_like(y)
        # Stationary corner patches exclude most of the robot trajectory.
        h, w = y.shape
        corners = diff.reshape(5, h//5, 5, w//5)[::4, :, ::4, :]
        dark_rows = np.flatnonzero(y.mean(axis=1) > 3)
        prefix = int(dark_rows[0]) if len(dark_rows) else h
        rows.append((i, i/meta["fps"], i in cuts, y.mean(), diff.mean(),
                     (diff > 16).mean(), corners.mean(), (corners > 16).mean(), prefix))
        last = y
    data = np.array(rows)
    np.savetxt(out/"frames.csv", data, fmt="%.7g", delimiter=",", comments="",
               header="frame,seconds,cut,luma,mad,fraction_gt16,corner_mad,corner_fraction_gt16,black_prefix_rows")
    print("Frames with black scanlines", [(int(i), int(n)) for i, n in data[:, [0, -1]] if n])
    chosen = []
    for col in (4, 6, 3):
        metric = data[:, col] if col != 3 else abs(np.diff(data[:, col], prepend=data[0, col]))
        order = [i for i in np.argsort(-metric) if i not in cuts]
        print(len(rows), {4: "MAD", 6: "corner MAD", 3: "absolute luma change"}[col], "p50/p95/max", np.percentile(metric[order], [50, 95, 100]),
              "worst", list(map(int, order[:5])))
        for i in order:
            if 0 < i < len(rows)-1 and all(abs(i-k) > 4 for k in chosen):
                chosen.append(int(i))
                break
    frames = imageio_ffmpeg.read_frames(str(path))
    next(frames)
    sheet = Image.new("RGB", (3*416, len(chosen)*234))
    for i, raw in enumerate(frames):
        for j, k in enumerate(chosen):
            if abs(i-k) <= 1:
                frame = Image.frombytes("RGB", meta["size"], raw).resize((416, 234))
                ImageDraw.Draw(frame).text((8, 8), str(i), fill="white", stroke_width=2, stroke_fill="black")
                sheet.paste(frame, ((i-k+1)*416, j*234))
    sheet.save(out/"consecutive.jpg", quality=94)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cuts", type=int, nargs="*", default=[])
    args = parser.parse_args()
    inspect(args.clip, args.output, args.cuts)
