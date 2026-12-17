"""Pinhole RGB-D. Optical axes are right, down, forward."""
from functools import cache
from contextlib import nullcontext
import logging
import os
import platform
import subprocess
import sys
import threading
import time

import mujoco as mj
import numpy as np

from .robot import Picture

def _wsl2():
    return sys.platform == "linux" and "microsoft" in platform.release().lower()


def _filament_api():
    if os.environ.get("EOW_RENDER_PROFILE") == "nogpu" and sys.platform == "linux":
        return "vulkan"
    # WSLg exposes hardware OpenGL via the Windows host's D3D driver.
    default = "opengl" if sys.platform == "darwin" or _wsl2() else "vulkan"
    api = os.environ.get("EOW_FILAMENT_API", default)
    if api not in {"opengl", "vulkan"}:
        raise ValueError("EOW_FILAMENT_API must be opengl or vulkan")
    return api


BACKEND = _filament_api()


def _room(model):
    """Space for every geom and the cloth. The default of 10000 leaves things out of a large street."""
    return 10000 + model.ngeom


def _classic(model, width=640, height=480):
    try:
        return mj.Renderer(model, height=height, width=width, max_geom=_room(model))
    except RuntimeError:
        if sys.platform != "darwin":
            raise
        return _software_renderer(model, width, height)


def _in_view(model, data, camera, aspect):
    """The geoms whose bounding sphere reaches into the picture. A plane has no sphere and always counts."""
    i = model.camera(camera).id
    x, y, z = ((data.geom_xpos-data.cam_xpos[i]) @ data.cam_xmat[i].reshape(3, 3)).T
    radius = np.where(model.geom_rbound > 0, model.geom_rbound, np.inf)
    up = np.tan(np.deg2rad(model.cam_fovy[i])/2)
    side = up*aspect
    return ((z < radius) & (np.abs(x)+z*side < radius*np.hypot(1, side))
            & (np.abs(y)+z*up < radius*np.hypot(1, up)))


def _classic_info():
    """Record the GL provider once, while the newly created Classic context is current."""
    from mujoco.rendering.classic import gl_context
    context = getattr(gl_context, "GLContext", None)
    provider = context.__module__.split(".")[-1] if context else None
    device = None
    if provider in ("egl", "osmesa"):
        # These two contexts already depend on PyOpenGL. EGL alone does not imply a GPU.
        try:
            from OpenGL import GL
            name = GL.glGetString(GL.GL_RENDERER)
            if name:
                device = name.decode("utf-8", errors="replace")
        except Exception:
            logging.getLogger(__name__).debug("GL renderer query unavailable", exc_info=True)
    elif sys.platform == "win32":
        try:
            from ctypes import WinDLL, c_char_p
            gl = WinDLL("opengl32").glGetString
            gl.restype = c_char_p
            name = gl(0x1F01)  # GL_RENDERER
            if name:
                device = name.decode("utf-8", errors="replace")
        except OSError:
            logging.getLogger(__name__).debug("WGL renderer query unavailable", exc_info=True)
    return dict(classic_context=provider, classic_device=device)


def _software_renderer(model, width, height):
    # CGL can lack a WindowServer connection in a headless macOS session.
    import ctypes as ct
    from unittest.mock import patch
    from mujoco.cgl import GLContext, cgl
    from mujoco.rendering.classic import gl_context

    class SoftwareContext(GLContext):
        def __init__(self, width, height):
            attrs = (ct.c_int * 3)(cgl.CGLPixelFormatAttribute.CGLPFARendererID,
                                    0x00020400, 0)  # kCGLRendererGenericFloatID
            self._pix = cgl.CGLPixelFormatObj()
            self._context = cgl.CGLContextObj()
            cgl.CGLChoosePixelFormat(attrs, ct.byref(self._pix), ct.byref(cgl.GLint()))
            cgl.CGLCreateContext(self._pix, 0, ct.byref(self._context))

    with patch.object(gl_context, "GLContext", SoftwareContext):
        return mj.Renderer(model, height=height, width=width, max_geom=_room(model))


