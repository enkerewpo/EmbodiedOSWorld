"""RGB-aligned depth products derived only from a single calibrated observation."""
import numpy as np
from PIL import Image, ImageDraw

# Sequential dark blue to yellow. Black is reserved for missing returns.
COLORS = np.array([[33, 28, 88], [44, 83, 153], [31, 145, 152],
                   [111, 202, 104], [255, 237, 96]])
STOPS = np.linspace(0, 255, len(COLORS))
LUT = np.stack([np.interp(np.arange(256), STOPS, c) for c in COLORS.T], axis=1).astype('uint8')


def preview(mm):
    """Inverse depth with a legend below the original image, never over its pixels."""
    height, width = mm.shape
    valid = mm > 0
    lo = int(mm[valid].min()) if valid.any() else 1
    hi = max(lo + 4, int(mm.max()))
    # More contrast near the camera, while retaining the full measured range.
    span = 1/lo - 1/hi
    ratio = (1/np.maximum(mm.astype(float), lo) - 1/hi) / span
    index = np.rint(255 * ratio).clip(0, 255).astype('uint8')
    rgb = LUT[index]
    rgb[~valid] = 0
    canvas = Image.new("RGB", (width, height + 52), "#10131b")
    canvas.paste(Image.fromarray(rgb))
    length = width - 80
    bar = LUT[np.linspace(255, 0, length + 1).round().astype(int)]
    canvas.paste(Image.fromarray(np.tile(bar, (14, 1, 1))), (40, height + 6))
    draw = ImageDraw.Draw(canvas)
    for i in range(5):
        x = 40 + round(length*i/4)
        draw.line((x, height+20, x, height+25), fill="white")
        label = f"{.001/(1/lo - span*i/4):.3f} m"
        draw.text((x-draw.textlength(label)/2, height+28), label, fill="white")
    return np.asarray(canvas), [lo/1000, hi/1000]


class Frame:
    def __init__(self, cam, depth, tick, base, far):
        self.tick, self.base = tick, base
        self.K, self.T = cam.K.copy(), cam.T_base_camera.copy()
        valid = np.isfinite(depth) & (depth > 0) & (depth < far*(1-1e-5)) & (depth <= 65.535)
        self.mm = np.rint(np.where(valid, depth, 0)*1000).astype('uint16')

    def point(self, frame_tick, u, v):
        if frame_tick != self.tick:
            raise ValueError("Frame replaced")
        z = int(self.mm[v, u])/1000
        result = dict(frame_tick=self.tick, u=u, v=v, frame=self.base,
                      depth_m=None, xyz_m=None)
        if z:
            p = np.linalg.solve(self.K, [u, v, 1]) * z
            result.update(depth_m=z, xyz_m=(self.T[:3, :3] @ p + self.T[:3, 3]).tolist())
        return result
