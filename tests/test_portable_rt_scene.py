from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import camera
from embodiedosworld.rendering.ovrtx_backend import OvrTxRenderer, _renderer_config
from embodiedosworld.rendering.ovrtx_scene import OFFLINE_MODE, write_scene
from embodiedosworld.rendering.portable_rt_scene import RigidScene, mesh_normals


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


def test_portable_preserves_color_texels_uvs_and_shares_image_zero(monkeypatch):
    from embodiedosworld.rendering import studio

    model, data = _model()
    vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    uv = np.array([[-.25, .75], [2.5, .75], [0., 3.]], dtype=np.float32)
    pixels = np.array([[[0, 64, 255], [255, 128, 0]], [[10, 20, 30], [200, 150, 100]]], dtype=np.uint8)
    def part(name, coords, maps):
        return SimpleNamespace(name=name, mesh=(vertices, None, coords, np.array([[0, 1, 2]])),
                               color=(.5, .6, .7, 1), rough=.4, metal=.1, geom=None, maps=maps)
    monkeypatch.setattr(studio, "parts", lambda _: (
        [part("first", uv, {"color": 0}), part("shared", uv, {"color": 0}), part("plain", None, {})],
        {0: pixels}))
    scene = RigidScene(model, data)
    first, shared, plain = scene.meshes
    assert scene.material_mode == "opaque-pbr-color-texture"
    np.testing.assert_array_equal(first.uv, uv)
    np.testing.assert_array_equal(first.texture[..., :3], pixels)
    np.testing.assert_array_equal(first.texture[..., 3], 255)
    np.testing.assert_allclose(first.rgb, [.5, .6, .7])
    assert first.texture is shared.texture and first.texture.dtype == np.uint8
    assert not first.texture.flags.writeable and not first.uv.flags.writeable
    assert first.texture.flags.c_contiguous and first.uv.dtype == np.float32
    assert plain.texture is None
    np.testing.assert_array_equal(plain.uv, np.zeros((3, 2)))


