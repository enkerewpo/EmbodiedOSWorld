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

from .studio import LAMPS, PANEL, PARK, SUN, TRIM, detail

SIZE = 1024
SAMPLES = 32
PROBE = (.2, -.35, 1.35)
log = logging.getLogger(__name__)


def cache_path(draws, images, data, samples=None):
    # Dynamic poses and lighting-independent details such as camera settings
    # must never invalidate a layout. Hash actual decoded asset contents.
    from ..scenes import environments
    scene = environments.layout(data.model) if data is not None else None
    if samples is None:
        samples = environments.SAMPLES if scene else SAMPLES
    digest = sha256(repr((6, SUN, LAMPS, SIZE, PROBE, samples)).encode())
    if scene:
        digest.update(Path(__file__).with_name("cycles_room.py").read_bytes())
        digest.update(repr((scene, environments.SUN, environments.lamps(scene, data.model),
                            environments.LUMENS)).encode())
    digest.update(PARK.read_bytes() if PARK.is_file() else b"missing HDR")
    seen = set()
    for part in draws:
        if not part.static:
            continue
        if "/fixture:" in part.name:
            digest.update(part.name.encode())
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
    if any("/fixture:" in p.name for p in draws):
        for filename in ("patina.py", "blender_joinery.py"):
            digest.update(Path(__file__).with_name(filename).read_bytes())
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
        if "/fixture:" in part.name:
            key = part.name.split(":")[1]
            if key not in ("floor", "parquet", "lime", "ceiling", "grout", "stone", "rug"):
                continue
            positive = key in ("floor", "parquet", "rug") or (key == "stone" and axis == 2)
            if key == "lime":
                positive = part.inward_positive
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


# sRGB albedo and linear light maps have different GPU sampling rules.
_srgb = np.arange(256, dtype="f") / 255
_LINEAR = np.where(_srgb <= .04045, _srgb/12.92, ((_srgb+.055)/1.055)**2.4)

# The interior probe already supplies diffuse fill. Matte wood needs more
# of the local bounce than plaster. These gains are in Studio emissive
# units, fitted at the kitchen exposure, independent of camera and pose.
_BOUNCE_GAIN = {"world/planks": 1.60, "world/oak": .40}
_FLOOR_FILL = np.array([.44, .36, .30], dtype="f")


def _bounce_map(bounce, visibility, base, color, size):
    """Linear RGB for Studio's additive emissive slot, quantized after filtering."""
    pixels = np.empty((size[1], size[0], 3), dtype=np.uint8)
    for c in range(3):
        channel = bounce[..., c] * (.5 + .5*visibility) * color[c]
        light = Image.fromarray(channel).resize(size, Image.Resampling.BILINEAR)
        albedo = 1. if base is None else _LINEAR[base[..., c]]
        pixels[..., c] = np.rint(255*np.clip(np.asarray(light)*albedo, 0., 1.))
    return pixels


def _daylight_materials(draws, images, baked):
    """Calibrate Studio finishes after bake lookup, leaving Cycles inputs intact."""
    # Preserve the wood tint shared with Cycles. Unbaked surfaces and
    # articulated doors get a constant approximation to diffuse irradiance.
    for part in draws:
        if part.name == "world/planks":
            if not baked:
                albedo = _LINEAR[images[part.maps["color"]][..., :3]]
                fill = albedo * (_FLOOR_FILL * np.asarray(part.color[:3], dtype="f"))
                images["plank-fill"] = np.rint(255 * fill).astype("uint8")
                part.maps["emissive"] = "plank-fill"
                part.glow = _BOUNCE_GAIN[part.name]
        elif part.name == "east wall":
            part.color = (.51, .42, .33, 1.)
        elif part.color == PANEL:
            part.color, part.glow = (.247, .36, .26, 1.), .065
        elif part.color == TRIM:
            part.color, part.glow = (.267, .38, .28, 1.), .065


