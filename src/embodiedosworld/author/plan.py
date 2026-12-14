"""Draws a scene from above."""
import re

import mujoco as mj
import numpy as np

from ..scenes import files
from .problems import outer_points

UPSTAIRS = 2.2  # meters above the ground


def _outlines(sim):
    """Footprint of everything that stands in the room and is not in the scene file."""
    from scipy.spatial import ConvexHull
    m, d = sim.model, sim.data
    floor = m.geom("floor").pos[2]
    root = m.body_rootid[m.geom_bodyid]
    skip = sim.standing | {m.body(m.body_rootid[m.body(sim.robot.base).id]).name}
    for i in range(m.ngeom):
        body, name = m.body(root[i]).name, m.geom(i).name
        if m.body_dofnum[root[i]] == 6 or body in skip or name in ("table", "floor", "bench"):
            continue
        if m.geom_type[i] not in (mj.mjtGeom.mjGEOM_MESH, mj.mjtGeom.mjGEOM_BOX):
            continue
        points = outer_points(m, d, i)
        if points[:, 2].max() < floor+.08 or points[:, 2].min() > floor+1.8 or np.ptp(points[:, :2], axis=0).min() < .004:
            continue
        label = re.sub(r"_\d+$", "", name.split(":")[1]) if name.startswith("haven:") else ""
        yield points[ConvexHull(points[:, :2]).vertices, :2], label.replace("_", " ")


def plan(scene, sim, path):
    """A labeled floor plan of the ground floor, because a single camera hides things."""
    from PIL import Image, ImageDraw

    surfaces = files.surfaces_of(scene, station(sim))
    if "ground" in scene:
        corners = [(0, 0)]
        for entry in scene.get("blocks", []):
            x, y, _, yaw = files.pose(entry, surfaces)
            w, d, _ = files.make(entry).size
            c, s = np.cos(yaw), np.sin(yaw)
            corners += [(x+c*u-s*v, y+s*u+c*v) for u in (-w/2, w/2) for v in (-d/2, d/2)]
        low, high = np.min(corners, axis=0)-1, np.max(corners, axis=0)+1
        room = dict(x=[low[0], high[0]], y=[low[1], high[1]])
    else:
        room = scene.get("room") or dict(x=[-3.5, 3.5], y=[-3.5, 6.6 if scene["base"] != "kitchen" else 1.8])
    (x0, x1), (y0, y1) = room["x"], room["y"]
    scale = 1000/max(x1-x0, y1-y0)
    image = Image.new("RGB", (round((x1-x0)*scale)+80, round((y1-y0)*scale)+80), "white")
    pen = ImageDraw.Draw(image)

    def at(x, y):
        return 40+(x-x0)*scale, 40+(y1-y)*scale

    def patch(x, y, yaw, w, d, fill, label):
        c, s = np.cos(yaw), np.sin(yaw)
        pen.polygon([at(x+c*u-s*v, y+s*u+c*v) for u, v in
                     ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))], fill=fill, outline="#333333")
        front = at(x+s*d/2, y-c*d/2)
        pen.ellipse([front[0]-4, front[1]-4, front[0]+4, front[1]+4], fill="#333333")
        pen.text(at(x, y), label, anchor="mm", fill="black", font_size=15)

    pen.rectangle([*at(x0, y1), *at(x1, y0)], outline="black", width=4)
    every = 5 if max(x1-x0, y1-y0) > 20 else 1
    for i in range(every*int(np.ceil(x0/every)), int(x1)+1, every):
        pen.line([*at(i, y0), *at(i, y1)], fill="#dddddd")
        pen.text((at(i, y0)[0], at(i, y0)[1]+8), f"x={i}", anchor="mt", fill="#666666", font_size=15)
    for i in range(every*int(np.ceil(y0/every)), int(y1)+1, every):
        pen.line([*at(x0, i), *at(x1, i)], fill="#dddddd")
        pen.text((4, at(x0, i)[1]), f"y={i}", anchor="lm", fill="#666666", font_size=15)
    if "base" in scene:
        for points, label in _outlines(sim):
            spots = [at(*p) for p in points]
            pen.polygon(spots, fill="#d9d9d9", outline="#aaaaaa")
            if label and not label.endswith((" pot", " legs", " pillow")):
                label = re.sub(r" \d\d( leaves)?$", "", label)
                pen.text(np.mean(spots, axis=0).tolist(), label, anchor="mm", fill="#555555", font_size=12)
    made = [(files.block_name(scene, i), files.make(entry), *files.pose(entry, surfaces), "on" in entry)
            for i, entry in enumerate(scene.get("blocks", []))]
    made = [row for row in made if row[4] < UPSTAIRS]
    for name, block, x, y, _, yaw, _ in sorted(made, key=lambda row: (not row[1].flat, row[-1])):
        if not block.loose:
            patch(x, y, yaw, *block.size[:2], "#eeeeee" if block.flat else "#d5e2ec", name)
    if "table.n.02_1" in surfaces:
        x, y, *_ = surfaces["table.n.02_1"]
        patch(x, y, np.pi/2, .72, .47, "#e7d3b5", "")
    base = sim.data.body(sim.robot.base).xpos
    cx, cy = at(*base[:2])
    pen.ellipse([cx-11, cy-11, cx+11, cy+11], fill="#20614f")
    if sim.base is None:
        r = .75*scale
        pen.ellipse([cx-r, cy-r, cx+r, cy+r], outline="#20614f", width=2)
    for name, block, x, y, *_ in made:
        if block.loose:
            u, v = at(x, y)
            pen.ellipse([u-5, v-5, u+5, v+5], fill="#b3412e")
            pen.text((u+8, v), name, anchor="lm", fill="#b3412e", font_size=13)
    image.save(path)


def station(sim):
    if mj.mj_name2id(sim.model, mj.mjtObj.mjOBJ_GEOM, "table") < 0:
        return 0, 0, 0
    table, floor = sim.model.geom("table"), sim.model.geom("floor")
    return table.pos[0], table.pos[1], table.pos[2]+table.size[2]-floor.pos[2]
