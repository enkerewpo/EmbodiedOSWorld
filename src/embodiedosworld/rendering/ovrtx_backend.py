"""Optional NVIDIA Omniverse RTX real-time path tracing, without Isaac Sim."""

from contextlib import ExitStack, suppress
from ctypes import CDLL, byref, c_char, c_int, create_string_buffer
from importlib import metadata
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import UUID

import numpy as np

from .lighting import lights
from .ovrtx_scene import DEPTH_VAR, MODE, OFFLINE_MODE, REFERENCE_SPP, RGB_VAR, write_scene

OVRTX_VERSION = "0.7.0.1794596436"
OVSTAGE_VERSION = "0.4.0.1794520352"


def _cuda_device():
    """Resolve the exact ordinal the renderer will use, not nvidia-smi order."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("The EOW OVRTX integration currently supports Linux only")
    try:
        driver = CDLL("libcuda.so.1")
    except OSError as error:
        raise RuntimeError("NVIDIA CUDA driver not found (libcuda.so.1); an RTX GPU is required") from error

    def call(name, *args):
        status = getattr(driver, name)(*args)
        if status:
            raise RuntimeError(f"NVIDIA CUDA initialization failed ({name}: {status}); check RTX driver access")

    call("cuInit", 0)
    device = c_int()
    version = c_int()
    name = create_string_buffer(128)
    uuid = (c_char * 16)()
    call("cuDeviceGet", byref(device), 0)
    call("cuDeviceGetName", name, len(name), device)
    call("cuDriverGetVersion", byref(version))
    call("cuDeviceGetUuid", byref(uuid), device)
    return {"device": name.value.decode(errors="replace"), "cuda_uuid": str(UUID(bytes=bytes(uuid))),
            "cuda_driver_api": version.value, "cuda_device_index": 0}


def _sdk():
    pins = {"ovrtx": OVRTX_VERSION, "ovstage": OVSTAGE_VERSION}
    install = " ".join(f"{name}=={version}" for name, version in pins.items())
    for name, version in pins.items():
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError as error:
            raise RuntimeError(f"Install the optional RTX dependencies: {install}") from error
        if found != version:
            raise RuntimeError(f"Unsupported {name} build {found}; install {install}")
    import ovrtx
    import ovstage

    return ovrtx, ovstage


def _renderer_config(ovrtx, *, offline=False):
    # The SDK can select another enabled mode if the requested one is not
    # available. Exactly one explicitly requested mode is enabled.
    return ovrtx.RendererConfig(
        enable_realtimepathtracing=not offline,
        enable_pathtracing=offline,
        enable_minimal=False,
        active_cuda_gpus="0",
        selection_outline_enabled=False,
        texture_streaming_mode="disable",
        enable_crash_reporter=False,
    )


def _read_aov(frame, name, device):
    mapped = frame.render_vars[f"/Render/{name}"].map(device=device)
    try:
        # The DLPack tensor borrows SDK memory until unmap. Copy into EOW
        # storage and release the temporary array before ending the mapping.
        view = np.from_dlpack(mapped)
        try:
            return view.copy()
        finally:
            del view
    finally:
        mapped.unmap()


def _decode(frame, height, width, device, near, far, rig=None):
    rgba = _read_aov(frame, RGB_VAR, device)
    depth = _read_aov(frame, DEPTH_VAR, device)
    if rgba.dtype not in (np.float16, np.float32) or rgba.shape != (height, width, 4):
        raise RuntimeError(f"OVRTX got unexpected {RGB_VAR}: {rgba.dtype} {rgba.shape}")
    if depth.dtype != np.float32 or depth.shape != (height, width, 1):
        raise RuntimeError(f"OVRTX got unexpected {DEPTH_VAR}: {depth.dtype} {depth.shape}")
    if not np.all(np.isfinite(depth) & (depth >= 0) & (depth <= 1)):
        raise RuntimeError("OVRTX returned invalid reverse-Z depth")
    # Native Depth is reverse-Z (1 at near, 0 at far/background), not ray
    # length. Invert the authored perspective projection to metric axial Z.
    z = depth[:, :, 0]
    axial = (near * far / (near + z.astype(np.float64) * (far - near))).astype(np.float32)
    axial[z == 0] = np.inf
    from .display import display_rgb
    return display_rgb(rgba[:, :, :3], rig), axial


class OvrTxRenderer:
    """Retain the topology and materials; publish only changed rigid poses."""

    def __init__(self, model, data, width=640, height=480, *, _environment=True, offline=False):
        if model.nflex:
            raise ValueError("OVRTX realtime-rt does not yet support deformable flex geometry")
        self._stack = ExitStack()
        self._offline = offline
        self._rendered = False
        self._closed = False
        self._width, self._height = width, height
        self._near = float(model.stat.extent * model.vis.map.znear)
        self._far = float(model.stat.extent * model.vis.map.zfar)
        self._last_transforms = None
        self._time = 0.
        self._ordinal = 1

        try:
            device = _cuda_device()
            ovrtx, ovstage = _sdk()
            self._stage_api = ovstage
            self._device_cpu = ovrtx.Device.CPU
            directory = Path(self._stack.enter_context(TemporaryDirectory(prefix="eow-ovrtx-")))
            scene = directory / "scene.usda"
            self._cameras, dynamic, hdr = write_scene(
                scene, model, data, width, height, environment=_environment,
                mode=OFFLINE_MODE if offline else MODE)
            self._geom_ids = np.asarray(tuple(dynamic.values()), dtype=np.intp)
            self._cam_ids = np.asarray(tuple(self._cameras.values()), dtype=np.intp)
            self._model = model
            from .usd_scene import scene as retained_scene
            self._usd = retained_scene(model, data)
            self._lighting = self._usd.display
            self._scene_path = scene
            self._environment_enabled = _environment
            sources = lights(self._usd.stage)
            self._light_ids = tuple(i for i, light in enumerate(sources) if light["type"] != "DomeLight")
            self._light_paths = tuple(sources[i]["path"] for i in self._light_ids)
            self._light_signature = self._lighting_key(sources)
            paths = (list(dynamic) + [f"/World/Camera_{i}" for i in self._cam_ids]
                     + list(self._light_paths))
            self._products = {name: f"/Render/Camera_{i}" for name, i in self._cameras.items()}
            self._dtype = ovstage.numpy_to_dldatatype(np.dtype("float64"), lanes=16)

            # The SDK normally enables telemetry by default. Disable it before
            # creating the runtime; only local scene assets are authored.
            ovrtx.library_telemetry_opt_out()
            self._renderer = ovrtx.Renderer(_renderer_config(ovrtx, offline=offline))
            self._stack.callback(self._renderer.destroy)
            self._stage = ovstage.Stage("embodiedosworld-rt")
            self._stack.callback(self._stage.destroy)
            self._renderer.attach_ovstage(self._stage)
            self._stack.callback(self._renderer.detach_ovstage)
            ovstage.population.open_usd(self._stage, str(scene), ordinal=self._ordinal)
            self._stage.advance_write_floor(self._ordinal, ovstage.Scope.ALL).wait()

            dictionary = self._stack.enter_context(ovstage.PathDictionary(self._stage))
            path_list = dictionary.create_path_list_from_strings(paths)
            self._stack.callback(dictionary.destroy_path_list, path_list)
            self._query = self._stack.enter_context(self._stage.query_from_path_list(path_list))
            self._attribute = dictionary.intern_token("omni:xform")
            self._profile = {
                "backend": "ovrtx", "api": "vulkan", "mode": OFFLINE_MODE if offline else MODE,
                "rgb": "ovrtx", "depth": "ovrtx", "depth_aov": DEPTH_VAR,
                "width": width, "height": height, "sky": hdr,
                "max_bounces": 10, "output_transform": "Blender 4.0.2 AgX", "frame_generation": False,
                "temporal_history": "independent-reference" if offline else "native-per-render-product",
                "samples_per_pixel": REFERENCE_SPP if offline else None,
                "ovrtx_version": OVRTX_VERSION, "ovstage_version": OVSTAGE_VERSION,
                **device,
            }
        except BaseException:
            with suppress(Exception):
                self.close()
            raise

    @staticmethod
    def _lighting_key(sources):
        # Poses use the fast transform publication; other UsdLux edits reload.
        return repr([{k: v for k, v in s.items() if k != "xformOp:transform" or s["type"] == "DomeLight"}
                     for s in sources])

    def _publish(self, data):
        self._usd.update(data)
        self._lighting = self._usd.display
        sources = lights(self._usd.stage)
        signature = self._lighting_key(sources)
        if signature != self._light_signature:
            previous_environment = self._usd.environment
            self._usd.environment = self._environment_enabled
            try:
                self._usd.export(self._scene_path, mode=OFFLINE_MODE if self._offline else MODE)
            finally:
                self._usd.environment = previous_environment
            ordinal = self._ordinal+1
            self._stage_api.population.open_usd(self._stage, str(self._scene_path), ordinal=ordinal)
            self._stage.advance_write_floor(ordinal, self._stage_api.Scope.ALL).wait()
            self._ordinal = ordinal
            self._light_signature = signature
            self._last_transforms = None
            self._renderer.reset(float(data.time))
        ngeom = len(self._geom_ids)
        nposes = ngeom + len(self._cam_ids)
        xforms = np.zeros((nposes+len(self._light_ids), 4, 4), dtype=np.float64)
        xforms[:, 3, 3] = 1.
        xforms[:ngeom, :3, :3] = data.geom_xmat[self._geom_ids].reshape(-1, 3, 3).transpose(0, 2, 1)
        xforms[:ngeom, 3, :3] = data.geom_xpos[self._geom_ids]
        xforms[ngeom:nposes, :3, :3] = data.cam_xmat[self._cam_ids].reshape(-1, 3, 3).transpose(0, 2, 1)
        xforms[ngeom:nposes, 3, :3] = data.cam_xpos[self._cam_ids]
        by_path = {source["path"]: source for source in sources}
        for row, path in enumerate(self._light_paths, nposes):
            if path not in by_path:
                xforms[row] = np.eye(4)
                continue
            xforms[row] = by_path[path]["xformOp:transform"]
            xforms[row, 2, :3] /= np.linalg.norm(xforms[row, 2, :3])
        if np.array_equal(xforms, self._last_transforms):
            return
        stage_api = self._stage_api
        ordinal = self._ordinal + 1
        tensor = stage_api.make_dltensor(xforms, dtype=self._dtype, shape=[len(xforms)], ndim=1)
        self._stage.write_attribute(
            self._query, self._attribute, ordinal=ordinal, tensors=tensor, is_array=False,
            semantic=stage_api.AttributeSemantic.MATRIX).wait()
        self._stage.advance_write_floor(ordinal, stage_api.Scope.ALL).wait()
        self._ordinal = ordinal
        self._last_transforms = xforms

    def render_views(self, data, cameras):
        """Produce all requested views from one committed ordinal and RTX step."""
        if self._closed:
            raise RuntimeError("OVRTX renderer is closed")
        names = tuple(dict.fromkeys(cameras))
        selected = {name: self._products[name] for name in names}
        if not selected:
            raise ValueError("OVRTX must render at least one camera")
        t = float(data.time)
        if not np.isfinite(t) or t < 0:
            raise ValueError("Invalid MuJoCo simulation time for OVRTX")
        self._publish(data)
        if getattr(self, "_offline", False) or t < self._time:
            self._renderer.reset(t)
            self._time = t
        result, frames = self._render_frames(selected, t)
        self._time = t
        outputs = {name: _decode(frame, self._height, self._width, self._device_cpu, self._near, self._far, self._lighting)
                   for name, frame in frames.items()}
        del result
        self._rendered = True
        return outputs

    def _render_frames(self, selected, t):
        # SDK progression can take multiple launches even with a fixed spp
        # limit. Never expose partially converged frames as the reference.
        delta = t-self._time
        offline = getattr(self, "_offline", False)
        for _ in range(REFERENCE_SPP+1 if offline else 1):
            result = self._renderer.step(render_products=set(selected.values()),
                                         delta_time=delta, ordinal=self._ordinal)
            delta = 0.
            pairs = {}
            for name, path in selected.items():
                frames = list(result[path].frames)
                if len(frames) != 1:
                    raise RuntimeError(f"OVRTX returned {len(frames)} frames for {name}; expected one")
                pairs[name] = frames[0]
            if not offline or all(frame.converged for frame in pairs.values()):
                # Keep the owning step result alive through AOV unmapping.
                return result, pairs
        raise RuntimeError(f"OVRTX PathTracing did not converge to {REFERENCE_SPP} spp")

    def render_rgbd(self, data, camera):
        return self.render_views(data, (camera,))[camera]

    def render_profile(self):
        if not self._rendered:
            raise RuntimeError("Render a frame before requesting the OVRTX profile")
        return dict(self._profile, hardware=True)

    def close(self):
        if not self._closed:
            self._closed = True
            self._stack.close()


def _probe(*, offline=False):
    """Run a native strict-mode RGB-D capture; callers isolate it in a child."""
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
        renderer = OvrTxRenderer(model, data, 96, 64, _environment=False, offline=offline)
        rgb, depth = renderer.render_rgbd(data, "probe")
        center = depth[30:34, 46:50]
        if not np.allclose(center, 1.20, rtol=0., atol=.006) or not np.isposinf(depth[0, 0]):
            raise RuntimeError("OVRTX probe failed the axial depth check")
        red, green, blue = rgb[30:34, 46:50].reshape(-1, 3).mean(axis=0)
        if not red > max(green, blue) + 5:
            raise RuntimeError("OVRTX probe failed the expected RGB target check")
        return dict(renderer.render_profile(), available=True, reason=None)
    except (ImportError, OSError, RuntimeError, ValueError, KeyError) as error:
        return {"available": False, "backend": "ovrtx", "reason": str(error)}
    finally:
        if renderer is not None:
            renderer.close()



def probe():
    return _probe()


def probe_pathtrace():
    return _probe(offline=True)