def splash(draws, images, model):
    """Estimate the recess shadow over the tile faces in front of the atlas.

    The grout receiver is hidden behind the tiles. Map all exposed tiles
    continuously in wall coordinates so the falloff crosses their joints.
    """
    floor = model.geom("floor").pos[2]
    z, x = np.mgrid[0:1:128j, -2.8:2.8:512j]
    # Contact at the counter lip, deeper occlusion toward the hood
    # and the underside of wall units, with spill from the LED strips.
    recess = .32*np.exp(-z/.07)+.36*np.exp((z-1)/.16)
    spill = sum(np.exp(-((x-center)/width)**4) for center, width in
                [(-1.6, .38), (0., .44), (1.525, .46)])
    field = .86+.08*x/2.8-recess+.17*spill*np.exp(-((z-.74)/.3)**2)
    images["splash"] = np.repeat(np.uint8(255*field.clip(0, 1))[..., None], 3, axis=2)
    for part in draws:
        if not part.name.startswith("world/fixture:chalk:"):
            continue
        geom = model.geom(part.geom)
        if not np.isclose(geom.pos[1], 1.514):
            continue
        p, _, uv, _ = part.mesh
        top = 1.68 if geom.pos[0] < -1 else 1.47
        uv[:, 0] = .5+(p[:, 0]+geom.pos[0])/5.6
        uv[:, 1] = .01+.98*(p[:, 2]+geom.pos[2]-floor-.9)/(top-.9)
        part.maps = {"color": "splash"}


