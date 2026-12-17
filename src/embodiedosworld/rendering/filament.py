"""Retained MuJoCo Filament RGB scene. Classic supplies calibrated depth."""
from contextlib import contextmanager
import logging
import os
from time import perf_counter

import mujoco as mj
from mujoco import mjrf as rf
from mujoco.rendering.filament.renderer import Renderer, View
import numpy as np
from PIL import Image

from .. import console
from .display import CONTRAST, display_rgb, filmic_linear, merge_brackets, filmic_to_agx, to_agx
from .ibl import radiance, cubemap, intensity, sky, surroundings
from .lighting import lights
from .lightmap import PROBE
from .studio import author_parts, detail, real_room, modeled, budget, filament_materials

_PF = rf.PixelFormat
# Filament's light units for one watt: the picture then holds the radiance of Cycles.
WATT = 37500.



def _upload(ctx, mesh, gpu=None):
    p, n, uv, f = mesh
    short = len(p) < 65536
    attributes = [
        rf.VertexAttribute(
            getattr(rf.VertexAttributeUsage, "VERTEX_ATTRIBUTE_USAGE_" + name),
            getattr(rf.VertexAttributeType, "VERTEX_ATTRIBUTE_TYPE_FLOAT" + dim),
        )
        for name, dim in (("POSITION", "3"), ("NORMAL", "3"), ("UV", "2"))
    ]
    cfg = rf.MeshConfig(
        max_vertices=len(p),
        max_indices=f.size,
        attributes=attributes,
        interleaved=False,
        index_type=rf.IndexType.INDEX_TYPE_U16 if short else rf.IndexType.INDEX_TYPE_U32,
    )
    buf = rf.MeshData(compute_bounds=True)
    buf.set_vertices(cfg, b"".join(a.astype(np.float32).tobytes() for a in (p, n, uv)))
    buf.set_indices(cfg, f.astype(np.uint16 if short else np.uint32).tobytes())
    if gpu is None:
        gpu = ctx.create_mesh(cfg)
    gpu.upload(buf)
    return gpu


def _texture(ctx, kind, pixels):
    if kind == "ibl":
        raw = cubemap(pixels, size=512 if len(pixels) > 512 else 64)
        cfg = rf.TextureConfig(
            width=len(raw),
            height=0,
            format=_PF.PIXEL_FORMAT_KTX,
            sampler_type=rf.SamplerType.TEXTURE_CUBE,
        )
    elif kind in ("metallic", "roughness", "occlusion"):
        im = Image.fromarray(pixels).convert("L")
        raw = im.tobytes()
        cfg = rf.TextureConfig(width=im.width, height=im.height, format=_PF.PIXEL_FORMAT_R8,
                               color_space=rf.ColorSpace.COLORSPACE_LINEAR)
    else:
        im = Image.fromarray(pixels)
        im = im.convert("RGB")
        raw = im.tobytes()
        cfg = rf.TextureConfig(
            width=im.width,
            height=im.height,
            format=_PF.PIXEL_FORMAT_RGB8,
            color_space=(
                rf.ColorSpace.COLORSPACE_SRGB if kind == "color"
                else rf.ColorSpace.COLORSPACE_LINEAR
            ),
        )
    tex = ctx.create_texture(cfg)
    data = rf.TextureData()
    data.set_image(raw)
    tex.upload(data)
    return tex


