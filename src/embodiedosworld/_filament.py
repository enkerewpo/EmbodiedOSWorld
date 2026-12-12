"""Retained MuJoCo Filament RGB scene. Classic supplies calibrated depth."""
from pathlib import Path

import mujoco as mj
from mujoco import mjrf as rf
from mujoco.rendering.filament.renderer import Renderer, View
import numpy as np
from PIL import Image

from ._ibl import cubemap
from .export import _geometry, _appearance, _pixels, _texture_id

ASSETS = Path(__file__).with_name("render_assets")
WOOD = "wood_table_001_{}_1k.jpg"
HDR = ASSETS / "brown_photostudio_02_1k.hdr"
_PF = rf.PixelFormat


def _upload(ctx, mesh, gpu=None):
    p, n, uv, f = mesh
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
        index_type=rf.IndexType.INDEX_TYPE_U32,
    )
    buf = rf.MeshData(compute_bounds=True)
    buf.set_vertices(cfg, b"".join(a.astype(np.float32).tobytes() for a in (p, n, uv)))
    buf.set_indices(cfg, f.astype(np.uint32).tobytes())
    if gpu is None:
        gpu = ctx.create_mesh(cfg)
    gpu.upload(buf)
    return gpu


def _texture(ctx, kind, pixels=None, *, linear=False):
    if kind == "ibl":
        raw = cubemap(HDR)
        cfg = rf.TextureConfig(
            width=len(raw),
            height=0,
            format=_PF.PIXEL_FORMAT_KTX,
            sampler_type=rf.SamplerType.TEXTURE_CUBE,
        )
    else:
        im = Image.open(ASSETS / WOOD.format(kind)) if pixels is None else Image.fromarray(pixels)
        im = im.convert("RGB")
        raw = im.tobytes()
        cfg = rf.TextureConfig(
            width=im.width,
            height=im.height,
            format=_PF.PIXEL_FORMAT_RGB8,
            color_space=(
                rf.ColorSpace.COLORSPACE_SRGB if kind == "diff" or (pixels is not None and not linear)
                else rf.ColorSpace.COLORSPACE_LINEAR
            ),
        )
    tex = ctx.create_texture(cfg)
    data = rf.TextureData()
    data.set_image(raw)
    tex.upload(data)
    return tex


def _mesh(m, i):
    p, f, n, uv = _geometry(m, i)
    if n is None:  # plane
        n = np.tile([0., 0., 1.], (len(p), 1))
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-10)
    if uv is None:
        uv = np.zeros((len(p), 2))
    return p, n, uv, np.asarray(f).reshape(-1, 3)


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


