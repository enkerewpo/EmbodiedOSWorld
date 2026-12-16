"""CPU checks for the optional OVRTX integration; native RT is tested separately."""

from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering import ovrtx_backend as rt
from embodiedosworld.rendering.ovrtx_scene import (
    DEPTH_VAR, RGB_VAR,
    row_transform, write_scene,
)
from embodiedosworld.rendering.lighting import build_lighting, description, lights


def _scene():
    model = mj.MjModel.from_xml_string("""
    <mujoco><worldbody>
        <geom name="table" type="box" size=".5 .5 .025"/>
        <body name="target" mocap="true" pos="0 0 .2">
            <geom type="box" size=".04 .04 .07" rgba=".9 .1 .1 1"/>
            <light pos="0 0 .1" dir="1 0 -1"/>
        </body>
        <camera name="external" pos="0 0 1"/>
        <camera name="wrist" pos=".1 0 .8"/>
    </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def test_retained_usd_exports_known_sensors_and_tracks_mocap(tmp_path):
    model, data = _scene()
    path = tmp_path / "scene.usda"
    cameras, dynamic, hdr = write_scene(path, model, data, 128, 96, environment=False)
    assert cameras == {"external": 0, "wrist": 1}
    assert dynamic == {"/World/Mesh_1": 1}
    assert hdr is None
    assert list(tmp_path.glob("Texture_*.tif"))
    scene = path.read_text()
    assert 'metersPerUnit = 1' in scene
    assert 'upAxis = "Z"' in scene
    assert 'token omni:rtx:rendermode = "RealTimePathTracing"' in scene
    from pxr import Usd
    stage = Usd.Stage.Open(str(path))
    assert list(map(str, stage.GetPrimAtPath('/Render/Camera_0').GetRelationship('orderedVars').GetTargets())) == [f'/Render/{RGB_VAR}', f'/Render/{DEPTH_VAR}']
    assert 'frameGenerationInterpolatedFrameCount = 0' in scene
    assert RGB_VAR == 'HdrColor'


def test_usd_parses_if_openusd_is_available(tmp_path):
    Usd = pytest.importorskip("pxr.Usd")
    from pxr import UsdGeom, UsdRender, UsdShade

    model, data = _scene()
    path = tmp_path / "scene.usda"
    write_scene(path, model, data, 128, 96, environment=False)
    stage = Usd.Stage.Open(str(path))
    assert UsdGeom.GetStageUpAxis(stage) == "Z" and UsdGeom.GetStageMetersPerUnit(stage) == 1
    dome = UsdGeom.Xformable(stage.GetPrimAtPath("/World/Environment"))
    rotation = np.asarray(dome.GetLocalTransformation())[:3, :3]
    np.testing.assert_allclose([0, 1, 0] @ rotation, [0, -1, 0])
    np.testing.assert_allclose([0, 0, 1] @ rotation, [0, 0, 1])
    prim = stage.GetPrimAtPath("/Render/Camera_1")
    product = UsdRender.Product(prim)
    assert tuple(product.GetResolutionAttr().Get()) == (128, 96)
    assert str(product.GetCameraRel().GetTargets()[0]) == "/World/Camera_1"
    assert [str(p) for p in product.GetOrderedVarsRel().GetTargets()] == [
        f"/Render/{RGB_VAR}", f"/Render/{DEPTH_VAR}"]
    assert prim.GetAttribute("omni:rtx:rendermode").Get() == rt.MODE
    camera = UsdGeom.Camera(stage.GetPrimAtPath("/World/Camera_1"))
    matrix = UsdGeom.Xformable(camera).GetLocalTransformation()
    np.testing.assert_allclose(np.asarray(matrix), row_transform(data.cam_xpos[1], data.cam_xmat[1]))
    table = stage.GetPrimAtPath("/World/Mesh_0")
    material, _ = UsdShade.MaterialBindingAPI(table).ComputeBoundMaterial()
    shader, *_ = material.ComputeSurfaceSource()
    assert shader.GetIdAttr().Get() == "UsdPreviewSurface"
    assert shader.GetInput("diffuseColor").HasConnectedSource()


def test_rt_config_enables_ray_tracing_only():
    class Config:
        def __init__(self, **options):
            self.__dict__.update(options)

    config = rt._renderer_config(SimpleNamespace(RendererConfig=Config))
    assert config.enable_realtimepathtracing is True
    assert config.enable_pathtracing is False and config.enable_minimal is False
    assert config.active_cuda_gpus == "0"


def test_native_aov_decode_inverts_reverse_z_and_validates_shapes(monkeypatch):
    rgba = np.arange(24, dtype=np.float32).reshape(2, 3, 4)
    near, far = .02, 100.
    expected = np.array([[1.1, 2.2, np.inf], [3.3, 4.4, 5.5]], dtype=np.float32)
    depth = ((near*far/expected-near)/(far-near)).clip(0)[..., None]
    images = {RGB_VAR: rgba, DEPTH_VAR: depth}
    monkeypatch.setattr(rt, "_read_aov", lambda _frame, name, _device: images[name])
    rgb, axial = rt._decode(None, 2, 3, None, near, far)
    from embodiedosworld.rendering.display import display_rgb
    np.testing.assert_array_equal(rgb, display_rgb(rgba[:, :, :3]))
    np.testing.assert_allclose(axial, expected, rtol=1e-6)
    assert rgb.flags.c_contiguous and axial.flags.c_contiguous
    depth[0, 0, 0] = np.nan
    with pytest.raises(RuntimeError, match="invalid reverse-Z depth"):
        rt._decode(None, 2, 3, None, near, far)
    depth[0, 0, 0] = 0.
    with pytest.raises(RuntimeError, match="unexpected HdrColor"):
        rt._decode(None, 3, 2, None, near, far)


@pytest.mark.parametrize("invalid", [-.01, 1.01, np.inf, -np.inf])
def test_depth_rejects_values_outside_reverse_z(monkeypatch, invalid):
    images = {RGB_VAR: np.zeros((1, 1, 4), dtype=np.float16),
              DEPTH_VAR: np.array([[[invalid]]], dtype=np.float32)}
    monkeypatch.setattr(rt, "_read_aov", lambda _frame, name, _device: images[name])
    with pytest.raises(RuntimeError, match="invalid reverse-Z depth"):
        rt._decode(None, 1, 1, None, .1, 100)


def test_depth_is_axial_including_off_axis_and_maps_misses(monkeypatch):
    # Measured on the 1.20 m plane on GB10, with near=.02 and far=100.
    images = {RGB_VAR: np.zeros((3, 5, 4), dtype=np.float32),
              DEPTH_VAR: np.full((3, 5, 1), .016469961032271385, dtype=np.float32)}
    images[DEPTH_VAR][0, 0] = 0
    images[DEPTH_VAR][2, 4] = 1
    monkeypatch.setattr(rt, "_read_aov", lambda _frame, name, _device: images[name])
    _, axial = rt._decode(None, 3, 5, None, .02, 100)
    np.testing.assert_allclose(axial[1], 1.2, atol=1e-6)
    assert np.isposinf(axial[0, 0])
    assert axial[2, 4] == pytest.approx(.02)


def test_usd_ignores_mujoco_lights_and_uses_shared_rig_exposure(tmp_path):
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
        <geom type="box" size=".5 .5 .025"/>
        <light type="directional" dir="1 0 -1" diffuse=".6 .4 .2"/>
        <light pos="0 0 1" diffuse=".3 .3 .3"/>
        <light active="false"/>
        <camera name="external" pos="0 0 1"/>
    </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    path = tmp_path / "scene.usda"
    write_scene(path, model, data, 128, 96, environment=False)
    scene = path.read_text()
    assert 'def DistantLight "Light_0"' in scene
    assert 'def SphereLight' not in scene
    assert '"Light_1"' not in scene
    rig = build_lighting(model, data, environment_image=".")
    from pxr import Usd
    assert lights(Usd.Stage.Open(str(path)))[0]['inputs:intensity'] == pytest.approx(lights(rig)[0]['inputs:intensity'])
    assert 'float exposure:fStop = 1' in scene
    assert 'float exposure:time = 1' in scene
    assert Usd.Stage.Open(str(path)).GetPrimAtPath('/World/Camera_0').GetAttribute('omni:rtx:autoExposure:enabled').Get() is False


def test_camera_leaves_hdr_unexposed_for_common_agx():
    model, data = _scene()
    from embodiedosworld.rendering.usd_scene import Scene
    stage = Scene(model, data, 128, 96, environment=False).stage
    prim = stage.GetPrimAtPath('/World/Camera_0')
    assert prim.GetAttribute('exposure:time').Get() == 1
    assert prim.GetAttribute('fStop').Get() == 0


def test_apartment_uses_layout_lamps_even_with_modeled_fixtures():
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
        <geom name="floor" type="plane" size="5 5 .1"/>
        <geom name="fixture:wall" type="box" size=".1 3 1.5"/>
        <site name="scene:apartment"/>
    </worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    rig = build_lighting(model, data, environment_image=".")
    text = rig.GetRootLayer().ExportToString()
    assert text.count('def DiskLight') == 6
    assert text.count('def DistantLight') == 1
    assert 'inputs:shadow:enable = false' not in text
    assert all(light['inputs:shadow:enable'] for light in lights(rig))


def test_batch_publishes_mocap_and_both_cameras_at_one_ordinal():
    model = mj.MjModel.from_xml_string("""<mujoco><worldbody>
        <geom name="floor" type="plane" size="5 5 .1"/>
        <site name="scene:apartment"/>
        <body mocap="true" pos="0 0 .2">
            <geom type="box" size=".04 .04 .07"/>
            <site name="skylight" pos="0 0 .1"/>
        </body>
        <camera name="external" pos="0 0 1"/>
        <camera name="wrist" pos=".1 0 .8"/>
    </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    scene = rt.OvrTxRenderer.__new__(rt.OvrTxRenderer)
    scene._model = model
    scene._geom_ids = np.array([1])
    scene._cam_ids = np.array([0, 1])
    scene._light_ids = np.array([0])
    rig = build_lighting(model, data, environment_image=".")
    scene._usd = SimpleNamespace(stage=rig, display={}, update=lambda data: None)
    scene._light_paths = (lights(rig)[0]["path"],)
    scene._light_signature = scene._lighting_key(lights(rig))
    scene._last_transforms = None
    scene._ordinal, scene._query, scene._attribute, scene._dtype = 1, object(), "omni:xform", "matrix"
    scene._stage_api = SimpleNamespace(make_dltensor=lambda values, **_: values,
                                       Scope=SimpleNamespace(ALL="all"),
                                       AttributeSemantic=SimpleNamespace(MATRIX="matrix"))
    operations = []

    def write(query, attr, ordinal, tensors, **kwargs):
        operations.append(("write", ordinal, tensors.copy()))
        return op

    def advance(ordinal, scope):
        operations.append(("publish", ordinal))
        return op

    op = SimpleNamespace(wait=lambda: None)
    scene._stage = SimpleNamespace(write_attribute=write, advance_write_floor=advance)
    scene._publish(data)
    assert operations[0][:2] == ("write", 2)
    assert operations[1] == ("publish", 2)
    np.testing.assert_allclose(operations[0][2][0, 3, :3], data.geom_xpos[1])
    np.testing.assert_allclose(operations[0][2][1:3, 3, :3], data.cam_xpos)
    np.testing.assert_allclose(operations[0][2][3, 3, :3], [0,0,0])
    direction=-np.asarray(lights(build_lighting(model,data,environment_image="."))[0]["xformOp:transform"])[2,:3]
    np.testing.assert_allclose(-operations[0][2][3, 2, :3],direction/np.linalg.norm(direction))
    scene._publish(data)
    assert len(operations) == 2
    data.mocap_pos[0, 0] += .1
    mj.mj_forward(model, data)
    scene._publish(data)
    assert operations[-1] == ("publish", 3)
    assert operations[-2][2][0, 3, 0] == pytest.approx(.1)
    assert operations[-2][2][3, 3, 0] == pytest.approx(0.)


def test_radiometric_area_units_and_solar_angle():
    stage = description(dict(floor=0, scene="patio", sun=(0,0,-1), lamps=[(0,0,2)],
                             park=".", lumens=22200))
    sun, disk, dome = lights(stage)
    assert sun["inputs:intensity"] == pytest.approx(4/np.pi)
    assert sun["inputs:angle"] == pytest.approx(np.degrees(.012))
    assert disk["inputs:intensity"] == pytest.approx(74/np.pi)
    assert disk["inputs:radius"] == pytest.approx(.185)
    assert disk["inputs:normalize"] and disk["inputs:shadow:enable"]


def test_physical_ies_preserves_candela_without_double_area_normalization():
    stage = description(dict(floor=0, modeled=True, sun=(0,0,-1), lamps=[(0,0,2)], park="."))
    light = lights(stage)[1]
    assert light["inputs:intensity"] * 2**light["inputs:exposure"] == pytest.approx(11*.32/177.83)
    assert not light["inputs:normalize"]
    assert not light["inputs:shaping:ies:normalize"]
    assert light["inputs:shaping:ies:file"].endswith("opal.ies")


def _material_scene(part, images):
    from embodiedosworld.rendering.usd_scene import Scene
    model, data = _scene()
    if not part.mesh:
        mesh = (np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]), np.tile([0.,0.,1.],(3,1)),
                np.zeros((3,2)), np.array([[0,1,2]]))
        part.mesh = mesh
    return Scene(model, data, environment=False, draws=[part], images=images)