def _options(fast, exposure=0., night=False):
    # Configure a separate, empty model. These custom values belong only
    # to Studio and must never affect physics, depth or recorded models.
    text = {"cg.tone_mapping": "filmic", "cg.output_color_space": "srgb",
            "shadows.type": "hard" if fast else "soft", "ao.type": "ground_truth", "ao.quality": "high",
            "ao.upsampling": "high", "ao.low_pass_filter": "high", "dithering.type": "none"}
    # MuJoCo adds a headlight of its own unless its brightness is zero.
    # Short-range ambient occlusion: distant walls must not act like
    # contact shadows. Bent normals stay off: they turn steel black.
    # Temporal anti-aliasing would make a picture depend on the one before.
    numeric = {"cg.exposure": exposure, "cg.contrast": CONTRAST, "fallback.head_light_intensity": 0,
               "ao.enabled": int(not fast), "ao.radius": .14, "ao.power": 1.25, "ao.strength": .9,
               "ao.ssct": 0, "aa.fxaa": 1, "aa.tsaa": 0}
    if night:
        numeric.update({"bloom.enabled": 1, "bloom.strength": .005, "bloom.levels": 3,
                        "bloom.lens_flare": 0, "bloom.starburst": 0})
    else:
        numeric["bloom.enabled"] = 0
    fields = "".join(f'<{tag} name="filament.{key}" data="{value}"/>'
                     for tag, values in (("text", text), ("numeric", numeric))
                     for key, value in values.items())
    return mj.MjModel.from_xml_string(f"<mujoco><custom>{fields}</custom></mujoco>")


def _cloth_mesh(m, d, i):
    if m.flex_dim[i] != 2:
        raise ValueError("Only surface flexes are supported")
    start = m.flex_vertadr[i]
    p = d.flexvert_xpos[start : start + m.flex_vertnum[i]].copy()
    start = m.flex_elemdataadr[i]
    f = m.flex_elem[start : start + 3 * m.flex_elemnum[i]].reshape(-1, 3)
    normal = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    n = np.zeros_like(p)
    for corners in f.T:
        np.add.at(n, corners, normal)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    # Separate front and back normals so both faces light correctly.
    return (
        np.vstack([p, p]),
        np.vstack([n, -n]),
        np.zeros((len(p) * 2, 2)),
        np.vstack([f, len(p) + f[:, ::-1]]),
    )



def _read_daylight(renderer, view, buffer, before_retry=None):
    for attempt in range(4):
        if attempt and before_retry is not None:
            before_retry()
        renderer.render([view])
        if buffer[0].any() and buffer[-1].any():
            return
        logging.getLogger(__name__).warning("Incomplete daylight RGB readback")
    raise RuntimeError("Four incomplete daylight RGB readbacks at one pose")