class Filament:
    def __init__(self, model, data, width=640, height=480):
        self.model = model
        ctx = rf.Context(rf.ContextConfig(graphics_api=rf.GraphicsApi.GRAPHICS_API_VULKAN))
        self.renderer = Renderer(ctx)
        scene = self.renderer.scene("lab")
        scene.set_msaa(4)
        self.buffer = np.empty((height, width, 3), np.uint8)
        self.renderer.target("rgb", self.buffer, _PF.PIXEL_FORMAT_RGB8)
        self.objects = []
        self.cloth = []
        self.water = self.surface = None
        self.textures = {k: _texture(ctx, k) for k in ["diff", "nor_gl", "rough", "ibl"]}
        visible = mj.MjvOption()
        for i in range(model.ngeom):
            if not visible.geomgroup[model.geom_group[i]]:
                continue
            rgba, rough, metal = _appearance(model, i)
            if rgba[3] <= 0:
                continue
            material = rf.Material(color=rgba, roughness=rough, metallic=metal)
            tex = _texture_id(model, i)
            if tex >= 0:
                if tex not in self.textures:
                    self.textures[tex] = _texture(ctx, tex, _pixels(model, tex))
                material.color_texture = self.textures[tex]
                orm = model.mat_texid[model.geom_matid[i], mj.mjtTextureRole.mjTEXROLE_ORM]
                if orm >= 0:
                    if orm not in self.textures:
                        self.textures[orm] = _texture(ctx, orm, _pixels(model, orm), linear=True)
                    material.orm_texture = self.textures[orm]
            elif model.geom(i).name == "table":
                material.color = [1., 1., 1., 1.]
                material.color_texture = self.textures["diff"]
                material.normal_texture = self.textures["nor_gl"]
                material.roughness = 1.0
                material.roughness_texture = self.textures["rough"]
            self.objects.append((i, *self._add(_mesh(model, i), material)))
        for i in range(model.nflex):
            if not visible.flexgroup[model.flex_group[i]]:
                continue
            material = rf.Material(color=model.flex_rgba[i], roughness=.85)
            self.cloth.append((i, *self._add(_cloth_mesh(model, data, i), material)))
        self.lights = []
        for position, power, color in [
            ([1.5, -1.4, 2.1], 115000, [0.90, 0.95, 1.0]),
            ([-0.6, 1.0, 2.4], 75000, [1.0, 0.92, 0.81]),
            ([0.6, 0.2, -1.3], 21000, [1.0, 0.9, 0.80]),
        ]:
            params = rf.LightParams(
                type=rf.LightType.LIGHT_POINT,
                color=color,
                intensity=power * 0.95,
                range=8.0,
                cast_shadow=False,
                bulb_radius=0.4,
            )
            light = ctx.create_light(params)
            light.set_active(True)
            light.set_pose(position, [0.0, 0.0, -1.0])
            scene.add_light(light)
            self.lights.append(light)
        # Four shadow maps sample a rectangular light near the window.
        for x, y in [(-1.1, -0.9), (-0.62, -0.9), (-1.1, -0.44), (-0.62, -0.44)]:
            params = rf.LightParams(
                type=rf.LightType.LIGHT_SPOT,
                color=[1.0, 0.96, 0.91],
                intensity=51000,
                range=6.0,
                cutoff=48,
                softness=0.4,
                cast_shadow=True,
                bulb_radius=0.22,
                shadow_map_size=1024,
            )
            light = ctx.create_light(params)
            light.set_active(True)
            light.set_pose([x, y, 2.0], [0.4 - x, -y, -1.8])
            scene.add_light(light)
            self.lights.append(light)
        for params in [
            rf.LightParams(
                type=rf.LightType.LIGHT_DIRECTIONAL,
                color=[1.0, 0.95, 0.87],
                intensity=25500,
                cast_shadow=True,
                bulb_radius=0.14,
                softness=0.5,
                shadow_map_size=2048,
            ),
            rf.LightParams(
                type=rf.LightType.LIGHT_IMAGE,
                texture=self.textures["ibl"],
                intensity=13000,
                image_diffuse_scale=1.0,
            ),
        ]:
            light = ctx.create_light(params)
            light.set_active(True)
            if params.type == rf.LightType.LIGHT_DIRECTIONAL:
                light.set_pose([-1.0, -0.4, 2.0], [0.62, 0.32, -1.0])
            scene.add_light(light)
            self.lights.append(light)

    def _add(self, mesh, material):
        ctx = self.renderer.context
        gpu = _upload(ctx, mesh)
        obj = ctx.create_renderable(rf.RenderableParams(cast_shadow=True, receive_shadow=True))
        obj.set_mesh(gpu, 0, mesh[-1].size)
        obj.set_material(material)
        obj.set_pose(np.zeros(3), np.eye(3).ravel())
        self.renderer.scene("lab").add_renderable(obj)
        return obj, gpu, material

    def _liquid(self, liquid):
        # Surface nets change topology. Replace the previous draw, including
        # when the new frame is empty, so vanished droplets leave no ghosts.
        surface = None if liquid is None else liquid.mesh()
        if surface is self.surface:
            return
        self.surface = surface
        if self.water is not None:
            self.renderer.scene("lab").remove_renderable(self.water[0])
            self.water = None
        if surface is not None:
            p, n, f = surface
            if len(f):
                material = rf.Material(color=[.07, .55, .86, .7], roughness=.055)
                self.water = self._add((p, n, np.zeros((len(p), 2)), f), material)

    def render(self, data, camera, liquid=None):
        for i, obj, _, _ in self.objects:
            obj.set_pose(data.geom_xpos[i], data.geom_xmat[i])
        for i, _, gpu, _ in self.cloth:
            _upload(self.renderer.context, _cloth_mesh(self.model, data, i), gpu)
        self._liquid(liquid)
        i = self.model.camera(camera).id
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
        self.renderer.render([View("lab", "rgb", camera=cam, post_processing=True,
                                   skybox=False, haze=False, shadows=True, reflections=True)])
        # Sensor callers may retain an image across draws of another camera.
        return self.buffer.copy()
