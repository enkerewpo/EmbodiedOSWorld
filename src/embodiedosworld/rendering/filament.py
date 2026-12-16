"""Retained MuJoCo Filament RGB scene. Classic supplies calibrated depth."""
import logging
import os

import mujoco as mj
from mujoco import mjrf as rf
from mujoco.rendering.filament.renderer import Renderer, View
import numpy as np
from PIL import Image

from .display import CONTRAST, filmic_to_agx
from .ibl import cubemap, intensity, sky, surroundings
from .lighting import build_lighting
from . import contact
from .lightmap import PROBE
from .export import _round_mesh
from .studio import detail, parts, real_room, modeled

_PF = rf.PixelFormat
# Filament's light units for one watt: the picture then holds the radiance of Cycles.
WATT = 37500.


def _cut(mesh, texture):
    """Drop the clear triangles of a leaf card: MuJoCo's Filament has no cut-out material."""
    p, n, uv, faces = mesh
    if texture.ndim < 3 or texture.shape[2] < 4:
        return mesh
    h, w = texture.shape[:2]
    u, v = (uv[faces].mean(axis=1) % 1).T
    return p, n, uv, faces[texture[(v*h).astype(int) % h, (u*w).astype(int) % w, 3] > 127]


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


def _options(fast, exposure=0., *, realistic=False):
    # Configure a separate, empty model. These custom values belong only
    # to Studio and must never affect physics, depth or recorded models.
    text = {"cg.tone_mapping": "filmic", "cg.output_color_space": "srgb",
            "shadows.type": "hard" if fast else "soft", "ao.quality": "high",
            "ao.upsampling": "high", "dithering.type": "none"}
    # MuJoCo adds a headlight of its own unless its brightness is zero.
    numeric = {"cg.exposure": exposure, "cg.contrast": CONTRAST, "fallback.head_light_intensity": 0,
               "ao.enabled": int(not fast), "ao.radius": .3, "ao.power": 1., "ao.strength": 1.,
               "ao.ssct": 0, "reflections.enabled": int(not fast), "aa.fxaa": 1}
    if realistic:
        # Keep highlights and material colors usable by a perception model.
        # Retain the shared display transform without camera blur or
        # history-dependent pixel effects.
        text.update({"ao.type": "ground_truth", "ao.low_pass_filter": "high"})
        # Short-range ambient occlusion: distant walls must not act like
        # contact shadows. Bent normals stay off: they turn steel black.
        numeric.update({"ao.radius": .14, "ao.power": 1.25, "ao.strength": .9, "aa.tsaa": 0})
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