class Filament:
    def __init__(self, model, data, width=640, height=480, *, preset=None):
        self.model = model
        self.preset = preset if preset is not None else os.environ.get("EOW_RENDER_QUALITY", "quality")
        if self.preset not in ("quality", "fast", "realistic"):
            raise ValueError("EOW_RENDER_QUALITY must be quality, fast or realistic")
        self.fast = fast = self.preset == "fast"
        from ..camera import BACKEND
        api = getattr(rf.GraphicsApi, "GRAPHICS_API_" + BACKEND.upper())
        ctx = rf.Context(rf.ContextConfig(graphics_api=api))
        device = mj.MjrRendererInfo()
        ctx.get_renderer_info(device)
        self.api, self.device = device.backend, device.renderer
        if self.preset == "realistic" and self.api != BACKEND:
            raise RuntimeError(f"Realistic RGB requires {BACKEND}; Filament started with {self.api}")
        self.renderer = Renderer(ctx)
        scene = self.renderer.scene("lab")
        self.room = real_room(model)
        from ..scenes import environments
        self.space = environments.layout(model)
        self.kitchen = modeled(model)
        from .usd_scene import scene as usd_scene, cached_scene
        self.usd = cached_scene(model)
        existing_usd = self.usd is not None
        if self.usd is None:
            draws, images = author_parts(model)
            console.building(38)
            self.usd = usd_scene(model, data, draws=draws, images=images)
        # Preserve legacy authoring exactly until lighting is activated.
        from ..scenes.light import get
        control = get(model)
        if existing_usd or (control is not None and control.state is not None):
            draws, images = self.usd.parts()
        self.rig = self.usd.stage
        self.display = self.usd.display
        filmic_to_agx(self.display["look"])  # Build the table now, not in the first picture.
        console.building(56)
        self.settings = _options(fast, 0. if self.display.get("metering") else self.display["exposure"],
                                 self.display.get("bloom", self.display.get("night", False)))
        scene.configure_from_model(self.settings)
        self.msaa = 1 if fast else 4
        scene.set_msaa(self.msaa)
        self.scale = 1
        self.buffer = np.empty((height, width, 3), np.uint8)
        self.renderer.target("rgb", self.buffer, _PF.PIXEL_FORMAT_RGB8)
        self.objects = []
        self.cloth = []
        self.water = self.surface = self.glass = None
        self.glass_eye = None
        self.posed = None
        self.fixed = []
        probe_draws, probe_images = self.usd.parts()
        self._probe_draws, self._probe_images = probe_draws, probe_images
        self._probe_faces = {}
        for part in probe_draws:
            self._probe_faces.setdefault(part.geom, []).append(part)
        console.building(62)
        outside = sky(self.rig, self.display)
        try:
            floor = float(model.geom("floor").pos[2])
        except KeyError:
            floor = 0.
        eye = np.array([*PROBE[:2], floor+PROBE[2]])
        self._probe_cache = {}
        probe = surroundings(model, data, probe_draws, probe_images, self.rig, eye,
                             display=self.display, cache=self._probe_cache)
        self.probe = probe
        self._floor = floor
        self._probe_eye = eye
        self.environment_rebuild_seconds = 0.
        console.building(76)
        draws = self._prepare(model, data, draws, images, floor)
        console.building(92)
        self.textures = {"ibl": _texture(ctx, "ibl", probe), "sky": _texture(ctx, "ibl", outside)}
        scene.set_skybox(self.textures["sky"])
        self._fresnel()
        self._fill(model, data, draws, images)
        self._light()
        self._environment_signature = self._environment_key(lights(self.rig))
        from ..scenes.light import get
        control = get(self.model)
        self._environment_revision = getattr(control, "environment_revision", control.revision) if control is not None else 0
        self._display_signature = repr({k: self.display.get(k) for k in ("look", "exposure", "metering", "night", "bloom")})

    def _prepare(self, model, data, draws, images, floor):
        """Fit scene detail to the preset and prepare screen-space optics."""
        self.sky_name = os.path.basename(next(light["inputs:texture:file"] for light in lights(self.rig) if light["type"] == "DomeLight"))
        self.optics = None
        if self.room:
            if self.kitchen:
                budget(draws, images, model, self.fast)
            if not self.fast:
                from .optics import Optics
                detail(draws, images, model)
                if not self.space:
                    self.optics = Optics(draws, floor, self.probe, self.scale, exposure=0. if self.display.get("metering") else self.display["exposure"])
            if self.kitchen:
                from .studio import batch_stock
                draws = list(batch_stock(draws, data, articulated=True))
        draws, images = filament_materials(draws, images, room=self.room,
                                            kitchen=self.kitchen, fast=self.fast)
        from ..scenes.light import get
        control = get(model)
        self._lighting_active = control is not None and control.state is not None
        variant = ("fast" if self.fast else "quality") + ("_lit" if self._lighting_active else "")
        self._render_variant = variant
        if self._lighting_active:
            # Variants must retain the original on-state even when first built
            # at night. Keep these controllable faces scalar, not baked tint maps.
            originals = {geom: original for geom, _, original in self.usd._lamp_materials.get("default", ())}
            for part in draws:
                if part.geom in originals:
                    channel = int(np.argmax(np.abs(part.color[:3])))
                    part.emission_strength = float(originals[part.geom][channel])/part.color[channel] if part.color[channel] else 0.
                    part.maps.pop("emissive", None)
        self.usd.add_variant(variant, draws, images)
        if self._lighting_active:
            self.usd.update(data)
        draws, authored_images = self.usd.parts(variant)
        images.clear()
        images.update(authored_images)
        return draws

    def _fresnel(self):
        """Opacity curves for glass and water."""
        # mjrf provides opacity but no transmission shader. Modulate the
        # amount of reflected light at grazing angles using Schlick's curve.
        for label, ior, absorption in (("glass", 1.5, .14), ("water", 1.333, .34)):
            cos = np.linspace(0, 1, 256)
            f0 = ((ior-1)/(ior+1))**2
            reflect = f0+(1.-f0)*(1.-cos)**5
            alpha = np.uint8(255*(absorption + (1-absorption)*reflect))
            self.textures[label] = self._mask_texture(np.tile(alpha, (4, 1)))

    def _fill(self, model, data, draws, images):
        visible = mj.MjvOption()
        self._surface_materials = {}
        self._surface_bindings = None
        for part in draws:
            material = rf.Material(color=part.color, roughness=part.rough,
                                   metallic=part.metal, emissive=max(part.emission, 0.))
            for role, key in part.maps.items():
                cache = (role, key)
                if cache not in self.textures:
                    self.textures[cache] = _texture(self.renderer.context, role, images[key])
                setattr(material, role+"_texture", self.textures[cache])
            glass = part.glass
            if glass:
                material.opacity_texture = self.textures["glass"]
            draw = self._add(part.mesh, material, transparent=part.transparent, casts=part.shadows)
            self._surface_materials[part.name] = (draw[0], material)
            if glass:
                self.glass = (part.geom, part.mesh, draw[1])
            if part.geom is None:
                self.fixed.append(draw)
            else:
                self.objects.append((part.geom, *draw))
        for i in range(model.nflex):
            if not visible.flexgroup[model.flex_group[i]]:
                continue
            material = rf.Material(color=model.flex_rgba[i], roughness=.85)
            self.cloth.append((i, *self._add(_cloth_mesh(model, data, i), material)))

    @staticmethod
    def _environment_key(sources):
        # Device switches deliberately retain cached indirect bounce.
        return repr([s for s in sources if s["type"] in ("DomeLight", "DistantLight")])

    @staticmethod
    def _shadow_paths(sources, eye, limit=8):
        """Stable nearest-lamp budget; the sun has a separate shadow map."""
        lamps = [s for s in sources if s["type"] not in ("DomeLight", "DistantLight")
                 and s.get("inputs:shadow:enable", True) and radiance(s) > 0]
        lamps.sort(key=lambda s: (float(np.sum((np.asarray(s["xformOp:transform"])[3, :3]-eye)**2)), s["path"]))
        return {s["path"] for s in lamps[:limit]}

    @staticmethod
    def _draw_sources(sources, eye, limit=64):
        """Bound native lights explicitly so camera-nearest lamps always survive."""
        return sorted(sources, key=lambda s: (
            0 if s["type"] == "DistantLight" else 1 if radiance(s) > 0 else 2,
            float(np.sum((np.asarray(s["xformOp:transform"])[3, :3]-eye)**2)),
            s["path"]))[:limit]

    def _activate_lighting(self, data):
        """Unbatch lamp faces once when a legacy view first opts into lighting."""
        scene = self.renderer.scene("lab")
        for _, obj, _, _ in self.objects + self.cloth:
            scene.remove_renderable(obj)
        for obj, _, _ in self.fixed:
            scene.remove_renderable(obj)
        self.objects, self.cloth, self.fixed = [], [], []
        self.glass = self.glass_eye = self.posed = None
        draws, images = self.usd.parts("default")
        self._probe_draws, self._probe_images = draws, images
        self._probe_faces = {}
        for part in draws:
            self._probe_faces.setdefault(part.geom, []).append(part)
        draws = self._prepare(self.model, data, draws, images, self._floor)
        self._fill(self.model, data, draws, images)
        self.usd.update(data)
        for geom, obj, _, _ in self.objects:
            obj.set_pose(data.geom_xpos[geom], data.geom_xmat[geom])

    def _sync_lamp_surfaces(self):
        """Read current bound USD emission into retained native materials."""
        if not self._lighting_active:
            return
        from pxr import UsdShade
        self.usd._select(self._render_variant)
        for _, emission, _ in self.usd._lamp_materials.get(self._render_variant, ()):
            material_path = emission.GetPrim().GetPath().GetParentPath()
            # Material bindings are isolated per physical lamp by Scene.update.
            bindings = getattr(self, "_surface_bindings", None)
            if bindings is None:
                bindings = {}
                for prim in self.rig.Traverse():
                    meta = prim.GetCustomDataByKey("eow") or {}
                    native = self._surface_materials.get(meta.get("name"))
                    if native is not None:
                        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
                        if material:
                            bindings[str(material.GetPath())] = native
                self._surface_bindings = bindings
            native = bindings.get(str(material_path))
            if native is None:
                continue
            obj, material = native
            originals = getattr(self, "_emission_diffuse", None)
            if originals is None:
                originals = self._emission_diffuse = {}
            key = str(material_path)
            saved = originals.get(key)
            if saved is None or saved[0] is not material:
                surface = UsdShade.Shader(emission.GetPrim())
                diffuse_input = surface.GetInput("diffuseColor")
                diffuse_value = diffuse_input.Get() if diffuse_input else None
                base = (tuple(diffuse_value) + (material.color[3],)
                        if diffuse_value is not None else tuple(material.color))
                saved = originals[key] = (material, base)
            value = np.maximum(np.asarray(emission.Get(), float), 0.)
            strength = float(value.max())
            if material.emissive != strength:
                if strength:
                    # Native emission is white. A plain texture carries its hue, in steps the eye cannot tell.
                    hue = tuple(int(v) for v in np.uint8(np.rint(value/strength*31)*255/31))
                    if ("hue", hue) not in self.textures:
                        self.textures["hue", hue] = _texture(self.renderer.context, "emissive", np.full((4, 4, 3), hue, np.uint8))
                    material.emissive_texture = self.textures["hue", hue]
                material.color = list(saved[1])
                material.emissive = strength
                obj.set_material(material)

    def _sync_lighting(self, data, eye):
        self.usd.update(data)
        from ..scenes.light import get
        control = get(self.model)
        if not self._lighting_active and control is not None and control.state is not None:
            self._activate_lighting(data)
        self._sync_lamp_surfaces()
        sources = lights(self.rig)
        self.display = self.usd.display
        display_changed = self._display_signature != repr({k: self.display.get(k) for k in ("look", "exposure", "metering", "night", "bloom")})
        key = self._environment_key(sources)
        from ..scenes.light import get
        control = get(self.model)
        revision = getattr(control, "environment_revision", control.revision) if control is not None else 0
        changed = (revision != self._environment_revision if control is not None and control.state is not None
                   else key != self._environment_signature)
        if changed:
            start = perf_counter()
            from .usd_scene import _emission_color
            from pxr import UsdShade
            draws, images = self._probe_draws, self._probe_images
            for geom, emission, _ in self.usd._lamp_materials.get("default", ()):
                value = emission.Get()
                diffuse = UsdShade.Shader(emission.GetPrim()).GetInput("diffuseColor").Get()
                for part in self._probe_faces.get(geom, ()):
                    part.color, part.emission_strength = _emission_color(tuple(diffuse)+(part.color[3],), value)
            self.probe = surroundings(self.model, data, draws, images, self.rig,
                                      self._probe_eye, display=self.display, cache=self._probe_cache, sources=sources)
            ctx, scene = self.renderer.context, self.renderer.scene("lab")
            self.textures["ibl"] = _texture(ctx, "ibl", self.probe)
            self.textures["sky"] = _texture(ctx, "ibl", sky(self.rig, self.display))
            scene.set_skybox(self.textures["sky"])
            self.sky_name = os.path.basename(next(s["inputs:texture:file"] for s in sources if s["type"] == "DomeLight"))
            self._environment_signature = key
            self._environment_revision = revision
            self.environment_rebuild_seconds = perf_counter()-start
            logging.getLogger(__name__).info("Environment bounce rebuilt in %.3f s", self.environment_rebuild_seconds)
        if display_changed:
            filmic_to_agx(self.display["look"])
            self.settings = _options(self.fast, 0. if self.display.get("metering") else self.display["exposure"],
                                 self.display.get("bloom", self.display.get("night", False)))
            self.renderer.scene("lab").configure_from_model(self.settings)
            self._display_signature = repr({k: self.display.get(k) for k in ("look", "exposure", "metering", "night", "bloom")})
        if (changed or display_changed) and self.optics is not None:
            from .optics import _probe
            self.optics.probe = _probe(self.probe, 0. if self.display.get("metering") else self.display["exposure"])
        self._light(sources, eye, refresh_ibl=changed)

    def _light(self, sources=None, eye=None, *, refresh_ibl=False):
        """The lamps, sun and sky that Cycles and the ray tracers use."""
        ctx, scene = self.renderer.context, self.renderer.scene("lab")
        previous = getattr(self, "_native_lights", {})
        current = {}
        self.lights = []
        self._native_powers = {}
        source_path = None

        def add(kind, power, color, position, direction, **kwargs):
            key = source_path or "__ibl__"
            signature = repr((kind, power, color, list(position), list(direction), kwargs))
            old = previous.get(key)
            if old is not None and (old[0].get_type() != kind or (key == "__ibl__" and refresh_ibl)):
                scene.remove_light(old[0])
                old = None
            if old is None:
                light = ctx.create_light(rf.LightParams(type=kind, intensity=WATT*power, color=list(color), **kwargs))
                scene.add_light(light)
            else:
                light = old[0]
            if old is None or old[1] != signature:
                light.set_active(bool(power > 0))
                light.set_pose(list(position), list(direction))
                if old is not None:
                    light.set_intensity(WATT*power)
                    light.set_color(list(color))
                    for name, value in kwargs.items():
                        getattr(light, "set_"+name)(value)
            self._native_powers[key] = WATT*power
            current[key] = (light, signature)
            self.lights.append(light)

        # All shadow maps get the size of the largest one, so a room with lamps keeps the sun's small.
        sources = lights(self.rig) if sources is None else sources
        direct = [light for light in sources if light["type"] != "DomeLight"]
        from ..scenes.light import get
        control = get(self.model)
        explicit = control is not None and control.state is not None
        shadow_paths = self._shadow_paths(direct, np.zeros(3) if eye is None else eye) if explicit else {s["path"] for s in direct if s["type"] != "RectLight" and s.get("inputs:shadow:enable", True)}
        if explicit:
            direct = self._draw_sources(direct, np.zeros(3) if eye is None else eye)
        sun_only = all(light["type"] in ("DistantLight", "RectLight") for light in direct)
        for light in direct:
            source_path = light["path"]
            transform = np.asarray(light["xformOp:transform"])
            position, direction = transform[3, :3], -transform[2, :3]
            color = light["inputs:color"]
            if light["type"] == "DistantLight":
                # Four times the sun's radius gives the soft edges Cycles has under a tree.
                add(rf.LightType.LIGHT_DIRECTIONAL, np.pi*radiance(light), color, position, direction,
                    cast_shadow=light.get("inputs:shadow:enable", True), bulb_radius=4*np.tan(np.deg2rad(light["inputs:angle"])/2), shadow_map_size=2048 if sun_only and not self.fast else 1024)
            else:
                # The cone stands in for the cosine of a flat lamp and for the opal's profile.
                ies = bool(light.get("inputs:shaping:ies:file"))
                radius = (max(light["inputs:width"], light["inputs:height"])/2
                          if light["type"] == "RectLight" else light["inputs:radius"])
                cone = light.get("inputs:shaping:cone:angle", 90.)
                softness = light.get("inputs:shaping:cone:softness", 0.)
                shaped = cone < 90. or softness != 0.
                add(rf.LightType.LIGHT_SPOT, intensity(light, 1.), color, position, direction,
                    range=12., cutoff=cone if shaped else 60. if ies else 89.,
                    softness=softness if shaped else .55 if not ies else .9,
                    cast_shadow=source_path in shadow_paths and (explicit or not self.fast),
                    bulb_radius=radius, shadow_map_size=1024)
        source_path = None
        add(rf.LightType.LIGHT_IMAGE, 1., [1.]*3, [0.]*3, [0., 0., -1.],
            texture=self.textures["ibl"], image_diffuse_scale=1.)
        for key in previous.keys()-current.keys():
            scene.remove_light(previous[key][0])
        self._native_lights = current

    @contextmanager
    def _radiance_bracket(self, stops):
        """Scale before grading: high gain inside Filament's LogC LUT loses black."""
        factor = 2**stops
        changed = []
        try:
            # The skybox follows the intensity of the image light.
            for key, (lamp, _) in self._native_lights.items():
                lamp.set_intensity(self._native_powers[key]*factor)
            for obj, material in self._surface_materials.values():
                if material.emissive > 0:
                    changed.append((obj, material, material.emissive))
                    material.emissive *= factor
                    obj.set_material(material)
            yield
        finally:
            for obj, material, strength in changed:
                material.emissive = strength
                obj.set_material(material)
            for key, (lamp, _) in self._native_lights.items():
                lamp.set_intensity(self._native_powers[key])

    def _mask_texture(self, pixels):
        ctx = self.renderer.context
        tex = ctx.create_texture(rf.TextureConfig(width=pixels.shape[1], height=pixels.shape[0],
                                                  format=_PF.PIXEL_FORMAT_R8))
        self._update_mask(tex, pixels)
        return tex

    @staticmethod
    def _update_mask(texture, pixels):
        upload = rf.TextureData()
        upload.set_image(pixels.tobytes())
        texture.upload(upload)

    def _add(self, mesh, material, transparent=False, casts=True):
        ctx = self.renderer.context
        gpu = _upload(ctx, mesh)
        obj = ctx.create_renderable(rf.RenderableParams(
            cast_shadow=casts and not transparent and material.color[3] >= .5, receive_shadow=True))
        obj.set_mesh(gpu, 0, mesh[-1].size)
        obj.set_material(material)
        obj.set_pose(np.zeros(3), np.eye(3).ravel())
        self.renderer.scene("lab").add_renderable(obj)
        return obj, gpu, material

    @staticmethod
    def _incidence(p, n, eye):
        delta = eye-p
        cosine = np.abs(np.einsum("ij,ij->i", n, delta))/np.maximum(
            np.linalg.norm(delta, axis=1), 1.e-8)
        return np.column_stack((np.clip(cosine, .003, .997), np.full(len(p), .5)))

    def _liquid(self, liquid, eye):
        # Surface nets change topology. Replace the previous draw, including
        # when the new frame is empty, so vanished droplets leave no ghosts.
        surface = None if liquid is None else liquid.mesh()
        if surface is self.surface:
            if self.water is not None:
                p, n, f = surface
                _upload(self.renderer.context, (p, n, self._incidence(p, n, eye), f), self.water[1])
            return
        self.surface = surface
        if self.water is not None:
            self.renderer.scene("lab").remove_renderable(self.water[0])
            self.water = None
        if surface is not None:
            p, n, f = surface
            if len(f):
                material = rf.Material(color=[.105, .54, .69, .86], roughness=.045)
                material.opacity_texture = self.textures["water"]
                self.water = self._add((p, n, self._incidence(p, n, eye), f), material,
                                       transparent=True)

    def render(self, data, camera, liquid=None, *, before_retry=None):
        # Most of a street stands still, so pass on only the poses that changed.
        poses = np.hstack((data.geom_xpos, data.geom_xmat))
        moved = np.ones(len(poses), bool) if self.posed is None else (poses != self.posed).any(axis=1)
        self.posed = poses
        for i, obj, _, _ in self.objects:
            if moved[i]:
                obj.set_pose(data.geom_xpos[i], data.geom_xmat[i])
        for i, _, gpu, _ in self.cloth:
            _upload(self.renderer.context, _cloth_mesh(self.model, data, i), gpu)
        i = self.model.camera(camera).id
        eye = data.cam_xpos[i]
        self._sync_lighting(data, eye)
        if self.glass is not None:
            geom, (p, n, _, f), gpu = self.glass
            local = (eye-data.geom_xpos[geom]) @ data.geom_xmat[geom].reshape(3, 3)
            # Fresnel UVs depend only on eye position in glass coordinates.
            # Keep the resident mesh when neither object nor eye has moved.
            if not np.array_equal(local, self.glass_eye):
                _upload(self.renderer.context, (p, n, self._incidence(p, n, local), f), gpu)
                self.glass_eye = local
        self._liquid(liquid, eye)
        mat = data.cam_xmat[i].reshape(3, 3)
        extent = self.model.stat.extent
        near = self.model.vis.map.znear * extent
        far = self.model.vis.map.zfar * extent
        top = near * np.tan(np.deg2rad(self.model.cam_fovy[i]) / 2)
        cam = rf.Camera(
            pos=data.cam_xpos[i],
            forward=-mat[:, 2],
            up=mat[:, 1],
            frustum_bottom=-top,
            frustum_top=top,
            frustum_near=near,
            frustum_far=far,
        )
        optics = None
        if self.optics:
            optics = self.optics.prepare(self.buffer, data, i, near, self.model.cam_fovy[i],
                                         self.surface)
        view = View("lab", "rgb", camera=cam, post_processing=True,
                    skybox=True, haze=False, shadows=True, reflections=False)
        # In these daylight views neither edge can be a cleared scanline.
        # Some Vulkan readbacks have a zero prefix even for a stationary
        # scene. Resubmit only the draw, with the same pose, masks and time.
        if self.space and camera in ("departure", "delivery", "observer", "garden",
                                     "approach", "threshold", "study", "hall"):
            _read_daylight(self.renderer, view, self.buffer, before_retry)
        else:
            self.renderer.render([view])
        if self.display.get("metering"):
            first = self.optics.resolve(self.buffer, optics) if optics is not None else self.buffer.copy()
            linear = filmic_linear(first)
            self.metering_extra_seconds = 0.
            # RGB8 needs a second bracket only when the first has deep shadows.
            if np.percentile(linear @ [.2126, .7152, .0722], 20) < .002:
                low = first
                # An unlit night needs more readback precision, not more display gain.
                bracket = 16. if linear.max() < .0001 else 8.
                start = perf_counter()
                with self._radiance_bracket(bracket):
                    self.renderer.render([view])
                    high = self.buffer
                    if optics is not None:
                        from .optics import _probe
                        original_probe = self.optics.probe
                        try:
                            self.optics.probe = _probe(self.probe, bracket)
                            future = self.optics.prepare(self.buffer, data, i, near,
                                                         self.model.cam_fovy[i], self.surface)
                            high = self.optics.resolve(self.buffer, future)
                        finally:
                            self.optics.probe = original_probe
                    linear = merge_brackets(low, high, bracket)
                self.metering_extra_seconds = perf_counter()-start
            return display_rgb(linear, self.display)
        # Sensor callers may retain an image across draws of another camera.
        if optics is not None:
            picture = self.optics.resolve(self.buffer, optics)
        else:
            picture = self.buffer
        return to_agx(picture, self.display["look"])