def test_uv_origin_and_opengl_normal_relief_are_preserved(tmp_path):
    # An asymmetric height ramp h = .2*x + .4*y on an XY plane. The source
    # image's row coordinate points -Y, so patina's (-dx,+dy,1) is the world
    # normal (-.2,-.4,1) after converting the top-left UV to USD bottom-left.
    positions = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    uv = np.array([[0., 1.], [1., 1.], [0., 0.]])
    original = uv.copy()
    normal = np.array([-.2, -.4, 1.])
    normal /= np.linalg.norm(normal)
    texel = np.round((normal+1)*127.5).astype(np.uint8)
    part = SimpleNamespace(name="ramp", mesh=(positions, np.tile([0., 0., 1.], (3, 1)), uv,
                                 np.array([[0, 1, 2]])),
                           maps={"normal": "ramp"}, color=(1., 1., 1., 1.),
                           cast_shadow=True, visible_secondary=True, emission=0.,
                           rough=.5, metal=0., glow=0.)
    part.geom, part.static, part.inward_positive = None, True, False
    scene = _material_scene(part, {'ramp': np.tile(texel, (2,2,1))})
    from pxr import UsdGeom
    np.testing.assert_array_equal(UsdGeom.PrimvarsAPI(scene.mesh(0)).GetPrimvar('st').Get(), [[0,0],[1,0],[0,1]])
    np.testing.assert_array_equal(uv, original)
    text = scene.stage.GetRootLayer().ExportToString()
    assert 'inputs:sourceColorSpace = "raw"' in text
    assert 'inputs:scale = (2, 2, 2, 1)' in text
    assert 'inputs:bias = (-1, -1, -1, 0)' in text
    from PIL import Image
    encoded = np.asarray(Image.open(scene.directory/"Texture_0.tif"))[0, 0]
    decoded = encoded/255.*2-1
    np.testing.assert_allclose(decoded, normal, atol=1/255.)
    # Inverting the green channel would turn the .4 slope into a depression.
    assert decoded[1] < 0


