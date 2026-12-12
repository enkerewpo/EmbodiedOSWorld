"""Content-addressed Cycles illumination for large stationary surfaces."""
from dataclasses import replace
from hashlib import sha256
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from ._studio_scene import LAMPS, PARK, SUN, detail

SIZE = 1024
SAMPLES = 32
PROBE = (.2, -.35, 1.35)
log = logging.getLogger(__name__)


def cache_path(draws, images, data, samples=SAMPLES):
    # Dynamic poses and lighting-independent details such as camera settings
    # must never invalidate a layout. Hash actual decoded asset contents.
    digest = sha256(repr((5, SUN, LAMPS, SIZE, PROBE, samples)).encode())
    digest.update(PARK.read_bytes() if PARK.is_file() else b"missing HDR")
    seen = set()
    for part in draws:
        if not part.static:
            continue
        digest.update(repr((part.color, part.rough, part.metal, part.glow)).encode())
        for array in part.mesh:
            digest.update(np.ascontiguousarray(array, dtype="<f4"))
        if part.geom is not None:
            for a in (data.geom_xpos, data.geom_xmat):
                digest.update(a[part.geom].round(6).astype("<f4"))
        for role, key in part.maps.items():
            digest.update(f"{role}/{key}".encode())
            if key not in seen:
                digest.update(np.ascontiguousarray(images[key]))
                seen.add(key)
    root = Path(os.getenv("EOW_LIGHT_CACHE", PARK.parent/"lighting"))
    return root / digest.hexdigest()


def receivers(draws):
    """Pack the inward faces of structural boxes, excluding moving doors."""
    rows = []
    for i, part in enumerate(draws):
        p, n, _, faces = part.mesh
        if not part.static or part.name == "world/table" or p.shape != (24, 3) or faces.shape != (12, 3):
            continue
        size = np.ptp(p, axis=0)
        if max(size) < .65 or sorted(size)[1] < .17:
            continue
        axis = size.argmin()
        positive = axis == 2 or part.name == "rear wall"
        if part.name == "world/planks":
            positive = True
        elif axis == 2 and size[0] > 7:
            positive = False
        elif axis == 0:
            positive = part.name.startswith("world/")
        face = 2*axis + int(positive)
        w, h = np.ceil(np.roll(size, -axis)[1:]*52).astype(int)
        rows.append((int(h), int(w), i, int(face)))
    x = y = line = 0
    for h, w, i, face in sorted(rows, reverse=True):
        if x+w+8 > SIZE:
            x, y, line = 0, y+line, 0
        if y+h+8 > SIZE:
            raise ValueError("Kitchen lightmap atlas overflow")
        yield i, face, (x+4, y+4, w, h)
        x += w+8
        line = max(line, h+8)


def apply(draws, images, path):
    """Fold low-frequency bounce and AO into the single available UV set."""
    from scipy.ndimage import gaussian_filter

    surfaces = list(receivers(draws))
    with np.load(path/"light.npz") as bake:
        indirect = bake["indirect"].astype("f")
        ao = bake["ao"].astype("f")
    for i, face, (x, y, w, h) in surfaces:
        part = draws[i]
        p, n, uv, f = part.mesh
        vertices = slice(face*4, face*4+4)
        # Bake coordinates and mesh UVs both increase along the second edge.
        bounce = gaussian_filter(indirect[y:y+h, x:x+w], (4., 4., 0))
        visibility = gaussian_filter(ao[y:y+h, x:x+w], .8)
        factor = np.clip(.47 + .78*bounce, .46, 1.52) * (.32+.68*visibility[..., None])
        gain = np.clip(188*factor**(1/2.2), 0, 255).astype('uint8')
        key = f"radiance-{i}"
        width, height = w*5, h*5
        pixels = np.asarray(Image.fromarray(gain).resize((width, height), Image.Resampling.BILINEAR))
        if "color" in part.maps:
            src = images[part.maps["color"]]
            u, v = uv[vertices][2]
            tiled = np.tile(src[:, :, :3], (int(np.ceil(v)), int(np.ceil(u)), 1))
            extent = (0, 0, u*src.shape[1], v*src.shape[0])
            base = Image.fromarray(tiled).resize((width, height), Image.Resampling.LANCZOS, box=extent)
            pixels = np.minimum(255, np.asarray(base)*(pixels/188.)).astype('uint8')
        else:
            pixels = np.minimum(255, pixels*(255/188.)).astype('uint8')
        images[key] = np.pad(pixels, ((1, 1), (1, 1), (0, 0)), mode="edge")
        coords = (np.array([[0, 0], [width, 0], [width, height], [0, height]])+1)/[width+2, height+2]
        mesh = (p[vertices], n[vertices], coords, f[face*2:face*2+2]-4*face)
        draws.append(replace(part, mesh=mesh, maps={"color": key}))
        part.mesh = p, n, uv, np.delete(f, [2*face, 2*face+1], axis=0)


