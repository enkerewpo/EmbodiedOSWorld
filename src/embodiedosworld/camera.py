"""Pinhole RGB-D. Optical axes are right, down, forward."""
import sys

import mujoco as mj
import numpy as np


def _renderer(model):
    try:
        return mj.Renderer(model, height=480, width=640)
    except RuntimeError:
        if sys.platform != "darwin":
            raise
        return _software_renderer(model)


def _software_renderer(model):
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
        return mj.Renderer(model, height=480, width=640)


def _pose(obj):
    T = np.eye(4)
    T[:3, :3] = obj.xmat.reshape(3, 3)
    T[:3, 3] = obj.xpos
    return T


def point_cloud(depth, K, T=None):
    """Organized XYZ in camera coordinates, or transformed by T."""
    v, u = np.indices(depth.shape)
    xyz = np.stack(((u-K[0, 2])*depth/K[0, 0], (v-K[1, 2])*depth/K[1, 1], depth), axis=-1)
    return xyz if T is None else xyz @ T[:3, :3].T + T[:3, 3]


class Camera:
    width, height = 640, 480

    def __init__(self, sim, name):
        self._sim = sim
        self.name = name
        fovy = sim.model.camera(name).fovy[0]
        f = .5*self.height / np.tan(np.deg2rad(fovy)/2)
        self.K = np.array([[f, 0, (self.width-1)/2], [0, f, (self.height-1)/2], [0, 0, 1]])
        self.distortion = np.zeros(5)

    @property
    def T_world_camera(self):
        return _pose(self._sim.data.camera(self.name)) @ np.diag([1, -1, -1, 1])

    @property
    def T_base_camera(self):
        base = _pose(self._sim.data.body(self._sim.robot.base))
        return np.linalg.inv(base) @ self.T_world_camera

    def render(self, depth=False):
        sim = self._sim
        if sim._renderer is None:
            sim._renderer = _renderer(sim.model)
        r = sim._renderer
        r.update_scene(sim.data, camera=self.name)
        if depth:
            # Renderer already inverts the reverse-Z buffer to metric axial depth.
            r.enable_depth_rendering()
        else:
            r.disable_depth_rendering()
        return r.render()

    def capture(self):
        return self.render(), self.render(depth=True), self.K.copy(), self.T_world_camera
