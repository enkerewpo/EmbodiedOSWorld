"""Model-facing RGB-D using Vulkan hardware acceleration structures and ray queries."""

from __future__ import annotations

import ctypes as ct
from hashlib import sha256
from pathlib import Path
import os
import platform
import sys
from threading import RLock
from uuid import UUID

import numpy as np

from .portable_rt_scene import SAMPLES_PER_PIXEL, MAX_BOUNCES, COLOR_FILTER

from .portable_rt_scene import RigidScene

_ABI = 8
_F32 = ct.POINTER(ct.c_float)
_U32 = ct.POINTER(ct.c_uint32)
_U8 = ct.POINTER(ct.c_uint8)
_F4 = ct.c_float * 4
_U4 = ct.c_uint32 * 4


class _Mesh(ct.Structure):
    _fields_ = [
        ("positions", _F32), ("vertex_count", ct.c_uint32),
        ("triangles", _U32), ("triangle_count", ct.c_uint32),
        ("color", ct.c_float * 3), ("roughness", ct.c_float), ("metallic", ct.c_float),
        ("normals", _F32),
        ("uvs", _F32), ("texture", _U8),
        ("texture_width", ct.c_uint32), ("texture_height", ct.c_uint32),
        ("casts_shadow", ct.c_uint32), ("emission", ct.c_float),
        ("roughness_texture", _U8), ("roughness_width", ct.c_uint32), ("roughness_height", ct.c_uint32),
    ]


class _Camera(ct.Structure):
    _fields_ = [(key, _F4) for key in ("eye", "right", "up", "forward", "k", "clip")] + [("image", _U4)]


class _Info(ct.Structure):
    _fields_ = [
        ("device", ct.c_char * 256), ("driver", ct.c_char * 256),
        ("vendor_id", ct.c_uint32), ("device_id", ct.c_uint32), ("api_version", ct.c_uint32),
        ("driver_version", ct.c_uint32), ("physical_index", ct.c_uint32), ("uuid", ct.c_uint8 * 16),
    ]


def _paths():
    if not sys.platform.startswith(("linux", "win32")):
        raise RuntimeError("Hardware Vulkan RT is supported only on Windows and Linux (including qualifying WSL)")
    root = Path(__file__).resolve().parents[3]
    name = "eow_vulkan_rt.dll" if sys.platform == "win32" else "libeow_vulkan_rt.so"
    build = root / "build" / "vulkan-rt"
    override = os.environ.get("EOW_VULKAN_RT_LIBRARY")
    if override:
        library = Path(override).expanduser().resolve()
    else:
        choices = (build / "Release" / name, build / name)
        library = next((p for p in choices if p.is_file()), choices[0])
    shader = Path(os.environ.get("EOW_VULKAN_RT_SHADER", str(library.with_name("ray_query.spv")))).expanduser().resolve()
    if not library.is_file() or not shader.is_file():
        raise RuntimeError(
            "Vulkan ray-query native library/shader missing; build src/embodiedosworld/rendering/vulkan_rt "
            "into build/vulkan-rt or set EOW_VULKAN_RT_LIBRARY and EOW_VULKAN_RT_SHADER"
        )
    return library, shader


def _load_native():
    libfile, shader = _paths()
    try:
        lib = ct.CDLL(str(libfile))
        lib.eow_vk_abi.argtypes, lib.eow_vk_abi.restype = [], ct.c_uint32
        if lib.eow_vk_abi() != _ABI:
            raise RuntimeError("Vulkan ray-query native library ABI mismatch; rebuild it")
        lib.eow_vk_open.argtypes = [
            ct.c_char_p, ct.POINTER(_Mesh), ct.c_uint32, ct.c_uint32, ct.c_uint32,
            ct.c_uint32, ct.c_int, ct.POINTER(_Info), ct.c_char_p, ct.c_size_t,
        ]
        lib.eow_vk_open.restype = ct.c_void_p
        lib.eow_vk_render.argtypes = [
            ct.c_void_p, _F32, ct.POINTER(_Camera), ct.c_uint32, _F32, ct.c_uint32,
            _U32, ct.c_char_p, ct.c_size_t,
        ]
        lib.eow_vk_render.restype = ct.c_int
        lib.eow_vk_close.argtypes, lib.eow_vk_close.restype = [ct.c_void_p], None
    except (OSError, AttributeError) as exc:
        raise RuntimeError(f"Cannot load the Vulkan ray-query library: {exc}") from exc
    return lib, shader, sha256(libfile.read_bytes()).hexdigest()


