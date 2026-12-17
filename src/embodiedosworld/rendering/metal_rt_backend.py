"""Optional Apple Family 9+ Metal triangle hardware ray-traced RGB-D."""

import argparse
from ctypes import (
    CDLL, POINTER, Structure, c_char, c_float, c_int, c_size_t, c_uint8,
    c_uint32, c_void_p, create_string_buffer,
)
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock

import numpy as np

from .portable_rt_scene import SAMPLES_PER_PIXEL, MAX_BOUNCES, COLOR_FILTER

_SOURCES = Path(__file__).with_name("metal_rt")
_BUILD_HINT = "eosworld run -m embodiedosworld.rendering.metal_rt_backend --build"
_F32 = POINTER(c_float)
_U32 = POINTER(c_uint32)
_U8 = POINTER(c_uint8)
_TEXT = POINTER(c_char)
_ERROR_SIZE = 2048
_ABI = 8


class _Mesh(Structure):
    _fields_ = [
        ("positions", _F32),
        ("vertex_count", c_uint32),
        ("triangles", _U32),
        ("triangle_count", c_uint32),
        ("rgb", c_float * 3),
        ("roughness", c_float),
        ("metallic", c_float),
        ("normals", _F32),
        ("uvs", _F32), ("texture", _U8),
        ("texture_width", c_uint32), ("texture_height", c_uint32),
        ("casts_shadow", c_uint32), ("emission", c_float),
        ("roughness_texture", _U8), ("roughness_width", c_uint32), ("roughness_height", c_uint32),
    ]


def _require_mac():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError("Metal hardware ray tracing requires native arm64 macOS (not Rosetta)")
    version = platform.mac_ver()[0]
    if version and int(version.split(".")[0]) < 14:
        raise RuntimeError("Metal hardware ray tracing requires macOS 14 or newer")


def _library_path():
    key = sha256()
    key.update(b"eow-metal-abi-v7-macos14-arm64")
    for file in ("abi.h", "host.mm", "trace.metal"):
        key.update((_SOURCES / file).read_bytes())
    default = Path.home() / "Library" / "Caches"
    root = Path(os.environ.get("XDG_CACHE_HOME") or default)
    return root / "embodiedosworld" / "metal-rt" / key.hexdigest() / "libeow_metal_rt.dylib"


def build():
    """Build the host bridge explicitly using the installed macOS SDK."""
    _require_mac()
    target = _library_path()
    target.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=target.parent, prefix="build-") as tmp:
        output = Path(tmp) / target.name
        command = [
            "xcrun", "--sdk", "macosx", "clang++", "-arch", "arm64",
            "-mmacosx-version-min=14.0", "-std=c++17", "-O3", "-fobjc-arc",
            "-dynamiclib", str(_SOURCES / "host.mm"), "-o", str(output),
            "-framework", "Metal", "-framework", "Foundation",
        ]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as failure:
            diagnostic = getattr(failure, "stderr", "") or str(failure)
            raise RuntimeError(f"Could not build the Metal bridge. Install Xcode or Command Line Tools.\n{diagnostic}") from failure
        os.replace(output, target)
    return target


def _native():
    _require_mac()
    path = _library_path()
    if not path.is_file():
        raise RuntimeError(f"Metal bridge not built for this source revision. Run: {_BUILD_HINT}")
    try:
        library = CDLL(str(path))
        library.eow_metal_abi.argtypes, library.eow_metal_abi.restype = [], c_uint32
        if library.eow_metal_abi() != _ABI:
            raise RuntimeError(f"Metal native library ABI mismatch; rebuild it with: {_BUILD_HINT}")
        library.eow_metal_create.argtypes = [
            _TEXT, c_uint32, c_uint32, POINTER(_Mesh), c_uint32,
            _TEXT, c_size_t, _TEXT, c_size_t,
        ]
        library.eow_metal_create.restype = c_void_p
        library.eow_metal_render.argtypes = [
            c_void_p, _F32, c_int, _F32, c_uint32, _F32, c_uint32, _U8, _F32, _TEXT, c_size_t,
        ]
        library.eow_metal_render.restype = c_int
        library.eow_metal_destroy.argtypes = [c_void_p]
        library.eow_metal_destroy.restype = None
    except (OSError, AttributeError) as error:
        raise RuntimeError(f"Could not load the Metal bridge. Rebuild it with: {_BUILD_HINT}") from error
    return library