def test_portable_lights_follow_world_transform_activation_and_spot_parameters():
    model = mj.MjModel.from_xml_string("""
      <mujoco><worldbody>
        <geom type="box" size=".1 .1 .1"/><camera name="test" pos="0 0 2"/>
        <light directional="true" dir="0 0 -1" diffuse=".2 .4 .6"/>
        <body mocap="true" pos="1 2 3" quat=".70710678 0 0 .70710678">
          <light pos=".5 0 0" dir="1 0 0" cutoff="30" exponent="4"
                 attenuation="1 .2 .3" diffuse=".7 .5 .2" castshadow="false"/>
        </body>
        <light cutoff="180"/><light active="false"/>
      </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    scene = RigidScene(model, data)
    lights = scene.lights(data)
    assert lights.shape == (4, 4, 4) and lights.dtype == np.float32 and lights.flags.c_contiguous
    np.testing.assert_array_equal(lights[:, 0, 3], [0, 1, 2, 4])  # world lights precede body lights
    np.testing.assert_allclose(lights[0, 2, :3], np.array([.2, .4, .6])*np.pi)
    spot = lights[2]
    np.testing.assert_allclose(spot[0, :3], [1, 2.5, 3], atol=1e-7)
    np.testing.assert_allclose(spot[1, :3], [0, 1, 0], atol=1e-7)
    assert spot[1, 3] == pytest.approx(np.cos(np.deg2rad(30)))
    np.testing.assert_allclose(spot[3], [1, .2, .3, 4])
    data.mocap_pos[0, 2] += 2
    mj.mj_forward(model, data)
    assert scene.lights(data)[2, 0, 2] == 5
    model.light_active[:] = False
    assert scene.lights(data).shape == (1, 4, 4)
    model.light_active[2] = True
    assert scene.lights(data).shape == (2, 4, 4)


def test_portable_light_types_respect_explicit_point_and_legacy_directional():
    scene = RigidScene.__new__(RigidScene)
    values = dict(light_active=np.array([True, True, True]), light_cutoff=np.array([30., 45., 90.]),
                  light_diffuse=np.ones((3, 3)), light_attenuation=np.ones((3, 3)),
                  light_exponent=np.array([1., 2., 3.]))
    data = SimpleNamespace(light_xpos=np.zeros((3, 3)), light_xdir=np.array([[0., 0., -2.]]*3))
    if hasattr(mj, "mjtLightType"):
        scene.model = SimpleNamespace(**values, light_type=np.array([
            int(mj.mjtLightType.mjLIGHT_POINT), int(mj.mjtLightType.mjLIGHT_DIRECTIONAL),
            int(mj.mjtLightType.mjLIGHT_SPOT)]))
        np.testing.assert_array_equal(scene.lights(data)[:, 0, 3], [1, 0, 1])
    scene.model = SimpleNamespace(**values, light_directional=np.array([False, True, False]))
    lights = scene.lights(data)
    np.testing.assert_array_equal(lights[:, 0, 3], [2, 0, 1])
    np.testing.assert_allclose(lights[:, 1, :3], [[0., 0., -1.]]*3)


def test_authored_normals_are_normalized_and_zero_keeps_geometric_fallback():
    positions = np.zeros((3, 3), dtype=np.float32)
    source = np.array([[0., 0., 2.], [3., 0., 0.], [0., 0., 0.]])
    normals = mesh_normals(source, positions)
    np.testing.assert_array_equal(normals, [[0, 0, 1], [1, 0, 0], [0, 0, 0]])
    assert source[0, 2] == 2 and normals.flags.c_contiguous
    np.testing.assert_array_equal(mesh_normals(None, positions), positions)
    with pytest.raises(ValueError, match="normals"):
        mesh_normals(np.full((3, 3), np.nan), positions)
    model, data = _model()
    for mesh in RigidScene(model, data).meshes:
        assert mesh.normals.shape == mesh.positions.shape and not mesh.normals.flags.writeable
        np.testing.assert_allclose(np.linalg.norm(mesh.normals, axis=1), 1, atol=1e-6)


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


def test_authored_ambient_and_emitter_radius_are_packed_without_changing_direct_units():
    model = mj.MjModel.from_xml_string('''
      <mujoco><worldbody>
        <geom type="box" size=".1 .1 .1"/><camera name="test" pos="0 0 2"/>
        <light directional="true" dir="0 0 -1" diffuse=".2 .4 .6" ambient=".02 .03 .04"/>
        <light pos="0 0 1" bulbradius=".07" ambient=".01 .02 .03"/>
      </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    scene = RigidScene(model, data)
    lights = scene.lights(data)
    assert lights.shape == (4, 4, 4)
    assert scene.exposure == 1.0
    np.testing.assert_allclose(lights[0, 2, :3], np.array([.2, .4, .6])*np.pi)
    np.testing.assert_allclose(lights[:2, 2, 3], [.00465, .07])
    assert lights[2, 0, 3] == 3
    np.testing.assert_allclose(lights[2, 2, :3], [.03, .05, .07])
    model.light_active[:] = False
    assert scene.lights(data).shape == (1, 4, 4)


def test_studio_environment_preserves_constant_radiance_and_world_orientation(monkeypatch):
    from embodiedosworld.rendering import ibl, portable_rt_scene

    h, w = 128, 256
    theta, phi = np.meshgrid((np.arange(w)+.5)*2*np.pi/w-np.pi,
                            (np.arange(h)+.5)*np.pi/h)
    # Put different low-frequency lobes on each panorama axis. Percentile
    # clipping affects only 2% of this smooth signal and must not flip axes.
    image = np.stack((1+.1*np.sin(phi)*np.cos(theta),
                      1+.1*np.sin(phi)*np.sin(theta), 1+.1*np.cos(phi)), axis=-1)
    monkeypatch.setattr(ibl, "_radiance", lambda _: image.copy())
    portable_rt_scene._studio_environment.cache_clear()
    try:
        packet = portable_rt_scene._studio_environment()[0]
        assert packet[0, 3] == 4
        np.testing.assert_allclose(packet[0, :3], 1., atol=.001)
        np.testing.assert_allclose(packet[1:, :3], np.diag([.1, -.1, .1]), atol=.001)
        monkeypatch.setattr(ibl, "_radiance", lambda _: np.full((h, w, 3), .7))
        portable_rt_scene._studio_environment.cache_clear()
        packet = portable_rt_scene._studio_environment()[0]
        np.testing.assert_allclose(packet[0, :3], .7, atol=1e-6)
        np.testing.assert_allclose(packet[1:, :3], 0., atol=1e-6)
    finally:
        portable_rt_scene._studio_environment.cache_clear()
