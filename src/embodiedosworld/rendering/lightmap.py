"""Cycles reference rendering from live RGB geometry."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from .studio import PARK, detail

SAMPLES = 32
PROBE = (.2, -.35, 1.35)


def _prepare(draws, images, data, work, views, out, samples, device):
    modeled = any("/fixture:" in p.name for p in draws)
    # Blender machines the modeled stock directly from sharp blanks.
    # The legacy path can append separate metal panels to the draw list.
    if modeled:
        detail([p for p in draws if "/fixture:" not in p.name], images, data.model)
    else:
        detail(draws, images, data.model)
    for key, pixels in images.items():
        Image.fromarray(pixels).save(work/f"{key}.png")
    from .lighting import scene_facts, description, display_settings, lights
    fields = dict(device=device, samples=samples, objects=[],
                  output=str(out.resolve()), views=views)
    fields.update(scene_facts(data.model, environment_image=PARK.resolve()))
    fields["lights"] = lights(description(fields))
    fields["display"] = display_settings(fields)
    if modeled:
        fields["near"] = data.model.vis.map.znear * data.model.stat.extent
    for i, part in enumerate(draws):
        p, n, uv, f = part.mesh
        if part.geom is not None:
            rotation = data.geom_xmat[part.geom].reshape(3, 3)
            p = p @ rotation.T + data.geom_xpos[part.geom]
            n = n @ rotation.T
        np.savez(work/f"mesh{i}.npz", p=p, n=n, uv=uv, faces=f)
        fields["objects"].append(dict(id=i, name=part.name, color=part.color,
                                      rough=part.rough, metal=part.metal, maps=part.maps,
                                      glow=part.glow))
    (work/"scene.json").write_text(json.dumps(fields, default=float), encoding="utf-8")


def generate(draws, images, data, floor, path, *, blender="blender", device="CPU",
             samples=None, views=None, exposure=0.):
    """Render reference views with Cycles from the live RGB geometry."""
    if not views:
        raise ValueError("At least one reference view is required")
    if samples is None:
        from ..scenes import environments
        samples = environments.SAMPLES if environments.layout(data.model) else SAMPLES
    if not PARK.is_file():
        raise FileNotFoundError("Run python -m embodiedosworld.downloads.fetch_render before rendering")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        work = Path(tmp)
        _prepare(draws, images, data, work, views, path, samples, device)
        script = str(Path(__file__).with_name("cycles_room.py"))
        # Apply the requested exposure adjustment when rendering starts.
        stops = ("import bpy; bpy.app.handlers.render_init.append(bpy.app.handlers.persistent("
                 "lambda scene, *_: setattr(scene.view_settings, 'exposure', "
                 f"scene.view_settings.exposure+{exposure})))")
        command = [blender, "-b", "--factory-startup", "--python-exit-code", "1",
                   *(["--python-expr", stops] if exposure else []), "--python", script, "--", tmp]
        python = os.getenv("EOW_BLENDER_PYTHON")
        if python:
            command = [python, script, "--", tmp]
        subprocess.run(command, check=True)