def _mesh_buffers(meshes):
    """Retain the arrays until the immediate native upload returns."""
    from .portable_rt_scene import mesh_normals, mesh_uv

    native = (_Mesh * len(meshes))()
    arrays = []
    for i, mesh in enumerate(meshes):
        positions = np.ascontiguousarray(mesh.positions, dtype=np.float32)
        original = np.asarray(mesh.triangles)
        if positions.ndim != 2 or positions.shape[1] != 3 or not len(positions) or not np.isfinite(positions).all():
            raise ValueError(f"Invalid Metal vertex array for mesh {i}")
        if (original.ndim != 2 or original.shape[1] != 3 or not len(original) or
                original.dtype.kind not in "iu" or original.min() < 0 or original.max() >= len(positions)):
            raise ValueError(f"Invalid Metal triangle indices for mesh {i}")
        if max(len(positions), len(original)) >= 2**32:
            raise ValueError("A Metal mesh exceeds the 32-bit primitive or vertex bounds")
        triangles = np.ascontiguousarray(original, dtype=np.uint32)
        normals = mesh_normals(mesh.normals, positions)
        uv = mesh_uv(mesh.uv, positions)
        texture = mesh.texture
        if texture is not None and (texture.ndim != 3 or texture.shape[2] != 4 or texture.dtype != np.uint8
                                    or not texture.flags.c_contiguous or min(texture.shape[:2]) < 1
                                    or texture.shape[0] * texture.shape[1] >= 2**32):
            raise ValueError(f"Invalid Metal color texture for mesh {i}")
        roughness_texture = mesh.roughness_texture
        if roughness_texture is not None and (roughness_texture.ndim != 3 or roughness_texture.shape[2] != 4
                or roughness_texture.dtype != np.uint8 or not roughness_texture.flags.c_contiguous
                or min(roughness_texture.shape[:2]) < 1):
            raise ValueError(f"Invalid Metal roughness texture for mesh {i}")
        rgb = np.asarray(mesh.rgb, dtype=np.float32)
        rough, metallic, emission = float(mesh.roughness), float(mesh.metallic), float(mesh.emission)
        if (rgb.shape != (3,) or not np.isfinite(rgb).all()
                or not np.isfinite([rough, metallic, emission]).all() or emission < 0):
            raise ValueError(f"Invalid Metal material for mesh {i}")
        native[i] = _Mesh(
            positions.ctypes.data_as(_F32), len(positions),
            triangles.ctypes.data_as(_U32), len(triangles),
            (c_float*3)(*np.clip(rgb, 0., 1.)), np.clip(rough, 0., 1.), np.clip(metallic, 0., 1.),
            normals.ctypes.data_as(_F32),
            uv.ctypes.data_as(_F32), texture.ctypes.data_as(_U8) if texture is not None else None,
            texture.shape[1] if texture is not None else 0, texture.shape[0] if texture is not None else 0,
            int(mesh.casts_shadow), emission,
            roughness_texture.ctypes.data_as(_U8) if roughness_texture is not None else None,
            roughness_texture.shape[1] if roughness_texture is not None else 0,
            roughness_texture.shape[0] if roughness_texture is not None else 0,
        )
        arrays.append((positions, triangles, normals, uv, texture, roughness_texture))
    return native, arrays


def _camera_inputs(scene, data, names, width, height, near, far):
    """Match the EOW pinhole and the camera uniform's six float4 values."""
    cameras = np.zeros((len(names), 6, 4), dtype=np.float32)
    for i, name in enumerate(names):
        eye, basis, K = scene.camera(data, name, width, height)
        basis = np.asarray(basis).reshape(3, 3)
        cameras[i, 0, :3] = eye
        cameras[i, 1, :3] = basis[:, 0]
        cameras[i, 2, :3] = basis[:, 1]
        # MuJoCo looks along local -Z; both the kernel and SDK use +Y up.
        cameras[i, 3, :3] = -basis[:, 2]
        cameras[i, 4] = (K[0, 0], K[1, 1], K[0, 2], K[1, 2])
        cameras[i, 5, :2] = near, far
    if not np.isfinite(cameras).all() or not (cameras[:, 4, :2] > 0).all() or not 0 < near < far:
        raise ValueError("Invalid Metal pinhole calibration")
    return cameras