def apply(draws, images, path, *, space=None):
    """Resample albedo and baked diffuse radiance onto the same UV set."""
    _daylight_materials(draws, images, path is not None)
    if path is None:
        return
    from scipy.ndimage import gaussian_filter

    if any("/fixture:" in part.name for part in draws):
        # The table is too small for this atlas. Keep its existing finish UVs
        # and use an albedo-scaled fill estimate under the interior probe.
        for part in draws:
            if part.name == "world/table":
                wood = _LINEAR[images[part.maps["color"]][..., :3]]
                images["table-fill"] = np.uint8(255*wood*np.array([.42, .49, .57]))
                part.maps["emissive"] = "table-fill"
                part.glow = .36
            elif "/fixture:steel:" in part.name:
                part.color = (.48, .58, .73, 1.)
            elif "/fixture:paint:" in part.name or "/fixture:lip:" in part.name:
                part.glow = .026
    surfaces = list(receivers(draws))
    with np.load(path/"light.npz") as bake:
        indirect = bake["indirect"].astype("f")
        ao = bake["ao"].astype("f")
        fill = bake["fill"].astype("f") if space in ("apartment", "connected") else None
    for i, face, (x, y, w, h) in surfaces:
        part = draws[i]
        p, n, uv, f = part.mesh
        vertices = slice(face*4, face*4+4)
        # Bake coordinates and mesh UVs both increase along the second edge.
        bounce = gaussian_filter(indirect[y:y+h, x:x+w], (4., 4., 0))
        plaster = "/fixture:lime:" in part.name
        local = fill is not None and any(f"/fixture:{key}:" in part.name
                                         for key in ("lime", "ceiling", "parquet", "rug"))
        if local:
            # A broad filter for indirect bounces, a narrower one for the
            # sky and lamp penumbrae. Reserve some fill for the live spots.
            sky = gaussian_filter(fill[y:y+h, x:x+w], (1.5, 1.5, 0))
            bounce += .68*sky
        visibility = gaussian_filter(ao[y:y+h, x:x+w], 1.65 if plaster else .8)
        width, height = w*5, h*5
        # Cycles stores indirect irradiance without albedo. Multiply in
        # linear light, independently of the shadowed direct illumination.
        base = None
        if "color" in part.maps:
            src = images[part.maps["color"]]
            u, v = uv[vertices][2]
            tiled = np.tile(src[:, :, :3], (int(np.ceil(v)), int(np.ceil(u)), 1))
            extent = (0, 0, u*src.shape[1], v*src.shape[0])
            base = Image.fromarray(tiled).resize((width, height), Image.Resampling.LANCZOS, box=extent)
            base = np.asarray(base)
        key = f"radiance-{i}"
        # The probe has no local visibility. Attenuate its diffuse fill at
        # joints and corners without darkening the direct sun texture.
        if "/fixture:" in part.name:
            visibility = np.clip(visibility, 0, 1)**1.5
        if local:
            # Attenuate the spatially constant probe near furniture and
            # in rooms screened from the window, preserving direct sunlight.
            visibility *= np.clip(6*bounce.mean(axis=2), .12, .86)
            if plaster:
                # Recesses outside the opening see little of the broad
                # window spot. Attenuate this unshadowed term locally.
                mask = .42+.52*np.clip(8*bounce.mean(axis=2), 0, 1)
                matte = Image.fromarray(mask).resize((width, height), Image.Resampling.BILINEAR)
                base = np.uint8(base*np.asarray(matte)[..., None])
        elif plaster:
            # Studio's AO slot only affects indirect lighting. Modulate
            # the broad, unshadowed sky fill near shelves and the reveal too.
            falloff = .81+.14*visibility+.09*np.minimum(1., 3*bounce.mean(axis=2))
            matte = Image.fromarray(falloff.astype("f")).resize((width, height), Image.Resampling.BILINEAR)
            gain_map = np.minimum(matte, 1)[..., None]
            if base is None:
                base = np.repeat(np.uint8(255*gain_map), 3, axis=2)
            else:
                base = np.uint8(base*gain_map)
        strength = 1. if local else .35 if plaster else .65
        occlusion = Image.fromarray(np.rint(255*(1.-strength*(1.-visibility))).astype("uint8"))
        occlusion = occlusion.resize((width, height), Image.Resampling.BILINEAR)
        maps = {"emissive": key, "occlusion": f"visibility-{i}"}
        images[maps["occlusion"]] = np.pad(np.asarray(occlusion), 1, mode="edge")
        if base is not None:
            maps["color"] = f"albedo-{i}"
            images[maps["color"]] = np.pad(base, ((1, 1), (1, 1), (0, 0)), mode="edge")
        # Preserve the metric PBR textures after replacing repeating mesh
        # coordinates by a unique UV chart for indirect illumination.
        for role in ("normal", "roughness"):
            source = part.maps.get(role, "")
            if not isinstance(source, str) or not source.endswith("_"+role):
                continue
            pixels = images[source]
            u, v = uv[vertices][2]
            tiled = np.tile(pixels, (int(np.ceil(v)), int(np.ceil(u)), 1))
            extent = (0, 0, u*pixels.shape[1], v*pixels.shape[0])
            tile = Image.fromarray(tiled).resize((width, height), Image.Resampling.BILINEAR, box=extent)
            maps[role] = f"{role}-{i}"
            images[maps[role]] = np.pad(np.asarray(tile), ((1, 1), (1, 1), (0, 0)), mode="edge")
        if part.name == "world/planks":
            # Mix in neutral skylight to limit the warm cast of the interior
            # probe plus baked wood bounce. Keep occlusion on both terms.
            bounce = .55*bounce + .45*.38
        gain = _BOUNCE_GAIN.get(part.name, .06)
        if local:
            # Preserve the warm lamp bounce on plaster and ceiling.
            if "/fixture:ceiling:" in part.name:
                bounce *= np.array([1., .94, .89], dtype="f")
            elif plaster:
                bounce *= np.array([1.15, .96, .78], dtype="f")
            gain = 3.15 if "/fixture:ceiling:" in part.name else 2.7
            # Dark irradiance otherwise uses just a few codes in RGB8.
            # Encode a per-chart scale, undone by the material multiplier.
            scale = 16. if "/fixture:parquet:" in part.name else 8.
            bounce *= scale
            gain /= scale
        elif space and "/fixture:floor:" in part.name:
            # The outdoor paving receives blue skylight even under the
            # umbrella. Keep it substantially dimmer than direct sunlight.
            bounce = .50*bounce + np.array([.025, .052, .115], dtype="f")
            gain = .78
        elif "/fixture:floor:" in part.name or "/fixture:parquet:" in part.name:
            # The warm ceiling LEDs are already represented in the probe.
            # Restore more neutral diffuse skylight on the floor and countertops.
            bounce = (.58*bounce + np.array([.17, .21, .26], dtype="f"))
            bounce *= (.38+.62*visibility[..., None])
            gain = 1.13
        elif "/fixture:lime:" in part.name:
            bounce *= (.4+.6*visibility[..., None])
            gain = .55
        elif "/fixture:stone:" in part.name:
            gain = .26
        indirect_rgb = _bounce_map(bounce, visibility, base, part.color[:3], (width, height))
        images[key] = np.pad(indirect_rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
        coords = (np.array([[0, 0], [width, 0], [width, height], [0, height]])+1)/[width+2, height+2]
        mesh = (p[vertices], n[vertices], coords, f[face*2:face*2+2]-4*face)
        draws.append(replace(part, mesh=mesh, maps=maps, glow=gain))
        part.mesh = p, n, uv, np.delete(f, [2*face, 2*face+1], axis=0)


def ready(path):
    return all((path / name).is_file() for name in ("light.npz", "probe.hdr"))


def _prepare(draws, images, data, floor, work, views, out, samples, device):
    modeled = any("/fixture:" in p.name for p in draws)
    if views:
        # Blender machines the modeled stock directly from sharp blanks.
        # The legacy path can append separate metal panels to the draw list.
        if modeled:
            detail([p for p in draws if "/fixture:" not in p.name], images, data.model)
        else:
            detail(draws, images, data.model)
    for key, pixels in images.items():
        Image.fromarray(pixels).save(work/f"{key}.png")
    fields = dict(device=device, probe=(*PROBE[:2], floor+PROBE[2]),
                  samples=samples, size=SIZE, park=str(PARK.resolve()), sun=SUN, lamps=LAMPS,
                  floor=floor, objects=[],
                  output=str(out.resolve()), views=views)
    if modeled:
        from .patina import SUN as afternoon, DOWNLIGHTS
        fields.update(modeled=True, sun=afternoon, lamps=DOWNLIGHTS)
        if views:
            fields["near"] = data.model.vis.map.znear * data.model.stat.extent
    from ..scenes import environments
    scene = environments.layout(data.model)
    if scene:
        fields.update(scene=scene, sun=environments.SUN, lamps=environments.lamps(scene, data.model),
                      lumens=environments.LUMENS)
    atlas = {} if views else {i: (face, rect) for i, face, rect in receivers(draws)}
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
    (work/"scene.json").write_text(json.dumps(fields, default=float), encoding="utf-8")


def generate(draws, images, data, floor, path, *, blender="blender", device="CPU",
             samples=None, views=None, exposure=0.):
    """Publish complete bakes only. Concurrent first draws may race harmlessly."""
    if samples is None:
        from ..scenes import environments
        samples = environments.SAMPLES if environments.layout(data.model) else SAMPLES
    if not PARK.is_file():
        raise FileNotFoundError("Run python -m embodiedosworld.downloads.fetch_render before baking")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        work = Path(tmp)
        output = path if views else work / "result"
        _prepare(draws, images, data, floor, work, views, output, samples, device)
        script = str(Path(__file__).with_name("cycles_room.py"))
        # Set from outside the worker, whose source is part of the bake cache key.
        stops = ("import bpy; bpy.app.handlers.render_init.append(bpy.app.handlers.persistent("
                 "lambda scene, *_: setattr(scene.view_settings, 'exposure', "
                 f"scene.view_settings.exposure+{exposure})))")
        command = [blender, "-b", "--factory-startup", "--python-exit-code", "1",
                   *(["--python-expr", stops] if exposure else []), "--python", script, "--", tmp]
        python = os.getenv("EOW_BLENDER_PYTHON")
        if python:
            command = [python, script, "--", tmp]
        subprocess.run(command, check=True)
        if not views:
            if not ready(output):
                raise RuntimeError("Cycles returned an incomplete bake")
            try:
                output.replace(path)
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