def ready(path):
    return all((path / name).is_file() for name in ("light.npz", "probe.hdr"))


def _prepare(draws, images, data, floor, work, views, out, samples, device):
    if views:
        detail(draws, images, data.model)
    for key, pixels in images.items():
        Image.fromarray(pixels).save(work/f"{key}.png")
    fields = dict(device=device, probe=(*PROBE[:2], floor+PROBE[2]),
                  samples=samples, size=SIZE, park=str(PARK.resolve()), sun=SUN, lamps=LAMPS,
                  floor=floor, objects=[],
                  output=str(out.resolve()), views=views)
    atlas = {i: (face, rect) for i, face, rect in receivers(draws)}
    for i, part in enumerate(draws):
        if not views and not part.static:
            continue
        p, n, uv, f = part.mesh
        if part.geom is not None:
            rotation = data.geom_xmat[part.geom].reshape(3, 3)
            p = p @ rotation.T + data.geom_xpos[part.geom]
            n = n @ rotation.T
        np.savez(work/f"mesh{i}.npz", p=p, n=n, uv=uv, faces=f)
        fields["objects"].append(dict(id=i, name=part.name, color=part.color,
                                      rough=part.rough, metal=part.metal, maps=part.maps,
                                      glow=part.glow, atlas=atlas.get(i)))
    (work/"scene.json").write_text(json.dumps(fields, default=float))


def generate(draws, images, data, floor, path, *, blender="blender", device="CPU",
             samples=SAMPLES, views=None):
    """Publish complete bakes only. Concurrent first draws may race harmlessly."""
    if not PARK.is_file():
        raise FileNotFoundError("Run python scripts/fetch_render.py before baking")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        work = Path(tmp)
        output = path if views else work / "result"
        _prepare(draws, images, data, floor, work, views, output, samples, device)
        script = str(Path(__file__).with_name("_cycles_room.py"))
        command = [blender, "-b", "--factory-startup", "--python-exit-code", "1",
                   "--python", script, "--", tmp]
        python = os.getenv("EOW_BLENDER_PYTHON")
        if python:
            command = [python, script, "--", tmp]
        subprocess.run(command, check=True)
        if not views:
            if not ready(output):
                raise RuntimeError("Cycles returned an incomplete bake")
            try:
                output.rename(path)
            except OSError:
                if not path.is_dir():
                    raise
                # Recover an interrupted or manually pruned cache. Each
                # published file is complete even if two bakers race.
                for name in ("light.npz", "probe.hdr"):
                    if not (path/name).is_file():
                        (output/name).replace(path/name)


def resolve(draws, images, data, floor):
    path = cache_path(draws, images, data)
    if ready(path):
        return path
    if (os.getenv("EOW_AUTO_BAKE", "1") != "0" and
            (shutil.which("blender") or os.getenv("EOW_BLENDER_PYTHON"))):
        try:
            log.warning("Building kitchen lighting with Cycles on first use. "
                        "Set EOW_AUTO_BAKE=0 to skip this step.")
            generate(draws, images, data, floor, path)
            return path
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            log.warning("Could not bake kitchen lighting (%s)", exc)
    log.warning("No kitchen bake. Using real-time lighting and outdoor IBL. "
                "Run python -m scripts.bake_kitchen --robot <robot> with Blender 4.x.")
    return None
