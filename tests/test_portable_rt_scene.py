from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import camera
from embodiedosworld.rendering.ovrtx_backend import OvrTxRenderer, _renderer_config
from embodiedosworld.rendering.ovrtx_scene import OFFLINE_MODE, write_scene
from embodiedosworld.rendering.portable_rt_scene import RigidScene


def _model():
    model = mj.MjModel.from_xml_string("""
        <mujoco><worldbody>
        <geom type="plane" size="2 2 .1"/>
        <body mocap="true" pos="0 0 .2"><geom type="box" size=".1 .1 .1"/></body>
        <camera name="test" pos="0 0 1.2" fovy="60"/>
        </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def test_portable_transforms_track_mocap_without_rebuilding_meshes():
    model, data = _model()
    scene = RigidScene(model, data)
    before = scene.transforms(data)
    mesh_ids = tuple(id(mesh.positions) for mesh in scene.meshes)
    data.mocap_pos[0, 0] += .125
    mj.mj_forward(model, data)
    after = scene.transforms(data)
    assert after.dtype == np.float32 and after.flags.c_contiguous
    changed = np.flatnonzero(np.any(before != after, axis=(1, 2)))
    assert len(changed) == 1
    assert after[changed[0], 0, 3] - before[changed[0], 0, 3] == pytest.approx(.125)
    assert tuple(id(mesh.positions) for mesh in scene.meshes) == mesh_ids


def test_portable_camera_calibration_matches_sdk():
    model, data = _model()
    scene = RigidScene(model, data)
    eye, rotation, K = scene.camera(data, "test", 640, 480)
    direct = camera.Camera(SimpleNamespace(model=model, data=data), "test")
    np.testing.assert_allclose(K, direct.K)
    np.testing.assert_allclose(eye, direct.T_world_camera[:3, 3])
    np.testing.assert_allclose(rotation @ [0, 0, -1], direct.T_world_camera[:3, 2])


def test_wsl_prefers_opengl_but_allows_explicit_vulkan(monkeypatch):
    monkeypatch.setattr(camera.sys, "platform", "linux")
    monkeypatch.setattr(camera.platform, "release", lambda: "6.6.87.2-microsoft-standard-WSL2")
    monkeypatch.delenv("EOW_FILAMENT_API", raising=False)
    assert camera._filament_api() == "opengl"
    monkeypatch.setenv("EOW_FILAMENT_API", "vulkan")
    assert camera._filament_api() == "vulkan"


def test_reference_uses_path_tracing_only(tmp_path):
    fake = SimpleNamespace(RendererConfig=lambda **kwargs: kwargs)
    config = _renderer_config(fake, offline=True)
    assert config["enable_pathtracing"] is True
    assert not config["enable_realtimepathtracing"] and not config["enable_minimal"]
    model, data = _model()
    path = tmp_path/"scene.usda"
    write_scene(path, model, data, 640, 480, environment=False, mode=OFFLINE_MODE)
    text = path.read_text()
    assert 'omni:rtx:rendermode = "PathTracing"' in text
    assert "omni:rtx:pt:samplesPerPixel = 32" in text
    assert "omni:rtx:pt:adaptiveSampling:enabled = false" in text


def test_reference_never_returns_unconverged_frame():
    calls = []

    class Native:
        def step(self, **args):
            calls.append(args)
            return {"camera": SimpleNamespace(frames=[SimpleNamespace(converged=len(calls) >= 2)])}

    renderer = OvrTxRenderer.__new__(OvrTxRenderer)
    renderer._offline = True
    renderer._renderer = Native()
    renderer._time = .25
    renderer._ordinal = 5
    _, frames = renderer._render_frames({"test": "camera"}, .5)
    assert frames["test"].converged
    assert [c["delta_time"] for c in calls] == [.25, 0]
    assert [c["ordinal"] for c in calls] == [5, 5]


@pytest.mark.parametrize(("backend", "module", "class_name"), [
    ("metal-rt", "metal_rt_backend", "MetalRenderer"),
    ("vulkan-rt", "vulkan_backend", "VulkanRenderer"),
])
def test_renderer_dispatches_explicit_portable_backend(monkeypatch, backend, module, class_name):
    import sys

    calls = []

    def native(*args, **kwargs):
        calls.append((args, kwargs))
        return object()

    key = f"embodiedosworld.rendering.{module}"
    monkeypatch.setitem(sys.modules, key, SimpleNamespace(**{class_name: native}))
    selected, renderer = camera._Renderer._create_rt(
        SimpleNamespace(profile="realtime-rt", backend=backend), "m", "d", (640, 480))
    assert selected == backend and renderer is not None
    assert calls == [(("m", "d", 640, 480), {})]


def test_ovrtx_offline_is_explicit_and_wsl_does_not_route_native_ovrtx(monkeypatch):
    import sys

    captured = []
    monkeypatch.setitem(
        sys.modules, "embodiedosworld.rendering.ovrtx_backend",
        SimpleNamespace(OvrTxRenderer=lambda *args, **kw: captured.append(kw)))
    config = SimpleNamespace(profile="pathtrace-reference", backend="ovrtx")
    monkeypatch.setattr(camera, "_wsl2", lambda: False)
    assert camera._Renderer._create_rt(config, "m", "d", (640, 480))[0] == "ovrtx"
    assert captured == [{"offline": True}]
    monkeypatch.setattr(camera, "_wsl2", lambda: True)
    with pytest.raises(ValueError, match="WSL2 may use vulkan-rt"):
        camera._Renderer._create_rt(config, "m", "d", (640, 480))