class MetalRenderer:
    """Retained native buffers and acceleration structures, no raster fallback."""

    def __init__(self, model, data, width=640, height=480):
        from .portable_rt_scene import RigidScene

        if not isinstance(width, int) or not isinstance(height, int) or min(width, height) < 1:
            raise ValueError("Metal requires positive integer image dimensions")
        if width * height > (2**32-1)//16:
            raise ValueError("Metal image dimensions exceed the native RGB-D buffer")
        self._library = _native()
        self._width, self._height = width, height
        self._scene = RigidScene(model, data)
        self._lock = Lock()
        self._handle = None
        self._last_poses = None
        self._rendered = False
        self._near = float(model.stat.extent * model.vis.map.znear)
        self._far = float(model.stat.extent * model.vis.map.zfar)
        meshes, keepalive = _mesh_buffers(self._scene.meshes)
        if not meshes:
            raise ValueError("Metal ray tracing requires an opaque triangle mesh")
        device, error = create_string_buffer(256), create_string_buffer(_ERROR_SIZE)
        self._handle = self._library.eow_metal_create(
            os.fsencode(_SOURCES / "trace.metal"), width, height, meshes, len(meshes),
            device, len(device), error, len(error),
        )
        del keepalive
        if not self._handle:
            raise RuntimeError(error.value.decode(errors="replace") or "Metal could not create the hardware renderer")
        self._device = device.value.decode(errors="replace")
        self._shader_sha256 = sha256((_SOURCES / "trace.metal").read_bytes()).hexdigest()

    def render_views(self, data, cameras):
        names = tuple(dict.fromkeys(cameras))
        if not names:
            raise ValueError("Metal ray tracing needs at least one camera")
        if len(names) * self._width * self._height > (2**32-1)//16:
            raise ValueError("Metal RGB-D batch exceeds the native pixel index")
        with self._lock:
            if not self._handle:
                raise RuntimeError("Metal renderer is closed")
            transforms = np.ascontiguousarray(self._scene.transforms(data), dtype=np.float32)
            if (transforms.shape != (len(self._scene.meshes), 4, 4) or
                    not np.isfinite(transforms).all()):
                raise ValueError("Invalid Metal rigid instance transforms")
            settings = _camera_inputs(self._scene, data, names, self._width, self._height, self._near, self._far)
            settings[:, 5, 3] = getattr(self._scene, "exposure", 1.0)
            lights = self._scene.lights(data)
            rgba = np.empty((len(names), self._height, self._width, 4), dtype=np.uint8)
            depth = np.empty(rgba.shape[:-1], dtype=np.float32)
            error = create_string_buffer(_ERROR_SIZE)
            updated = not np.array_equal(transforms, self._last_poses)
            status = self._library.eow_metal_render(
                self._handle, transforms.ctypes.data_as(_F32), updated, settings.ctypes.data_as(_F32),
                len(names), lights.ctypes.data_as(_F32), len(lights),
                rgba.ctypes.data_as(_U8), depth.ctypes.data_as(_F32), error, len(error),
            )
            if status:
                raise RuntimeError(error.value.decode(errors="replace") or "Metal hardware RGB-D kernel failed")
            if not np.isfinite(depth).all() or not (depth >= 0.).all():
                raise RuntimeError("Metal kernel returned invalid axial depth")
            self._last_poses = transforms.copy()
            self._rendered = True
            from .display import unpack_hdr
            rgb = unpack_hdr(rgba.view(np.uint32)[..., 0], self._scene.display)
            return {name: (rgb[i], depth[i]) for i, name in enumerate(names)}

    def render_rgbd(self, data, camera):
        return self.render_views(data, (camera,))[camera]

    def render_profile(self):
        if not self._rendered:
            raise RuntimeError("Render a frame before requesting the Metal hardware profile")
        return {
            "backend": "metal", "api": "metal", "hardware": True, "mode": "hardware-ray-tracing",
            "device": self._device, "gpu_family": "Apple9+", "width": self._width, "height": self._height,
            "rgb": "metal", "depth": "metal", "max_bounces": MAX_BOUNCES, "history": False,
            "depth_units": "axial-meters", "depth_no_hit": 0., "lighting": "shared-cycles-radiometry-v6",
            "samples_per_pixel": SAMPLES_PER_PIXEL, "depth_samples_per_pixel": 1, "temporal_history": False,
            "color_filter": COLOR_FILTER,
            "exposure": getattr(self._scene, "exposure", 1.0),
            "backend_abi": _ABI,
            "material_mode": self._scene.material_mode, "shader_sha256": self._shader_sha256,
        }

    def close(self):
        with self._lock:
            if self._handle:
                self._library.eow_metal_destroy(self._handle)
                self._handle = None


def probe():
    """Prove the native device can capture known color and metric depth."""
    import mujoco as mj

    renderer = None
    try:
        _require_mac()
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
        renderer = MetalRenderer(model, data, 96, 64)
        rgb, depth = renderer.render_rgbd(data, "probe")
        if not np.allclose(depth[30:34, 46:50], 1.20, rtol=0., atol=.005) or depth[0, 0] != 0.:
            raise RuntimeError("Metal hardware probe failed the axial depth check")
        red, green, blue = rgb[30:34, 46:50].reshape(-1, 3).mean(axis=0)
        if not red > max(green, blue) + 5:
            raise RuntimeError("Metal hardware probe failed the expected RGB target check")
        return dict(renderer.render_profile(), available=True, reason=None)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        return {"available": False, "backend": "metal", "reason": str(error)}
    finally:
        if renderer is not None:
            renderer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="build the native Metal bridge for this source revision")
    options = parser.parse_args()
    if options.build:
        try:
            print(build())
        except RuntimeError as error:
            parser.exit(1, f"{error}\n")
    else:
        result = probe()
        print(json.dumps(result))
        return 0 if result["available"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

