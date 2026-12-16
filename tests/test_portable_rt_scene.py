from pathlib import Path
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
        return studio.Part(name=name, mesh=(vertices, None, coords, np.array([[0, 1, 2]])),
                           color=(.5, .6, .7, 1), rough=.4, metal=.1, geom=None, maps=maps)
    monkeypatch.setattr(studio, "author_parts", lambda _: (
        [part("first", uv, {"color": 0}), part("shared", uv, {"color": 0}), part("plain", None, {})],
        {0: pixels}))
    scene = RigidScene(model, data)
    first, shared, plain = scene.meshes
    assert scene.material_mode == "opaque-pbr-color-texture"
    np.testing.assert_array_equal(first.uv, uv)
    np.testing.assert_array_equal(first.texture[..., :3], pixels)
    np.testing.assert_array_equal(first.texture[..., 3], 255)
    np.testing.assert_allclose(first.rgb, [.5, .6, .7], rtol=1e-6)
    assert first.texture is shared.texture and first.texture.dtype == np.uint8
    assert not first.texture.flags.writeable and not first.uv.flags.writeable
    assert first.texture.flags.c_contiguous and first.uv.dtype == np.float32
    assert plain.texture is None
    np.testing.assert_array_equal(plain.uv, np.zeros((3, 2)))


def test_portable_preserves_cycles_material_factors(monkeypatch):
    from embodiedosworld.rendering import studio
    model,data=_model()
    vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
    geometry=(vertices,None,None,np.array([[0,1,2]]))
    part=studio.Part("east wall",geometry,(.8,.7,.6,1.),.5)
    monkeypatch.setattr(studio,"author_parts",lambda _:([part],{}))
    scene=RigidScene(model,data)
    np.testing.assert_allclose(scene.meshes[0].rgb,[.8,.7,.6])
    np.testing.assert_array_equal(scene.meshes[0].positions,vertices)
    assert part.mesh is geometry


def test_portable_emission_strength_matches_cycles(monkeypatch):
    from embodiedosworld.rendering import studio

    model, data = _model()
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    geometry = (vertices, None, None, np.array([[0, 1, 2]]))
    draws = [studio.Part(str(i), geometry, color, .5, glow=.065)
             for i, color in enumerate(((.01, .1, 1., 1.), (1., .5, .01, 1.)))]
    monkeypatch.setattr(studio, "author_parts", lambda _: (draws, {}))
    scene = RigidScene(model, data)
    assert [mesh.emission for mesh in scene.meshes] == [4., 4.]
    assert not np.array_equal(scene.meshes[0].rgb, scene.meshes[1].rgb)
    draws[0].maps["emissive"] = "unsupported"
    assert len(RigidScene(model, data).meshes) == 2  # USD owns the retained scene.
    model, data = _model()
    monkeypatch.setattr(studio, "author_parts", lambda _: (draws, {"unsupported": np.zeros((1, 1, 3), np.uint8)}))
    with pytest.raises(ValueError, match="emissive textures"):
        RigidScene(model, data)


def test_portable_keeps_backdrop_geometry_but_preserves_shared_shadow_exclusions(monkeypatch):
    from embodiedosworld.rendering import studio

    model, data = _model()
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = (vertices, None, None, np.array([[0, 1, 2]]))
    draws = [studio.Part(name, mesh, (1., 1., 1., 1.), .5)
             for name in ("world/wall", "world/fixture:horizon:garden", "world/fixture:pane:window")]
    monkeypatch.setattr(studio, "author_parts", lambda _: (draws, {}))
    scene = RigidScene(model, data)
    assert len(scene.meshes) == 3  # No camera/depth-visible triangles are discarded.
    assert [mesh.casts_shadow for mesh in scene.meshes] == [True, False, False]
    for exported in scene.meshes:
        np.testing.assert_array_equal(exported.positions, vertices)
        np.testing.assert_array_equal(exported.triangles, [[0, 1, 2]])


def test_portable_packets_use_radiometry_and_raw_sky():
    model,data=_model();scene=RigidScene(model,data)
    from embodiedosworld.rendering.lighting import lights as usd_lights
    lights=scene.lights(data);key=usd_lights(scene.lighting)[0]
    direction = -np.asarray(key["xformOp:transform"])[2,:3]
    assert lights.dtype==np.float32 and lights.flags.c_contiguous
    np.testing.assert_allclose(lights[0,2,:3],np.asarray(key["inputs:color"])*key["inputs:intensity"]*np.pi)
    np.testing.assert_allclose(lights[0,1,:3],direction/np.linalg.norm(direction))
    assert lights[0,2,3]==pytest.approx(np.tan(np.deg2rad(key["inputs:angle"])/2))
    start,w,h,kind=lights[-1,0]
    assert start==1 and kind==4 and len(lights)==start+int(np.ceil(w*h/4))+1
    assert scene.exposure==1  # AgX output stage owns the sole EV application