def _reject_explicit_ray_emulation():
    # Mesa documents emulate_rt (radv_emulate_rt in drirc). Reject both
    # current and historical environment flags before an ICD is loaded.
    for key in ("RADV_EXPERIMENTAL", "RADV_PERFTEST"):
        flags = os.environ.get(key, "").lower().split(",")
        if "emulate_rt" in (flag.strip() for flag in flags):
            raise RuntimeError(f"Hardware Vulkan ray queries cannot use {key}=emulate_rt")


def _hardware_index():
    value = os.environ.get("EOW_VULKAN_RT_DEVICE")
    if value is None:
        return -1
    if not value.isascii() or not value.isdecimal() or len(value) > 10 or int(value) >= 2**31:
        raise ValueError("EOW_VULKAN_RT_DEVICE must be a nonnegative Vulkan physical device index")
    return int(value)


def _camera_data(scene, data, name, width, height, camera_clip):
    eye, rotation, k = scene.camera(data, name, width, height)
    if not np.isfinite(eye).all() or not np.isfinite(rotation).all() or not np.isfinite(k).all():
        raise ValueError(f"Non-finite Vulkan camera calibration for {name}")
    return _Camera(
        _F4(*eye, 0), _F4(*rotation[:, 0], 0), _F4(*rotation[:, 1], 0), _F4(*(-rotation[:, 2]), 0),
        _F4(k[0, 0], k[1, 1], k[0, 2], k[1, 2]), _F4(*camera_clip, 0, 0), _U4(),
    )


def _unpack(packed, rig=None):
    color = packed[..., 0]
    from .display import unpack_hdr
    rgb = unpack_hdr(color, rig)
    depth = np.array(packed[..., 1].view(np.float32), copy=True, order="C")
    if not np.isfinite(depth).all() or np.any(depth < 0):
        raise RuntimeError("Vulkan ray-query kernel returned invalid axial depth")
    return rgb, depth


