"""Rebuild both formats with Matplotlib and IBM Plex Sans Regular + SemiBold."""
import json
from pathlib import Path
import statistics

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parent
mpl.rcParams.update({"svg.fonttype": "path", "svg.hashsalt": "panda-cpu"})
fig = Figure(figsize=(12, 3.55))
ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 1200), ylim=(355, 0))
ax.set_axis_off()
ink, muted, teal, blue = "#122b43", "#435b70", "#007462", "#44729a"


def label(x, y, text, size, bold=False, color=ink):
    font = font_manager.FontProperties(family="IBM Plex Sans", size=size,
                                       weight="semibold" if bold else "regular")
    font_manager.findfont(font, fallback_to_default=False)
    ax.text(x, y, text, fontproperties=font, va="center", color=color)


label(28, 35, "Panda manipulation on one Spark CPU core", 19, True)
label(28, 85, "Scene", 13, True)
label(302, 85, "Physics steps/s   ↑ faster", 13, True)
label(756, 85, "720p RGB-D pair   ↓ faster", 13, True)
cases = [("eow", "EmbodiedOSWorld"), ("robosuite", "robosuite Lift"),
         ("playground", "Playground PickCube")]
data = [json.loads((ROOT / "results" / (name + ".json")).read_text()) for name, _ in cases]
for i, ((name, title), row) in enumerate(zip(cases, data)):
    y = 133 + i * 55
    color = teal if i == 0 else blue
    label(28, y, title, 13, True, color)
    for x, key, samples, scale, fmt in [(302, "physics", "rates", 150000, "{:,.0f}"),
                                        (756, "rgbd", "ms", 500, "{:.1f} ms")]:
        value = statistics.median(row[key][samples])
        assert value == row[key]["median"] and 0 < value <= scale
        length = 304 * value / scale
        ax.add_patch(Rectangle((x, y - 10), length, 20, color=color, linewidth=0))
        label(x + length + 11, y, fmt.format(value), 12.5, True)
ax.plot([28, 1172], [278, 278], color="#cfdae1", lw=1)
label(28, 303, "Medians  ·  Native MuJoCo stepping and separate OSMesa readbacks at 1280 × 720.", 12, color=muted)
label(28, 330, "Scene geometry, timesteps and MuJoCo versions differ. These timings exclude control and scoring.", 12, color=muted)
for ext in ["svg", "png"]:
    fig.savefig(ROOT.parents[1] / "docs" / "media" / ("comparison." + ext),
                dpi=180, metadata={"Date": None} if ext == "svg" else {})
