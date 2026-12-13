"""Appliance finishes for the pinned Lightwheel meshes, in a single UV set."""
from dataclasses import replace
from zipfile import ZipFile

import mujoco as mj
import numpy as np
from PIL import Image


def _maps(folder, asset, size):
    name = f"{asset}_1K-JPG"
    with ZipFile(folder / (name + ".zip")) as archive:
        def read(channel):
            with archive.open(f"{name}_{channel}.jpg") as stream:
                image = Image.open(stream).resize(size, Image.Resampling.LANCZOS)
                return np.asarray(image, dtype="f")
        return read("Roughness"), read("NormalGL")


def _pack(images, name, bare, steel, paint):
    # Preserve spatial variation from both scans. The target roughness and
    # normal strengths are artistic estimates for polished kitchen finishes.
    rough, normal = steel
    coat, grain = paint
    orm = np.full_like(normal, 255, dtype="uint8")
    orm[..., 1] = np.clip(bare*(rough*.62) + (1-bare)*(coat*.36), 20, 180)
    orm[..., 2] = 235*bare
    flat = np.array([128, 128, 255], dtype="f")
    perturb = ((normal-flat)*bare[..., None] +
               (grain-flat)*(.26*(1-bare[..., None])))
    images[name] = orm
    images[name+"-normal"] = np.clip(flat+perturb, 0, 255).astype("uint8")
    return dict(orm=name, normal=name+"-normal")


def _panel(part, model, images):
    # The stainless fronts span only a few texels of a constant swatch.
    # Give these triangles their own planar UVs so brush lines run across
    # the door, even after the hinge rotates. Keep seals and edges on the atlas.
    p, n, uv, f = part.mesh
    rotation = np.empty(9)
    mj.mju_quat2Mat(rotation, model.geom_quat[part.geom])
    xyz = p @ rotation.reshape(3, 3).T
    a, b, c = xyz[f].transpose(1, 0, 2)
    area = np.cross(b-a, c-a)
    source = images[part.maps["color"]]
    x, y = (uv[f].mean(1)*source.shape[1::-1]).astype(int).T
    colors = source[y % len(source), x % source.shape[1], :3]
    front = (area[:, 1] < -.004) & (np.abs(colors[:, 0].astype(int)-151) < 5)
    if not front.any():
        return None
    xy = xyz[:, [0, 2]]
    coords = (xy-xy.min(0))/1.15
    part.mesh = p, n, uv, f[~front]
    key = "steel-"+str(part.geom)
    images[key] = np.median(colors[front], axis=0).astype("uint8").reshape(1, 1, 3)
    return replace(part, name=part.name+" panel", mesh=(p, n, coords, f[front]),
                   maps=dict(color=key, orm="steel", normal="steel-normal"))


def appliances(draws, images, folder, model):
    finishes = {}
    panels = []
    for part in draws:
        body = part.name.partition("/")[0]
        if not body.startswith(("fridge", "freezer", "microwave", "sink", "stove")):
            continue
        if "door_Clear" in part.name and body in ("stove_door", "microwave_door"):
            part.rough, part.metal = 1., 0.
            if body == "stove_door":
                part.color = (.045, .064, .075, .52)
                p, n, _, f = part.mesh
                xy = p[:, np.argsort(np.ptp(p, axis=0))[-1:-3:-1]]
                part.mesh = p, n, (xy-xy.min(0))/np.ptp(xy, axis=0), f
            if "glazing" not in images:
                rough, _ = _maps(folder, "Metal027", (512, 512))
                images["glazing"] = np.clip(rough*.105, 8, 36).astype("uint8")
            part.maps["roughness"] = "glazing"
            continue
        if "Clear" in part.name or "color" not in part.maps or "orm" in part.maps:
            continue
        if "drawer0" in part.name or "Disc001" in part.name:
            part.metal, part.rough = 0., .17
            continue
        if "rack" in part.name or "knob" in part.name:
            part.metal, part.rough = .8, .28
            continue
        key = part.maps["color"]
        if key not in finishes:
            source = images[key]
            size = source.shape[1::-1]
            steel = _maps(folder, "Metal009", size)
            paint = _maps(folder, "Metal027", size)
            level = np.asarray(Image.fromarray(source).convert("L"), dtype="f")
            if body.startswith("fridge"):
                bare = (level > 106) & (level < 178)
                _pack(images, "steel", np.ones_like(level), steel, paint)
            elif body.startswith("sink"):
                bare = level > 130
            elif body.startswith("stove"):
                bare = level > 110
            else:
                bare = np.zeros_like(level)
            finishes[key] = _pack(images, f"finish-{key}", bare.astype("f"), steel, paint)
        part.maps.update(finishes[key])
        part.rough = part.metal = 1.
        if model is not None and body in ("freezer", "fridge_door"):
            panel = _panel(part, model, images)
            if panel:
                panels.append(panel)
    draws.extend(panels)