_main_helps = threading.Event()


def wait(done, seconds=float("inf")):
    """Wait on the main thread while another one draws. On a Mac, only the main thread can create a surface to draw on."""
    if sys.platform != "darwin":
        done.wait(None if seconds == float("inf") else seconds)
        return
    from ctypes import CDLL, c_bool, c_double, c_void_p
    system = CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    system.CFRunLoopRunInMode.argtypes = c_void_p, c_double, c_bool
    mode = c_void_p.in_dll(system, "kCFRunLoopDefaultMode")
    _main_helps.set()
    end = time.monotonic()+seconds
    try:
        while not done.wait(.005) and time.monotonic() < end:
            system.CFRunLoopRunInMode(mode, .05, False)
    finally:
        _main_helps.clear()


def _would_hang():
    return (sys.platform == "darwin" and not _main_helps.is_set()
            and threading.current_thread() is not threading.main_thread())


@cache
def _filament_error(cpu_drivers=None):
    """A failed native driver initialization can abort instead of raising."""
    probe = """
from embodiedosworld.camera import BACKEND
import mujoco as mj
from mujoco import mjrf as rf
ctx = rf.Context(rf.ContextConfig(graphics_api=getattr(rf.GraphicsApi, 'GRAPHICS_API_' + BACKEND.upper())))
info = mj.MjrRendererInfo()
ctx.get_renderer_info(info)
assert info.backend == BACKEND, info.backend
"""
    try:
        result = subprocess.run([sys.executable, "-c", probe], capture_output=True,
                                text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    if result.returncode:
        return f"{BACKEND} probe exited {result.returncode} {result.stderr.strip()[-300:]}"
    return None


def _water_rgb(rgb, depth, camera, fovy, mesh):
    """Composite surface triangles on a classic RGB frame, leaving depth untouched."""
    _water_surface(depth, camera, fovy, mesh, rgb=rgb)


def _water_surface(depth, camera, fovy, mesh, *, near=0., rgb=None):
    """Return axial first hits on liquid or stock. Optionally shade the same hits."""
    vertices, normals, faces = mesh
    height, width = depth.shape
    local = (vertices - camera.xpos) @ camera.xmat.reshape(3, 3) * [1, -1, -1]
    # Reject faces crossing the eye plane before perspective division.
    faces = faces[(local[faces, 2] > 1e-5).all(axis=1) & (local[faces, 2] >= near).any(axis=1)]
    if not len(faces):
        return depth
    z = local[faces, 2]
    focal = height / (2 * np.tan(np.deg2rad(fovy)/2))
    xy = local[faces, :2] * (focal/z[..., None]) + [(width-1)/2, (height-1)/2]
    lo = np.ceil(xy.min(axis=1)).clip([0, 0], [width, height]).astype(int)
    hi = np.floor(xy.max(axis=1)).clip([-1, -1], [width-1, height-1]).astype(int)
    sizes = np.maximum(hi-lo+1, 0)
    counts = sizes.prod(axis=1)
    # Rasterize in bounded batches, including when the wrist is very close.
    starts = np.r_[0, counts.cumsum()]
    nearest = depth.copy()
    if rgb is not None:
        light = (.4 + .6 * np.abs(normals @ [-.5, -.5, .707]))[faces]
        shade = np.zeros_like(depth)
    first = 0
    while first < len(faces):
        last = min(len(faces), starts.searchsorted(starts[first]+width*height))
        idx = np.repeat(np.arange(first, last), counts[first:last])
        offset = np.arange(starts[first], starts[last]) - starts[idx]
        first = last
        x = lo[idx, 0] + offset % sizes[idx, 0]
        y = lo[idx, 1] + offset // sizes[idx, 0]
        a, b, c = xy[idx].transpose(1, 2, 0)
        u, v, w = b-a, c-a, np.array([x, y])-a
        det = u[0]*v[1] - u[1]*v[0]
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (w[0]*v[1] - w[1]*v[0])/det
            t = (u[0]*w[1] - u[1]*w[0])/det
            keep = (s >= 0) & (t >= 0) & (s+t <= 1)
        x, y, idx, s, t = x[keep], y[keep], idx[keep], s[keep], t[keep]
        weights = np.column_stack([1-s-t, s, t])/z[idx]
        distance = (1 / weights.sum(axis=1)).astype(depth.dtype)
        distance[distance < near] = np.inf
        np.minimum.at(nearest, (y, x), distance)
        if rgb is None:
            continue
        visible = distance == nearest[y, x]
        intensity = (weights[visible] * light[idx[visible]]).sum(axis=1) * distance[visible]
        shade[y[visible], x[visible]] = intensity
    if rgb is not None:
        hit = nearest < depth
        rgb[hit] = .37*rgb[hit] + .63*shade[hit, None]*[44, 180, 250]
    return nearest


class _Renderer:
    """Own the retained observation renderer for a simulation."""

    def __init__(self, model, data, classic=False, size=(640, 480)):
        from .rendering.rt_config import resolve_render_config
        from .rendering.studio import modeled

        self.modeled = modeled(model)
        self.size = size
        config = resolve_render_config()
        self.profile = config.profile
        self.requested = config.renderer
        self.classic_only = classic
        self.model = model
        self.classic = self.filament = self.rt = None
        self.sky_level = 1.
        self.classic_info = {}
        self.rt_backend = None
        if config.renderer in ("raytrace", "ovrtx"):
            if classic:
                raise ValueError(f"{config.profile} does not support a domain or camera_width override")
            try:
                self.rt_backend, self.rt = self._create_rt(config, model, data, size)
            except (ImportError, OSError, RuntimeError) as error:
                raise ValueError(f"{config.profile} / {config.backend or 'auto'} unavailable: {error}") from error
            return
        if config.profile in ("gpu-fast", "gpu-pbr") and classic:
            raise ValueError(f"{config.profile} does not support a domain or camera_width override")
        mode = "classic" if classic else self.requested
        preset = config.quality
        if preset == "realistic" and mode != "filament":
            raise ValueError("Realistic RGB requires EOW_RENDERER=filament without a domain or camera_width override")
        if mode not in ("auto", "filament", "classic"):
            raise ValueError("EOW_RENDERER must be auto, filament or classic")
        if mode != "classic":
            from .rendering.rt_config import nogpu_vulkan_environment
            scope = nogpu_vulkan_environment() if self.profile == "nogpu" else nullcontext(True)
            with scope as available:
                if not available:
                    error = "nogpu lavapipe driver is no longer available"
                elif _would_hang():
                    error = "On a Mac, Filament needs the main thread"
                elif self.profile == "nogpu":
                    # Do not reuse a GPU probe result for a different CPU ICD.
                    drivers = tuple(os.environ.get(key) for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES"))
                    error = _filament_error(drivers)
                else:
                    error = _filament_error()
                if not error:
                    try:
                        from .rendering.filament import Filament
                        self.filament = Filament(model, data, *self.size, preset=preset)
                    except (ImportError, OSError, RuntimeError) as exc:
                        self.filament = None
                        if isinstance(exc, OSError) and self.profile != "nogpu":
                            raise
                        if mode == "filament" and self.profile != "nogpu":
                            raise
                        error = str(exc)
                if error:
                    if mode == "filament" and self.profile != "nogpu":
                        raise RuntimeError(error)
                    logging.getLogger(__name__).warning("%s. Using classic RGB-D.", error)

    @staticmethod
    def _create_rt(config, model, data, size):
        selected = config.backend or "auto"
        if selected == "auto":
            from .rendering.rt_config import require_rt_backend
            selected = require_rt_backend(config).selected
        if selected == "ovrtx":
            if _wsl2():
                raise ValueError("OVRTX is only supported on native Linux; WSL2 may use vulkan-rt when available")
            from .rendering.ovrtx_backend import OvrTxRenderer
            if config.profile == "pathtrace-reference":
                return selected, OvrTxRenderer(model, data, *size, offline=True)
            return selected, OvrTxRenderer(model, data, *size)
        if config.profile == "pathtrace-reference":
            raise ValueError("pathtrace-reference requires the OVRTX PathTracing backend")
        if selected == "metal-rt":
            from .rendering.metal_rt_backend import MetalRenderer
            factory = MetalRenderer
        elif selected == "vulkan-rt":
            from .rendering.vulkan_backend import VulkanRenderer
            factory = VulkanRenderer
        else:
            raise ValueError(f"No native hardware RT backend selected: {selected}")
        return selected, factory(model, data, *size)

    def _classic_sky(self):
        """Darken Classic's painted sky with the rest of the scene."""
        from .scenes.light import get
        control = get(self.model)
        level = control.classic_level if control is not None else 1.
        if level == self.sky_level:
            return
        model = self.model
        if self.classic._gl_context:
            self.classic._gl_context.make_current()
        for tex in np.flatnonzero(model.tex_type == mj.mjtTexture.mjTEXTURE_SKYBOX):
            start = model.tex_adr[tex]
            data = model.tex_data[start:start+model.tex_height[tex]*model.tex_width[tex]*model.tex_nchannel[tex]]
            painted = data.copy()
            data[:] = painted*level**3
            mj.mjr_uploadTexture(model, self.classic._mjr_context, tex)
            data[:] = painted
        self.sky_level = level

    def _classic_scene(self, data, name, depth=False):
        if self.classic is None:
            if self.profile == "nogpu" and sys.platform == "darwin":
                self.classic = _software_renderer(self.model, *self.size)
                self.classic_info = dict(classic_context="cgl-software", classic_device="CGL software")
            else:
                self.classic = _classic(self.model, *self.size)
                self.classic_info = _classic_info()
            if self.profile == "nogpu" and sys.platform != "darwin":
                device = (self.classic_info.get("classic_device") or "").lower()
                software = ("llvmpipe", "softpipe", "swrast", "software", "gdi generic")
                if self.classic_info.get("classic_context") != "osmesa" and not any(
                        name in device for name in software):
                    self.classic.close()
                    self.classic = None
                    hint = "install OSMesa" if sys.platform == "linux" else "configure Mesa software OpenGL"
                    raise ValueError(f"nogpu could not verify software OpenGL; {hint} and retry")
            if _wsl2() and self.profile in ("gpu-fast", "gpu-pbr"):
                from .rendering.rt_config import is_software_device
                device = self.classic_info.get("classic_device")
                if not device or is_software_device(device):
                    self.classic.close()
                    self.classic = None
                    raise ValueError(f"{self.profile} could not verify WSLg GPU OpenGL; got {device!r}. "
                                     "Update the Windows GPU driver and WSL, or select nogpu.")
        if not depth:
            self._classic_sky()
            self.classic.update_scene(data, camera=name)
            return self.classic
        # Depth has no shadows or reflections, so leave out what the camera cannot see.
        groups = self.model.geom_group.copy()
        try:
            self.model.geom_group[~_in_view(self.model, data, name, self.size[0]/self.size[1])] = mj.mjNGROUP-1
            self.classic.update_scene(data, camera=name)
        finally:
            self.model.geom_group[:] = groups
        return self.classic

    def render(self, sim, name, depth):
        if self.rt is not None:
            return self.render_rgbd(sim, name)[int(depth)]
        if not depth and self.filament is not None:
            return self.filament.render(sim.data, name, getattr(sim, "liquid", None))
        r = self._classic_scene(sim.data, name, depth)
        liquid = getattr(sim, "liquid", None)
        near = self.model.vis.map.znear*self.model.stat.extent if self.modeled else 0.
        if depth:
            r.enable_depth_rendering()
            stock = r.render()
            if self.modeled and liquid is not None:
                return _water_surface(stock, sim.data.camera(name), self.model.camera(name).fovy[0],
                                      liquid.mesh(), near=near)
            return stock
        r.disable_depth_rendering()
        rgb = r.render()
        if liquid is not None:
            r.enable_depth_rendering()
            _water_surface(r.render(), sim.data.camera(name), self.model.camera(name).fovy[0],
                           liquid.mesh(), near=near, rgb=rgb)
        return rgb

    def render_rgbd(self, sim, name):
        """Paired observation, including native synchronized depth for RT."""
        if self.rt is not None:
            return self.render_rt_views(sim, (name,))[name]
        liquid = getattr(sim, "liquid", None)
        if self.filament is not None or not self.modeled or liquid is None:
            return self.render(sim, name, False), self.render(sim, name, True)
        r = self._classic_scene(sim.data, name)
        r.disable_depth_rendering()
        rgb = r.render()
        r.enable_depth_rendering()
        rgb_stock = r.render()
        near = self.model.vis.map.znear*self.model.stat.extent
        camera, fovy = sim.data.camera(name), self.model.camera(name).fovy[0]
        mesh = liquid.mesh()
        surface = _water_surface(rgb_stock, camera, fovy, mesh, near=near, rgb=rgb)
        # Keep the independent depth draw: a driver can return different bits
        # after a scene update. Reuse the CPU raster only if its inputs agree.
        r = self._classic_scene(sim.data, name)
        r.enable_depth_rendering()
        stock = r.render()
        if not np.array_equal(rgb_stock.view(np.uint32), stock.view(np.uint32)):
            surface = _water_surface(stock, camera, fovy, mesh, near=near)
        return rgb, surface

    def render_rt_views(self, sim, names):
        if getattr(sim, "liquid", None) is not None:
            raise ValueError("realtime-rt does not yet support dynamic liquid surfaces")
        # The SDK batches all sensor cameras at one committed scene ordinal.
        try:
            result = (self.rt.render_views(sim.data, names) if len(names) > 1
                      else {names[0]: self.rt.render_rgbd(sim.data, names[0])})
        except (ImportError, OSError, RuntimeError) as error:
            raise ValueError(f"{self.rt_backend} observation failed: {error}") from error
        h, w = self.size[1], self.size[0]
        checked = {}
        for name in names:
            rgb, depth = result[name]
            if rgb.shape != (h, w, 3) or rgb.dtype != np.uint8 or depth.shape != (h, w):
                raise ValueError(f"Invalid RGB-D shape or type for {name}")
            if depth.dtype.kind != "f" or np.isnan(depth).any() or (depth < 0).any():
                raise ValueError(f"Invalid axial depth for {name}")
            # NVIDIA's distance AOV uses +inf for misses. Camera archives use
            # zero for invalid depth and otherwise retain metric axial values.
            depth = np.ascontiguousarray(depth, dtype=np.float32)
            if np.isinf(depth).any():
                depth = np.where(np.isfinite(depth), depth, np.float32(0))
            checked[name] = np.ascontiguousarray(rgb), depth
        return checked

    def close(self):
        if self.rt is not None:
            self.rt.close()
            self.rt = None
        if self.classic is not None:
            self.classic.close()
            self.classic = None
        if self.filament is not None:
            self.filament = None
            # On NVIDIA, destruction of the Filament context may terminate
            # the EGL display cached by mujoco.egl across classic renderers.
            # eglInitialize is idempotent if the display is still live.
            egl = sys.modules.get("mujoco.egl")
            if egl is not None and egl.EGL_DISPLAY is not None:
                egl.EGL.eglInitialize(egl.EGL_DISPLAY, None, None)


def _pose(obj):
    T = np.eye(4)
    T[:3, :3] = obj.xmat.reshape(3, 3)
    T[:3, 3] = obj.xpos
    return T


class Camera:
    width, height = 640, 480

    def __init__(self, sim, name):
        self._sim = sim
        if getattr(sim, "camera_width", None) is not None:
            self.width, self.height = sim.camera_width, sim.camera_width * 3 // 4
        self.name = name
        fovy = sim.model.camera(name).fovy[0]
        f = .5*self.height / np.tan(np.deg2rad(fovy)/2)
        self.K = np.array([[f, 0, (self.width-1)/2], [0, f, (self.height-1)/2], [0, 0, 1]])
        self.distortion = np.zeros(5)

    @property
    def T_world_camera(self):
        """Pose of the camera in the world, as a 4 x 4 matrix."""
        return _pose(self._sim.data.camera(self.name)) @ np.diag([1, -1, -1, 1])

    @property
    def T_base_camera(self):
        """Pose of the camera in the base frame of the robot, as a 4 x 4 matrix."""
        base = _pose(self._sim.data.body(self._sim.robot.base))
        return np.linalg.inv(base) @ self.T_world_camera

    def _renderer(self):
        sim = self._sim
        if sim._renderer is None:
            if getattr(sim, "liquid", None) is not None and os.environ.get("EOW_RENDER_PROFILE") in (
                "realtime-rt", "pathtrace-reference"):
                raise ValueError("Hardware RT does not yet support dynamic liquid surfaces")
            classic = bool(getattr(sim, "domain", None) or getattr(sim, "camera_width", None))
            sim._renderer = _Renderer(sim.model, sim.data, classic, (self.width, self.height))
        return sim._renderer

    def render(self, depth=False):
        """The color picture, or the depth in meters along the optical axis."""
        return self._renderer().render(self._sim, self.name, depth)

    def render_rgbd(self):
        """Paired RGB and axial depth from the same simulation state."""
        return self._renderer().render_rgbd(self._sim, self.name)

    @staticmethod
    def render_group(cameras):
        """Capture one simulation instant; submit the RT views as one native batch."""
        cameras = tuple(cameras)
        if not cameras:
            return {}
        sim = cameras[0]._sim
        if any(camera._sim is not sim for camera in cameras):
            raise ValueError("Cannot batch cameras from different simulations")
        renderer = cameras[0]._renderer()
        if renderer.rt is not None:
            return renderer.render_rt_views(sim, tuple(camera.name for camera in cameras))
        return {camera.name: camera.render_rgbd() for camera in cameras}

    def render_profile(self):
        """Report the shared renderer after its first draw, without creating a GL context."""
        renderer = self._sim._renderer
        if renderer is None:
            raise RuntimeError("Render a frame before requesting its profile")
        if renderer.rt is not None:
            backend = renderer.rt_backend
            return (dict(rgb=backend, depth=backend) | renderer.rt.render_profile()
                    | dict(profile=renderer.profile, requested=renderer.requested, backend=backend,
                           width=self.width, height=self.height))
        filament = renderer.filament
        profile = dict(requested=renderer.requested, classic_only=renderer.classic_only,
                       rgb="classic" if filament is None else "filament",
                       width=self.width, height=self.height, depth="classic", **renderer.classic_info)
        if renderer.profile is not None:
            profile["profile"] = renderer.profile
        if renderer.profile == "nogpu":
            profile["software"] = True
            profile["software_backend"] = "lavapipe" if filament is not None else "classic"
        if renderer.profile == "nogpu" and "llvmpipe" in (profile.get("classic_device") or "").lower():
            if threads := os.environ.get("LP_NUM_THREADS"):
                profile["llvmpipe_threads"] = int(threads) if threads.isdecimal() else threads
        if renderer.modeled and getattr(self._sim, "liquid", None) is not None:
            profile["depth"] = "classic+liquid"
        if filament is not None:
            profile.update(api=filament.api, filament_device=filament.device, quality=filament.preset,
                           msaa=filament.msaa, scale=filament.scale, sky=filament.sky_name,
                           optics=bool(filament.optics and filament.optics.lib))
        return profile

    def capture(self):
        """Color, depth and calibration as a `Picture` in the world frame."""
        rgb, depth = self.render_rgbd()
        return Picture(rgb, depth, self.K.copy(), self.T_world_camera, "world")
