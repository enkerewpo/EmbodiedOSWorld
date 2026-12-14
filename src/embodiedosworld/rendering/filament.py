"""Retained MuJoCo Filament RGB scene. Classic supplies calibrated depth."""
import logging
import os

import mujoco as mj
from mujoco import mjrf as rf
from mujoco.rendering.filament.renderer import Renderer, View
import numpy as np
from PIL import Image

from .ibl import cubemap, studio_key
from . import contact, lightmap
from .export import _round_mesh
from .studio import LAMPS, PARK, SKY, STUDIO, SUN, detail, parts, real_room, modeled

_PF = rf.PixelFormat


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


def _texture(ctx, kind, pixels, bounce=False):
    if kind == "ibl":
        raw = cubemap(pixels, size=256 if pixels == STUDIO else 512, bounce=bounce)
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


def _options(fast, room=True, kitchen=False, space=None, *, realistic=False):
    # Configure a separate, empty model. These custom values belong only
    # to Studio and must never affect physics, depth or recorded models.
    text = {"cg.tone_mapping": "aces", "cg.output_color_space": "srgb",
            "shadows.type": "hard" if fast else "soft", "ao.quality": "high",
            "ao.upsampling": "high"}
    # Open tabletop scenes receive unobstructed sun and have no ceiling.
    numeric = {"cg.exposure": .82 if room else -1., "ao.enabled": int(not fast), "ao.radius": .15,
               "ao.power": 1.6, "ao.strength": 1. if room else 1.4, "ao.ssct": int(not fast),
               "aa.fxaa": 1}
    if kitchen:
        numeric.update({"cg.exposure": .43, "cg.contrast": 1.06, "ao.radius": .28,
                        "ao.power": 1.8, "ao.strength": 1.32})
    if space:
        numeric.update({"cg.exposure": .82 if space == "patio" else 1.19,
                        "cg.contrast": 1., "reflections.enabled": int(not fast),
                        "ao.strength": 1.05 if space == "patio" else 1.68})
    if realistic:
        # Keep highlights and material colors usable by a perception model.
        # Retain scene exposure, but use a neutral display transform without
        # a contrast grade, camera blur or history-dependent pixel effects.
        text.update({"cg.tone_mapping": "pbr_neutral", "ao.type": "ground_truth",
                     "ao.low_pass_filter": "high", "dithering.type": "none"})
        # Short-range ambient occlusion: distant walls must not act like
        # contact shadows. Bent normals also occlude glossy environment light.
        numeric.update({"cg.contrast": 1., "ao.radius": .14 if room else .075,
                        "ao.power": 1.25, "ao.strength": .9, "ao.bent_normals": 1,
                        "aa.tsaa": 0})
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
    lightmap.splash(draws, images, model)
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
        self.space = space = environments.layout(model)
        self.kitchen = kitchen = modeled(model)
        # Fast uses the baked HDR for gloss without tracing reflections
        # in screen space. Retain live reflections for the other scenes.
        self.reflections = not (kitchen and fast)
        self.settings = _options(fast, self.room, kitchen, space, realistic=self.realistic)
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
        draws, sky, probe = self._bake(model, data, draws, images)
        self.textures = {"ibl": _texture(ctx, "ibl", probe, bounce=self.room and not self.baked)}
        if self.room:
            self.textures["sky"] = (self.textures["ibl"] if sky == probe
                                    else _texture(ctx, "ibl", sky))
            scene.set_skybox(self.textures["sky"])
        self._fresnel()
        self._fill(model, data, draws, images)
        self._contact_shadows(model, data)
        self._light(model, data)

    def _bake(self, model, data, draws, images):
        """Apply baked light where there is some, and reduce the parts to what the preset can afford."""
        sky = STUDIO
        if self.room:
            from ..blocks.store import fetch
            try:
                sky = PARK if PARK.is_file() else fetch(SKY)
            except ValueError as error:
                logging.getLogger(__name__).warning("No picture of the sky, so an indoor one takes its place. %s", error)
        probe = sky
        self.sky_name = sky.name
        self.bake_key = None
        self.baked = False
        self.optics = None
        if self.room:
            floor = float(model.geom("floor").pos[2])
            path = None
            if (not self.fast or self.kitchen) and sky == PARK:
                path = lightmap.resolve(draws, images, data, floor)
            lightmap.apply(draws, images, path, space=self.space)
            if path:
                probe = path/"probe.hdr"
                self.bake_key = path.name
                self.baked = True
            if self.kitchen:
                budget(draws, images, model, self.fast)
            if not self.fast:
                from .optics import Optics
                detail(draws, images, model)
                if not self.space or (self.space != "patio" and self.baked):
                    self.optics = Optics(draws, floor, probe if self.baked else None,
                                         self.scale, space=self.space)
            if self.kitchen:
                from .studio import batch_stock
                draws = list(batch_stock(draws, data, articulated=True))
        return draws, sky, probe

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
                                   metallic=part.metal, emissive=part.glow)
            for role, key in part.maps.items():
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
            draw = self._add(part.mesh, material, transparent=glass or pane, casts=casts and not pane)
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

    def _light(self, model, data):
        from ..scenes import environments
        ctx, scene, fast, space = self.renderer.context, self.renderer.scene("lab"), self.fast, self.space
        self.lights = []
        floor = model.geom("floor").pos[2] if self.room else -.8

        def add(kind, power, color, position, direction, **kwargs):
            params = rf.LightParams(type=kind, intensity=power, color=color, **kwargs)
            light = ctx.create_light(params)
            light.set_active(True)
            light.set_pose(position, direction)
            scene.add_light(light)
            self.lights.append(light)

        # Studio uses illuminance for the directional light and luminous
        # flux for the spots. Match the Cycles source chromaticities, then
        # balance the visible sky independently of its diffuse contribution.
        sun = (156000, [1., .89, .73]) if self.room else (116000, [1., .91, .8])
        spot = (37000, [1., .84, .68]) if self.room else (54000, [1., .88, .76])
        direction, lamps = SUN, LAMPS
        if space:
            direction, lamps = environments.SUN, environments.lamps(space, model)
            sun = (108000 if space == "patio" else 252000, [1., .92, .79])
            spot = (environments.LUMENS, [1., .84, .66])
            if space != "patio":
                # Skylight on unbaked furniture and moving objects. The
                # receiver atlas already accounts for most of this fill.
                window, aim = [3.36, -.43, floor+1.65], [-1., .08, -.42]
                if any(model.site(i).name == "skylight" for i in range(model.nsite)):
                    window, aim = data.site("skylight").xpos.tolist(), data.site("skylight").xmat[2::3].tolist()
                add(rf.LightType.LIGHT_SPOT, 18000, [.76, .87, 1.], window, aim, range=5.6,
                    cutoff=78, softness=.8, cast_shadow=False, bulb_radius=.65)
            if space == "connected":
                add(rf.LightType.LIGHT_SPOT, 18000, [.76, .87, 1.],
                    [0., 1.80, floor+1.98], [0., -1., -.5], range=5.,
                    cutoff=78, softness=.8, cast_shadow=False, bulb_radius=.65)
        elif self.kitchen:
            from .patina import SUN as direction, DOWNLIGHTS as lamps
            sun = (131000, [1., .91, .69])
            spot = (5500, [1., .79, .59])
            # Broad sky source at the opening. Light falls off with distance
            # into the room instead of lifting the opposite wall uniformly.
            add(rf.LightType.LIGHT_SPOT, 66000, [.73, .85, 1.],
                [2.76, -.35, floor+1.77], [-1., .25, -.35], range=5.4,
                cutoff=78, softness=.75, cast_shadow=False, bulb_radius=.65)
            if not fast:
                for x, z in ((0, 1.45), (1.525, 1.45), (-1.6, 1.645)):
                    add(rf.LightType.LIGHT_SPOT, 3600, [1., .70, .43],
                        [x, 1.225, floor+z], [0., .22, -.975], range=.86,
                        cutoff=69, softness=.68, cast_shadow=False, bulb_radius=.07)
        bulb_radius = .025
        if self.realistic and not self.room:
            # The open workbench uses the bundled indoor panorama for gloss.
            # Use its luminous softboxes for the key too, instead of adding
            # the legacy warm sun and unrelated fill spots. One direct light
            # and the same HDR fill avoid a new per-frame lighting pass.
            direction, chromaticity, bulb_radius = studio_key(STUDIO)
            sun = (88000, chromaticity)
            lamps = ()
        add(rf.LightType.LIGHT_DIRECTIONAL, *sun,
            [3., -1., floor+2.], direction, cast_shadow=True, bulb_radius=bulb_radius,
            shadow_map_size=1024 if fast else 2048)
        for x, y, z in lamps:
            add(rf.LightType.LIGHT_SPOT, *spot,
                [x, y, floor+z], [0., 0., -1.], range=6., cutoff=63, softness=.5,
                cast_shadow=not fast and (not self.kitchen or y > -1.),
                bulb_radius=.12, shadow_map_size=512 if self.kitchen and not self.realistic else 1024)
        diffuse = .21 if self.kitchen else (.29 if self.room else .40)
        if space:
            # The indoor probe includes the ceiling and much less sky than
            # the park HDR. Keep this gain fixed across the open doorway.
            diffuse = .20 if space == "patio" else .16
        ibl = 25000 if self.room else 17800
        if space in ("connected", "apartment") and self.baked:
            # Preserve the bright windows in glossy reflections independently
            # of the diffuse contribution of the interior probe.
            ibl = 24000
        add(rf.LightType.LIGHT_IMAGE, ibl, [1.]*3, [0.]*3, [0., 0., -1.],
            texture=self.textures["ibl"], image_diffuse_scale=diffuse)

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
                    skybox=self.room, haze=False, shadows=True, reflections=self.reflections)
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
            return self.optics.resolve(self.buffer, optics)
        if self.scale == 1:
            return self.buffer.copy()
        return np.array(Image.fromarray(self.buffer).reduce(self.scale))