def test_portable_area_emitter_keeps_real_dimensions():
    from pxr import Usd, UsdLux, UsdGeom, Gf
    model,data=_model();scene=RigidScene(model,data)
    scene.lighting = Usd.Stage.CreateInMemory()
    lamp = UsdLux.RectLight.Define(scene.lighting, "/Lamp")
    lamp.CreateIntensityAttr(1.8/np.pi)
    lamp.CreateColorAttr((1.,.67,.39))
    lamp.CreateWidthAttr(.71)
    lamp.CreateHeightAttr(.045)
    UsdGeom.Xformable(lamp).AddTransformOp().Set(Gf.Matrix4d().SetTranslate(Gf.Vec3d(1,2,3)))
    packet=scene.lights(data)[0]
    np.testing.assert_allclose(packet[0],[1,2,3,3])
    np.testing.assert_allclose(packet[1],[0,0,-1,0])
    np.testing.assert_allclose(packet[2,:3],np.asarray([1.,.67,.39])*1.8)
    assert packet[2,3]==pytest.approx(.355)
    assert packet[3,0]==pytest.approx(.0225)


def test_portable_ies_packet_has_shared_samples_and_radiometric_scale():
    from embodiedosworld.rendering import lighting
    from embodiedosworld.rendering.lighting import IES_SAMPLES
    from pxr import Usd, UsdLux, Sdf
    model, data = _model()
    scene = RigidScene(model, data)
    scene.lighting = Usd.Stage.CreateInMemory()
    lamp = UsdLux.SphereLight.Define(scene.lighting, "/Lamp")
    lamp.CreateIntensityAttr(11./177.83)
    lamp.CreateExposureAttr(float(np.log2(.32)))
    lamp.CreateRadiusAttr(.036)
    UsdLux.ShapingAPI.Apply(lamp.GetPrim()).CreateShapingIesFileAttr(Sdf.AssetPath(str(Path(lighting.__file__).with_name("opal.ies"))))
    packet = scene.lights(data)
    start, count = packet[0,3,2:].astype(int)
    np.testing.assert_array_equal(packet[start:start+count,0,:2], IES_SAMPLES)
    assert packet[-1,0,0] == start+count  # HDR texels follow the photometry table.
    assert packet[-1,1,0] == 1  # Only the emitter, not table/texels, is sampled as a light.
    for angle, candela in IES_SAMPLES:
        irradiance = packet[0,2,0]*packet[0,3,1]*candela/(4*np.pi)
        assert irradiance == pytest.approx(11*.32*candela/177.83, rel=1e-6)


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
    from pxr import Usd
    stage = Usd.Stage.Open(str(path))
    product = stage.GetPrimAtPath('/Render/Camera_0')
    assert product.GetAttribute('omni:rtx:rendermode').Get() == 'PathTracing'
    assert product.GetAttribute('omni:rtx:pt:samplesPerPixel').Get() == 32
    assert product.GetAttribute('omni:rtx:pt:adaptiveSampling:enabled').Get() is False
    assert product.GetAttribute('omni:rtx:pt:lightCache:enabled').Get() is False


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


def test_environment_preserves_panorama_and_clamps_only_solar_disc(monkeypatch,tmp_path):
    from embodiedosworld.rendering import ibl,portable_rt_scene
    image=np.full((16,32,3),.7,np.float32);image[0,0]=100
    monkeypatch.setattr(ibl,"_radiance",lambda _:image.copy())
    portable_rt_scene._environment.cache_clear()
    packet=portable_rt_scene._environment(tmp_path/"sky.hdr",.85,12.)
    np.testing.assert_allclose(packet[:-1].reshape(-1,4)[:image.shape[0]*image.shape[1],:3].reshape(image.shape),np.minimum(image,12)*.85)
    np.testing.assert_array_equal(packet[-1,0],[0,32,16,4])
    assert not packet.flags.writeable
    portable_rt_scene._environment.cache_clear()