def test_environment_uses_physical_park_with_solar_disc_clamped(tmp_path):
    from embodiedosworld.rendering.ibl import _radiance
    model,data=_scene();path=tmp_path/"scene.usda"
    _,_,hdr=write_scene(path,model,data,128,96)
    rig=build_lighting(model,data);text=path.read_text()
    assert hdr=="rooitou_park_2k.hdr"
    from pathlib import Path
    np.testing.assert_allclose(_radiance(tmp_path/"Environment.hdr"),np.minimum(_radiance(Path(next(x for x in lights(rig) if x["type"] == "DomeLight")["inputs:texture:file"])),12),rtol=.01,atol=.01)
    assert not (tmp_path/"IndirectEnvironment.hdr").exists()
    assert text.count('def DomeLight')==1
    assert 'inputs:shadow:enable = false' not in text
    assert 'float inputs:intensity = 0.85' in text
    from pxr import Usd
    stage = Usd.Stage.Open(str(path))
    assert stage.GetPrimAtPath('/World/Environment').GetAttribute('visibleInPrimaryRay').Get()


def test_shadow_links_preserve_backdrop_and_glass_primary_geometry(tmp_path, monkeypatch):
    from embodiedosworld.rendering import studio
    from embodiedosworld.rendering.studio import Part
    model, data = _scene()
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = (vertices, np.tile([0., 0., 1.], (3, 1)), np.zeros((3, 2)), np.array([[0, 1, 2]]))
    draws = [Part("world/fixture:horizon:1", mesh, (1., 1., 1., 1.), .5),
             Part("world/fixture:pane:2", mesh, (1., 1., 1., 1.), .5),
             Part("glass/window", mesh, (1., 1., 1., .14), .5),
             Part("world/wall", mesh, (1., 1., 1., 1.), .5)]
    monkeypatch.setattr(studio, "author_parts", lambda _model: (draws, {}))
    path = tmp_path/"scene.usda"
    write_scene(path, model, data, 128, 96, environment=False)
    text = path.read_text()
    from pxr import Usd
    stage = Usd.Stage.Open(str(path))
    for source in lights(stage):
        assert [str(p) for p in stage.GetPrimAtPath(source['path']).GetRelationship('collection:shadowLink:excludes').GetTargets()] == ['/World/Mesh_0', '/World/Mesh_1', '/World/Mesh_2']
    assert text.count('def Mesh "Mesh_') == 4
    assert 'token visibility = "invisible"' not in text
    meshes = text.split('def Mesh "Mesh_')[1:]
    assert len(meshes) == 4
    assert 'primvars:doNotCastShadows = 1' in meshes[0]  # Opaque backdrop.
    assert 'primvars:invisibleToSecondaryRays = 1' in meshes[0]
    assert all('invisibleToSecondaryRays' not in mesh for mesh in meshes[1:])
    assert 'primvars:doNotCastShadows = 1' in meshes[1]  # Opaque visual pane.
    assert 'doNotCastShadows' not in meshes[2]  # Preserve translucent glass depth.
    assert 'doNotCastShadows' not in meshes[3]  # Physical wall still blocks daylight.


