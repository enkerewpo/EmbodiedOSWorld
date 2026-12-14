"""RGB-only screen-space optics for Studio's fixed material interface."""
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from functools import lru_cache
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from scipy.ndimage import gaussian_filter

from .ibl import _radiance
from .lightmap import PROBE
from ..scenes.furniture import VARNISH


@lru_cache
def _library():
    # As for the liquid solver, keep native build products out of the package.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=sys.platform == "win32") as tmp:
        path = Path(tmp) / "optics.so"
        try:
            subprocess.run([os.getenv("CXX", "c++"), "-std=c++17", "-O3", "-shared",
                            "-static" if sys.platform == "win32" else "-fPIC",
                            Path(__file__).with_name("optics.cpp"), "-o", path], check=True)
            lib = ct.CDLL(str(path))
        except (OSError, subprocess.CalledProcessError):
            logging.getLogger(__name__).warning(
                "C++17 compiler unavailable. Using Studio reflections and transparent surfaces.")
            return None
    lib.project_scene.argtypes = ([ct.c_int]*2 + [ct.c_float]*2 + [ct.c_int]*2
                                  + [ct.c_void_p]*10)
    lib.project_scene.restype = ct.c_int
    lib.resolve.argtypes = [ct.c_int, ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_void_p,
                            ct.c_int, ct.c_int, ct.c_void_p]
    lib.resolve.restype = None
    return lib


def _probe(path):
    if path is None:
        return None
    hdr = _radiance(path)
    # The baker writes 1024 x 512, centered on +X, with -Y to the right.
    hdr = hdr.reshape(128, 4, 256, 4, 3).mean((1, 3))
    maps = []
    for blur in (2.6, .7):
        linear = gaussian_filter(hdr, (blur, blur, 0), mode=("nearest", "wrap", "nearest"))
        maps.append(255*(linear/(linear+.55))**(1/2.2))
    return np.ascontiguousarray(maps, dtype="uint8")


def _kind(part):
    if "/fixture:parquet:" in part.name and "emissive" in part.maps:
        return 5  # Only the upward-facing lightmap receiver.
    if part.name.startswith("glass/"):
        return 1
    if part.name.endswith(" panel"):
        return 3
    if "door_Clear" in part.name and part.name.startswith(("stove_", "microwave_")):
        return 4
    return 0


class Optics:
    def __init__(self, parts, floor, probe, scale=2, *, space=None):
        self.scale = scale
        self.lib = _library()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.blends = None
        self.probe = _probe(probe)
        self.parquet = space in ("apartment", "connected")
        self.room = np.array([floor, *PROBE], dtype="f")
        self.roughness = VARNISH["wood_floor" if space == "apartment" else "herringbone_parquet"]
        vertices, records, bounds = [], [], []
        start = 0
        # Draw refractors and reflectors first to bound the visibility tests.
        for part in sorted(parts, key=_kind, reverse=True):
            p, n, _, f = part.mesh
            center = (p.max(0)+p.min(0))*.5
            radius = np.linalg.norm(p-center, axis=1).max()
            records.append([part.geom if part.geom is not None else -1, _kind(part), start, len(f)])
            bounds.append([*center, radius])
            vertices.append(np.stack((p[f], n[f]), axis=1))
            start += len(f)
        self.mesh = np.ascontiguousarray(np.concatenate(vertices), dtype="f")
        self.records = np.ascontiguousarray(records, dtype="i")
        self.bounds = np.ascontiguousarray(bounds, dtype="f")
        self.surface = self.water = None

    def prepare(self, rgb, data, camera, near, fovy, surface):
        if not self.lib:
            return None
        if self.surface is not surface:
            self.surface = surface
            self.water = None
            if surface is not None:
                p, n, f = surface
                self.water = np.ascontiguousarray(np.stack((p[f], n[f]), axis=1), dtype="f")
        h, w = np.array(rgb.shape[:2])//self.scale
        if self.blends is None or len(self.blends) != w*h:
            self.blends = np.empty((w*h, 12), dtype="uint8")
        pose = np.r_[data.cam_xpos[camera], data.cam_xmat[camera]]
        water = self.water
        # Projection has no dependency on the RGB readback. Keep these arrays
        # alive and immutable until the worker finishes, even on Vulkan errors.
        args = (self.blends, pose, data.geom_xpos.copy(), data.geom_xmat.copy(),
                self.room, self.records, self.bounds, self.mesh, self.probe, water)

        def project():
            return self.lib.project_scene(
                w, h, h*.5/np.tan(np.deg2rad(fovy)*.5), near, len(self.records),
                0 if water is None else len(water),
                *(a.ctypes.data if a is not None else None for a in args))

        return self.worker.submit(project)

    def resolve(self, rgb, future):
        h, w = np.array(rgb.shape[:2])//self.scale
        result = np.empty((h, w, 3), dtype="uint8")
        glossy = None
        if self.parquet:
            from PIL import Image, ImageFilter
            # Approximate a broad specular lobe on a reduced copy of this
            # frame. Its angular width varies with the varnish roughness.
            small = Image.fromarray(rgb).reduce(8)
            blur = small.height * .26 * self.roughness**2
            glossy = np.asarray(small.filter(ImageFilter.GaussianBlur(blur)).resize(
                (w, h), Image.Resampling.BILINEAR))
        self.lib.resolve(w, h, rgb.ctypes.data, result.ctypes.data, self.blends.ctypes.data,
                         future.result(), self.scale, None if glossy is None else glossy.ctypes.data)
        return result