@pytest.mark.parametrize("role", ["roughness", "orm"])
def test_portable_roughness_map_overrides_scalar_without_srgb_decode(monkeypatch, role):
    from embodiedosworld.rendering import studio

    model, data = _model()
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    geometry = (vertices, None, None, np.array([[0, 1, 2]]))
    values = np.array([[0, 60, 127, 255]], dtype=np.uint8)
    pixels = np.repeat(values[..., None], 3, axis=2)
    if role == "orm":
        pixels[..., 0], pixels[..., 2] = 255, 0
    part = studio.Part("world/table", geometry, (1., 1., 1., 1.), 1., maps={role: 0})
    monkeypatch.setattr(studio, "author_parts", lambda _: ([part, part], {0: pixels}))
    first, second = RigidScene(model, data).meshes
    assert first.roughness == 1. and first.texture is None
    assert first.roughness_texture is second.roughness_texture
    np.testing.assert_array_equal(first.roughness_texture[..., 0], values)
    assert not first.roughness_texture.flags.writeable
    np.testing.assert_array_equal(pixels[..., 1], values)


@pytest.mark.parametrize("shape", [(3, 5), (3, 2049), (5, 4097)])
def test_sky_packing_partial_packets_and_size_limit(monkeypatch, tmp_path, shape):
    from embodiedosworld.rendering import ibl, portable_rt_scene
    h, w = shape
    image = np.arange(h*w*3, dtype=np.float32).reshape(h,w,3)/10000
    monkeypatch.setattr(ibl, "_radiance", lambda _: image.copy())
    portable_rt_scene._environment.cache_clear()
    packet = portable_rt_scene._environment(tmp_path/"odd.hdr", .85, 12.)
    _, width, height, _ = packet[-1,0].astype(int)
    assert width <= 2048
    factor = max(1, (w+2047)//2048)
    expected = np.array([np.minimum(image[y:y+factor,x:x+factor],12.).mean((0,1))*.85
                         for y in range(0,h,factor) for x in range(0,w,factor)])
    texels = packet[:-1].reshape(-1,4)
    np.testing.assert_allclose(texels[:width*height,:3], expected, rtol=2e-6)
    assert not texels[width*height:].any()
    assert not texels[:,3].any()
    portable_rt_scene._environment.cache_clear()


def test_portable_shaping_cone_maps_to_angular_profile():
    from pxr import Usd, UsdLux
    from embodiedosworld.rendering.ibl import intensity
    from embodiedosworld.rendering.lighting import lights
    scene = RigidScene.__new__(RigidScene)
    scene.environment = np.zeros((1,4,4), np.float32)
    scene.lighting = Usd.Stage.CreateInMemory()
    lamp = UsdLux.SphereLight.Define(scene.lighting, "/Lamp")
    lamp.CreateIntensityAttr(2.)
    shaping = UsdLux.ShapingAPI.Apply(lamp.GetPrim())
    shaping.CreateShapingConeAngleAttr(30.)
    shaping.CreateShapingConeSoftnessAttr(.5)
    packet = scene.lights(None)
    source = lights(scene.lighting)[0]
    start, count = packet[0,3,2:].astype(int)
    for angle in (0., 15., 22.5, 30., 45.):
        samples = packet[start:start+count,0,:2]
        value = np.interp(angle, samples[:,0], samples[:,1])
        irradiance = packet[0,2,0]*packet[0,3,1]*value/(4*np.pi)
        assert irradiance == pytest.approx(intensity(source, np.cos(np.deg2rad(angle))), abs=1e-6)


def test_portable_keeps_distinct_ies_profiles(tmp_path):
    from pxr import Usd, UsdLux, Sdf
    from embodiedosworld.rendering.lighting import IES
    scene = RigidScene.__new__(RigidScene)
    scene.environment = np.zeros((1,4,4), np.float32)
    scene.lighting = Usd.Stage.CreateInMemory()
    for i, peak in enumerate((445, 890)):
        path = tmp_path / f"profile{i}.ies"
        path.write_text(IES.replace("445 432", f"{peak} 432"))
        lamp = UsdLux.SphereLight.Define(scene.lighting, f"/Lamp{i}")
        lamp.CreateIntensityAttr(11./177.83)
        lamp.CreateExposureAttr(float(np.log2(.32)))
        UsdLux.ShapingAPI.Apply(lamp.GetPrim()).CreateShapingIesFileAttr(Sdf.AssetPath(str(path)))
    packet = scene.lights(None)
    starts = packet[:2,3,2].astype(int)
    assert starts[0] != starts[1]
    np.testing.assert_array_equal(packet[starts,0,1], [445,890])
    assert packet[-1,1,0] == 2
    assert packet[-1,0,0] == 2+38
