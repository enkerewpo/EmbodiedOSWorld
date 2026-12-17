"""Cycles reference rendering from live RGB geometry."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .studio import PARK

SAMPLES = 32
PROBE = (.2, -.35, 1.35)


def _glow(surface, part, lit):
    """Give a finish the light its lamp or window sends out at this time of day."""
    if lit is None or not (part.glow > 0 or lit.emission > 0 or lit.color != part.color):
        return surface
    nodes = {entry["id"]: entry for entry in surface}
    finish = nodes["ShaderNodeBsdfPrincipled"]

    def put(entry, socket, value, source=None):
        entry["inputs"] = [f for f in entry["inputs"] if f["socket"] != socket]
        entry["inputs"].append(dict(name=socket, socket=socket, value=value, source=source))

    put(finish, "Emission Strength", lit.emission)
    if "emissive" in part.maps:
        return surface
    if "color" in part.maps:
        put(finish, "Emission Color", None, next(f["source"] for f in finish["inputs"] if f["socket"] == "Base Color"))
        return surface
    put(finish, "Emission Color", [*lit.color[:3], 1.])
    if part.glow <= 0:
        # A room behind glass: the pane shows its light instead of the dark recess.
        put(finish, "Base Color", [*lit.color[:3], 1.])
        put(finish, "Transmission Weight", 0.)
        put(nodes["ShaderNodeOutputMaterial"], "Surface", None, [finish["path"], "0"])
    return surface


def _prepare(draws, images, data, work, views, out, samples, device):
    from .usd_scene import scene, cached_scene
    from ..scenes.cycles_materials import prepare, project
    authored = cached_scene(data.model)
    if authored is None:
        authored = scene(data.model, data, draws=draws, images=images)
    else:
        draws, images = authored.parts()
    from ..scenes.light import get
    control = get(data.model)
    lit = {}
    if control is not None and control.state is not None:
        authored.update(data)
        lit = {part.name: part for part in authored.parts("default")[0]}
    draws, images = prepare(authored, data.model, draws, images)
    from .lighting import scene_facts, lights
    fields = dict(device=device, samples=samples, objects=[],
                  output=str(out.resolve()), views=views)
    fields.update(scene_facts(data.model, environment_image=PARK.resolve()))
    fields["lights"] = lights(authored.stage)
    fields["display"] = authored.display
    if authored.stage.GetPrimAtPath("/World").GetCustomDataByKey("cycles:modeled"):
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
                                      glow=part.glow,
                                      surface=_glow(project(authored.material(i, "cycles")), part, lit.get(part.name)),
                                      geometry=authored.mesh(i, "cycles").GetPrim().GetCustomDataByKey("cycles") or {}))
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
        raise FileNotFoundError("Run eosworld run -m embodiedosworld.downloads.fetch_render before rendering")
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