class VulkanRenderer:
    """Retain BLAS per mesh; update one TLAS and render all views in one native submission."""

    def __init__(self, model, data, width=640, height=480):
        self._lock = RLock()
        self._handle = None
        self._rendered = False
        self._last = None
        self.width, self.height = width, height
        if type(width) is not int or type(height) is not int or not (1 <= width <= 8192 and 1 <= height <= 8192):
            raise ValueError("Vulkan RGB-D resolution must be positive and at most 8192 × 8192")
        self._max_views = int(model.ncam)
        if not self._max_views:
            raise ValueError("Vulkan ray-query rendering requires a named camera")
        self._clip = float(model.vis.map.znear * model.stat.extent), float(model.vis.map.zfar * model.stat.extent)
        if not np.isfinite(self._clip).all() or not 0 < self._clip[0] < self._clip[1]:
            raise ValueError("Invalid Vulkan camera clipping planes")
        _reject_explicit_ray_emulation()
        self._lib, spv, self._native_hash = _load_native()
        self._shader_hash = sha256(spv.read_bytes()).hexdigest()
        self._scene = scene = RigidScene(model, data)
        self._info = _Info()
        meshes = (_Mesh * len(scene.meshes))(*[
            _Mesh(m.positions.ctypes.data_as(_F32), len(m.positions), m.triangles.ctypes.data_as(_U32),
                  len(m.triangles), (ct.c_float * 3)(*m.rgb), m.roughness, m.metallic,
                  m.normals.ctypes.data_as(_F32), m.uv.ctypes.data_as(_F32),
                  m.texture.ctypes.data_as(_U8) if m.texture is not None else None,
                  m.texture.shape[1] if m.texture is not None else 0,
                  m.texture.shape[0] if m.texture is not None else 0, int(m.casts_shadow), m.emission,
                  m.roughness_texture.ctypes.data_as(_U8) if m.roughness_texture is not None else None,
                  m.roughness_texture.shape[1] if m.roughness_texture is not None else 0,
                  m.roughness_texture.shape[0] if m.roughness_texture is not None else 0)
            for m in scene.meshes
        ])
        error = ct.create_string_buffer(2048)
        self._handle = self._lib.eow_vk_open(
            os.fsencode(spv), meshes, len(meshes), width, height, self._max_views, _hardware_index(),
            ct.byref(self._info), error, len(error),
        )
        if not self._handle:
            raise RuntimeError(error.value.decode(errors="replace") or "Vulkan ray-query initialization failed")

    def render_views(self, data, cameras):
        names = tuple(dict.fromkeys(cameras))
        if not names or len(names) > self._max_views:
            raise ValueError("Provide at least one known camera to Vulkan ray-query rendering")
        with self._lock:
            if not self._handle:
                raise RuntimeError("Vulkan ray-query renderer is closed")
            width, height = self.width, self.height
            camera_data = (_Camera * len(names))(*[
                _camera_data(self._scene, data, name, width, height, self._clip) for name in names
            ])
            for params in camera_data:
                params.clip[3] = getattr(self._scene, "exposure", 1.0)
            transforms = self._scene.transforms(data)
            if not np.isfinite(transforms).all():
                raise ValueError("Non-finite geometry transform cannot be rendered")
            change = None if np.array_equal(transforms, self._last) else transforms.ctypes.data_as(_F32)
            lights = self._scene.lights(data)
            packed = np.empty((len(names), height, width, 2), dtype=np.uint32)
            error = ct.create_string_buffer(2048)
            rc = self._lib.eow_vk_render(
                self._handle, change, camera_data, len(names), lights.ctypes.data_as(_F32), len(lights),
                packed.ctypes.data_as(_U32), error, len(error),
            )
            if rc:
                raise RuntimeError(error.value.decode(errors="replace") or "Vulkan ray-query render failed")
            result = {name: _unpack(item, self._scene.lighting) for name, item in zip(names, packed)}
            self._last = transforms
            self._rendered = True
            return result

    def render_rgbd(self, data, camera):
        return self.render_views(data, (camera,))[camera]

    def render_profile(self):
        with self._lock:
            if not self._rendered or not self._handle:
                raise RuntimeError("Render a native frame before requesting the Vulkan ray-query profile")
            info = self._info
            version = info.api_version
            return {
                "backend": "vulkan-rt", "api": "vulkan", "hardware": True, "mode": "hardware-ray-query",
                "rgb": "vulkan-rt", "depth": "vulkan-rt", "depth_aov": "first-hit axial meters; zero for miss",
                "width": self.width, "height": self.height,
                "device": info.device.decode(errors="replace"),
                "driver": info.driver.decode(errors="replace"),
                "vendor_id": f"0x{info.vendor_id:04x}", "device_id": f"0x{info.device_id:04x}",
                "device_uuid": str(UUID(bytes=bytes(info.uuid))), "physical_device_index": info.physical_index,
                "vulkan_api": f"{(version >> 22) & 0x7f}.{(version >> 12) & 0x3ff}.{version & 0xfff}",
                "vulkan_driver_version_raw": info.driver_version,
                "host": "wsl" if "microsoft" in platform.release().lower() else sys.platform,
                "frame_generation": False, "temporal_history": False,
                "lighting": "shared-cycles-radiometry-v6", "samples_per_pixel": SAMPLES_PER_PIXEL,
                "depth_samples_per_pixel": 1, "max_bounces": MAX_BOUNCES,
                "color_filter": COLOR_FILTER,
                "exposure": getattr(self._scene, "exposure", 1.0),
                "material_mode": self._scene.material_mode, "backend_abi": _ABI,
                "native_library_sha256": self._native_hash, "shader_spirv_sha256": self._shader_hash,
                "required_device_features": ["accelerationStructure", "rayQuery", "bufferDeviceAddress"],
            }

    def close(self):
        with self._lock:
            if self._handle:
                self._lib.eow_vk_close(self._handle)
                self._handle = None


def probe():
    """Report availability only after an analytic native hardware RGB-D draw."""
    import mujoco as mj

    renderer = None
    try:
        model = mj.MjModel.from_xml_string("""
        <mujoco>
          <statistic extent="2"/>
          <worldbody>
            <geom type="box" size=".22 .17 .05" rgba=".8 .07 .02 1"/>
            <camera name="probe" pos="0 0 1.25"/>
          </worldbody>
        </mujoco>""")
        data = mj.MjData(model)
        mj.mj_forward(model, data)
        renderer = VulkanRenderer(model, data, 96, 64)
        rgb, depth = renderer.render_rgbd(data, "probe")
        if not np.allclose(depth[30:34, 46:50], 1.2, rtol=0, atol=.002) or depth[0, 0] != 0:
            raise RuntimeError("Hardware Vulkan ray-query axial-depth probe failed")
        red, green, blue = rgb[30:34, 46:50].mean(axis=(0, 1))
        if red <= max(green, blue) + 5:
            raise RuntimeError("Hardware Vulkan ray-query color probe failed")
        return {"available": True, "reason": None, **renderer.render_profile()}
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
        return {"available": False, "backend": "vulkan-rt", "reason": str(exc)}
    finally:
        if renderer is not None:
            renderer.close()