def budget(draws, images, model, fast):
    """Keep both presets on the same depth outlines, including foliage and cloth."""
    # Radius-dependent segmentation limits the maximum radial error to
    # 0.35 mm on small fittings. Do not simplify the task meshes or the robot.
    secondary, primary = set(), set()
    for part in draws:
        for role, key in part.maps.items():
            (secondary if role in ("normal", "roughness", "orm", "occlusion")
             else primary).add(key)
        if fast and not part.name.startswith("glass/"):
            # The projected robot atlas expands triangles to individual
            # corners. Reindex identical GPU tuples without welding UV seams.
            p, n, uv, f = part.mesh
            if len(p) > 300 and len(p) == f.size:
                attributes = np.column_stack((p, n, uv)).astype("f")
                _, keep, inv = np.unique(attributes, axis=0, return_index=True, return_inverse=True)
                part.mesh = p[keep], n[keep], uv[keep], inv.ravel()[f]
        # Eight glaze shades instead of a draw call per hand-set tile.
        if "/fixture:chalk:" in part.name:
            from ..scenes.materials import FINISH
            white = FINISH["chalk"][0]
            gain = round(part.color[0]/white[0]*50)/50
            part.color = (*[c*gain for c in white], 1.)
        if "/fixture:" not in part.name or part.maps or part.geom is None:
            continue
        i = part.geom
        kind = mj.mjtGeom(model.geom_type[i])
        if kind not in (mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_ELLIPSOID):
            continue
        size = model.geom_size[i]
        radius = size[0] if kind == mj.mjtGeom.mjGEOM_CYLINDER else size.max()
        levels = (8, 12, 16, 20, 24, 28) if fast else (16,)
        segments = next((s for s in levels if radius*(1-np.cos(np.pi/s)) <= .00035), None)
        if segments is None:
            continue
        p, f, n = _round_mesh(kind, size, segments, quadrant=segments//4 if fast else 8)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
        part.mesh = p, n, np.zeros((len(p), 2)), np.asarray(f)
    secondary -= primary
    for key, pixels in images.items():
        limit = (256 if key in secondary else 512) if fast else 1024
        if max(pixels.shape[:2]) > limit:
            image = Image.fromarray(pixels)
            image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            images[key] = np.asarray(image)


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
        self.realistic = self.preset == "realistic"
        from ..camera import BACKEND
        api = getattr(rf.GraphicsApi, "GRAPHICS_API_" + BACKEND.upper())
        ctx = rf.Context(rf.ContextConfig(graphics_api=api))
        device = mj.MjrRendererInfo()
        ctx.get_renderer_info(device)
        self.api, self.device = device.backend, device.renderer
        if self.realistic and self.api != BACKEND:
            raise RuntimeError(f"Realistic RGB requires {BACKEND}; Filament started with {self.api}")
        self.renderer = Renderer(ctx)
        scene = self.renderer.scene("lab")
        self.room = real_room(model)
        from ..scenes import environments
        self.space = environments.layout(model)
        self.kitchen = kitchen = modeled(model)
        # Fast uses the room panorama for gloss without tracing reflections
        # in screen space. Retain live reflections for the other scenes.
        self.reflections = not (kitchen and fast)
        self.rig = build_lighting(model, data)
        self.display = filmic_to_agx(self.rig.look)
        self.settings = _options(fast, self.rig.exposure, realistic=self.realistic)
        scene.configure_from_model(self.settings)
        self.msaa = 1 if fast else 4
        scene.set_msaa(self.msaa)
        # Modeled rooms retain FXAA and quality 4x MSAA at output resolution.
        # Avoid a second 4x increase in pixel and readback cost from supersampling.
        self.scale = 1 if fast or kitchen or self.realistic else 2
        self.buffer = np.empty((height*self.scale, width*self.scale, 3), np.uint8)
        self.renderer.target("rgb", self.buffer, _PF.PIXEL_FORMAT_RGB8)
        self.objects = []
        self.cloth = []
        self.water = self.surface = self.glass = None
        self.glass_eye = None
        self.fixed = []
        draws, images = parts(model)
        outside = sky(self.rig)
        try:
            floor = float(model.geom("floor").pos[2])
        except KeyError:
            floor = 0.
        eye = np.array([*PROBE[:2], floor+PROBE[2]])
        probe = surroundings(model, data, draws, images, self.rig, eye)
        self.probe = probe
        draws = self._prepare(model, data, draws, images, floor)
        self.textures = {"ibl": _texture(ctx, "ibl", probe), "sky": _texture(ctx, "ibl", outside)}
        scene.set_skybox(self.textures["sky"])
        self._fresnel()
        self._fill(model, data, draws, images)
        self._contact_shadows(model, data)
        self._light()

    def _prepare(self, model, data, draws, images, floor):
        """Fit scene detail to the preset and prepare screen-space optics."""
        self.sky_name = os.path.basename(self.rig.environment_image)
        self.optics = None
        if self.room:
            if self.kitchen:
                budget(draws, images, model, self.fast)
            if not self.fast:
                from .optics import Optics
                detail(draws, images, model)
                if not self.space:
                    self.optics = Optics(draws, floor, self.probe, self.scale, exposure=self.rig.exposure)
            if self.kitchen:
                from .studio import batch_stock
                draws = list(batch_stock(draws, data, articulated=True))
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
        for part in draws:
            material = rf.Material(color=part.color, roughness=part.rough,
                                   metallic=part.metal, emissive=max(part.emission, 0.))
            maps = part.maps
            if part.emission > 0 and "emissive" in maps:
                # A lit screen shows its own picture and reflects little.
                material.color = [.01, .01, .01, 1.]
                maps = {role: key for role, key in maps.items() if role != "color"}
            elif part.emission > 0:
                # Filament glows white unless a picture gives the color.
                tint = np.uint8(np.rint(255*np.clip([[part.color[:3]]], 0, 1)))
                maps = {**maps, "emissive": f"tint-{tint.tobytes().hex()}"}
                images[maps["emissive"]] = tint
            for role, key in maps.items():
                cache = (role, key)
                if cache not in self.textures:
                    self.textures[cache] = _texture(self.renderer.context, role, images[key])
                setattr(material, role+"_texture", self.textures[cache])
            glass = part.name.startswith("glass/") and self.room
            if glass:
                material.color = [.08, .16, .18, .78 if self.fast else .50]
                material.opacity_texture = self.textures["glass"]
            casts = "/fixture:horizon:" not in part.name
            if self.fast and self.kitchen and "/fixture:" in part.name:
                # Keep window, foliage, countertops and articulated shadows.
                # Tiny fittings and folded textiles retain their baked AO.
                casts &= part.name.split(":")[1] not in {
                    "crumb", "brass", "nickel", "dishcloth", "towel", "shoot", "chalk"}
            pane = "/fixture:pane:" in part.name
            mesh = _cut(part.mesh, images[part.maps["color"]]) if "color" in part.maps else part.mesh
            if "/fixture:ceiling:" in part.name:
                # Cover the top of the walls, or the sun leaks in where the edges meet.
                p, *rest = mesh
                mesh = (p+np.sign(p)*[.12, .12, 0.], *rest)
            draw = self._add(mesh, material, transparent=glass or pane, casts=casts and not pane)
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

    def _contact_shadows(self, model, data):
        self.contacts = self.base = None
        # Realistic uses scene shadow maps and GTAO; do not add a second,
        # hand-shaped dark overlay under the very same objects.
        if self.room and not (self.fast or self.realistic) and mj.mj_name2id(
                model, mj.mjtObj.mjOBJ_GEOM, "table") >= 0:
            self.contacts = contact.Contacts(model)
            self.contact_map = self._shadow(contact.plane(self.contacts.center, self.contacts.size),
                                            self.contacts.mask(data))[1]
            if mj.mj_name2id(model, mj.mjtObj.mjOBJ_CAMERA, "head_camera") >= 0:
                v = np.linspace(-.48, .48, 192)
                radius = np.hypot(v, v[:, None])
                mask = np.clip(1.2*np.exp(-(radius/.292)**4), 0, 1)
                self.base = self._shadow(contact.plane([0., 0., model.geom("floor").pos[2]],
                                                       [.48, .48]), (mask*255).astype("uint8"))[0]

    def _light(self):
        """The lamps, sun and sky that Cycles and the ray tracers use."""
        ctx, scene = self.renderer.context, self.renderer.scene("lab")
        self.lights = []

        def add(kind, power, color, position, direction, **kwargs):
            light = ctx.create_light(rf.LightParams(type=kind, intensity=WATT*power, color=list(color), **kwargs))
            light.set_active(True)
            light.set_pose(list(position), list(direction))
            scene.add_light(light)
            self.lights.append(light)

        for light in self.rig.lights:
            if light.kind == "sun":
                # Four times the sun's radius gives the soft edges Cycles has under a tree.
                add(rf.LightType.LIGHT_DIRECTIONAL, light.power, light.color, light.position, light.direction,
                    cast_shadow=True, bulb_radius=4*np.tan(light.angle/2), shadow_map_size=1024 if self.fast else 2048)
            else:
                # The cone stands in for the cosine of a flat lamp and for the opal's profile.
                add(rf.LightType.LIGHT_SPOT, intensity(light, 1.), light.color, light.position, light.direction,
                    range=12., cutoff=60. if light.ies else 89., softness=.55 if not light.ies else .9,
                    cast_shadow=not self.fast and light.kind != "rectangle", bulb_radius=max(light.size)/2, shadow_map_size=1024)
        add(rf.LightType.LIGHT_IMAGE, 1., [1.]*3, [0.]*3, [0., 0., -1.],
            texture=self.textures["ibl"], image_diffuse_scale=1.)

    def _mask_texture(self, pixels):
        ctx = self.renderer.context
        tex = ctx.create_texture(rf.TextureConfig(width=pixels.shape[1], height=pixels.shape[0],
                                                  format=_PF.PIXEL_FORMAT_R8))
        self._update_mask(tex, pixels)
        return tex

    def _shadow(self, mesh, pixels):
        tex = self._mask_texture(pixels)
        mat = rf.Material(color=[.001, .001, .001, .76], roughness=1.)
        mat.opacity_texture = tex
        self.textures[("contact", len(self.fixed))] = tex
        draw = self._add(mesh, mat, transparent=True)
        self.fixed.append(draw)
        return draw[0], tex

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
        for i, obj, _, _ in self.objects:
            obj.set_pose(data.geom_xpos[i], data.geom_xmat[i])
        for i, _, gpu, _ in self.cloth:
            _upload(self.renderer.context, _cloth_mesh(self.model, data, i), gpu)
        if self.contacts:
            mask = self.contacts.mask(data)
            if mask is not None:
                self._update_mask(self.contact_map, mask)
        if self.base is not None:
            x, y, _ = data.body("base_link").xpos
            self.base.set_pose([x, y, 0.], np.eye(3).ravel())
        i = self.model.camera(camera).id
        eye = data.cam_xpos[i]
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
        if self.optics and (not self.space or self.reflections):
            optics = self.optics.prepare(self.buffer, data, i, near, self.model.cam_fovy[i],
                                         self.surface)
        view = View("lab", "rgb", camera=cam, post_processing=True,
                    skybox=True, haze=False, shadows=True, reflections=self.reflections)
        # In these daylight views neither edge can be a cleared scanline.
        # Some Vulkan readbacks have a zero prefix even for a stationary
        # scene. Resubmit only the draw, with the same pose, masks and time.
        if self.space and camera in ("departure", "delivery", "observer", "garden",
                                     "approach", "threshold", "study", "hall"):
            _read_daylight(self.renderer, view, self.buffer, before_retry)
        else:
            self.renderer.render([view])
        # Sensor callers may retain an image across draws of another camera.
        if optics is not None:
            picture = Image.fromarray(self.optics.resolve(self.buffer, optics))
        else:
            picture = Image.fromarray(self.buffer).reduce(self.scale)
        return np.array(picture.filter(self.display))