def test_material_base_factor_matches_cycles_and_texture_decodes_once(tmp_path):
    from embodiedosworld.rendering.studio import Part
    part = Part("paint", (), (.5, .25, 1., .7), .5, maps={"color": "paint"})
    scene = _material_scene(part, {"paint": np.full((2, 2, 3), 128, np.uint8)})
    text = scene.stage.GetRootLayer().ExportToString()
    expected = part.color
    assert expected[0] == pytest.approx(.5, abs=1e-7)
    assert expected[1] == pytest.approx(.25, abs=1e-7)
    assert expected[2:] == pytest.approx((1., .7), abs=1e-7)
    np.testing.assert_allclose(scene.stage.GetPrimAtPath('/Materials/Material_0/color').GetAttribute('inputs:scale').Get(), expected)
    assert text.count('inputs:sourceColorSpace = "sRGB"') == 1
    from PIL import Image
    np.testing.assert_array_equal(np.asarray(Image.open(scene.directory/"Texture_0.tif")), 128)


def test_scalar_emission_matches_cycles_color_and_strength(tmp_path):
    from embodiedosworld.rendering.studio import Part
    part = Part("panel", (), (.1, .2, .3, 1.), .5, glow=.065)
    scene = _material_scene(part, {})
    np.testing.assert_allclose(scene.stage.GetPrimAtPath('/Materials/Material_0/Surface').GetAttribute('inputs:emissiveColor').Get(), [.4,.8,1.2])


@pytest.mark.parametrize("glow, factor", [(-1., -1.), (0., 0.), (.065, .9)])
def test_emissive_texture_is_linear_and_scaled_once(tmp_path, glow, factor):
    from embodiedosworld.rendering.studio import Part
    from PIL import Image
    pixels = np.array([[[16, 80, 240], [200, 12, 30]],
                       [[31, 127, 64], [128, 255, 0]]], dtype=np.uint8)
    part = Part("emitter", (), (.1, .2, .3, 1.), .5, maps={"emissive": "source"}, glow=glow)
    scene = _material_scene(part, {"source": pixels})
    text = scene.stage.GetRootLayer().ExportToString()
    assert 'inputs:emissiveColor.connect = </Materials/Material_0/emissive.outputs:rgb>' in text
    assert 'token inputs:sourceColorSpace = "raw"' in text
    assert f'inputs:scale = ({factor:.9g}, {factor:.9g}, {factor:.9g}, 1)' in text
    assert 'sourceColorSpace = "sRGB"' not in text
    np.testing.assert_array_equal(np.asarray(Image.open(scene.directory/"Texture_0.tif")), pixels)
