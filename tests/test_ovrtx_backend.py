"""CPU checks for the optional OVRTX integration; native RT is tested separately."""

from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering import ovrtx_backend as rt
from embodiedosworld.rendering.ovrtx_scene import DEPTH_VAR, RGB_VAR, row_transform, write_scene


def _scene():
    model = mj.MjModel.from_xml_string("""
    <mujoco><worldbody>
        <geom name="table" type="box" size=".5 .5 .025"/>
        <body name="target" mocap="true" pos="0 0 .2">
            <geom type="box" size=".04 .04 .07" rgba=".9 .1 .1 1"/>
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
    assert list(tmp_path.glob("Texture_*.png"))
    scene = path.read_text()
    assert 'metersPerUnit = 1' in scene
    assert 'upAxis = "Z"' in scene
    assert 'token omni:rtx:rendermode = "RealTimePathTracing"' in scene
    assert f'rel orderedVars = [</Render/{RGB_VAR}>, </Render/{DEPTH_VAR}>]' in scene
    assert 'frameGenerationInterpolatedFrameCount = 0' in scene


def test_usd_parses_if_openusd_is_available(tmp_path):
    Usd = pytest.importorskip("pxr.Usd")
    from pxr import UsdGeom, UsdRender, UsdShade

    model, data = _scene()
    path = tmp_path / "scene.usda"
    write_scene(path, model, data, 128, 96, environment=False)
    stage = Usd.Stage.Open(str(path))
    assert UsdGeom.GetStageUpAxis(stage) == "Z" and UsdGeom.GetStageMetersPerUnit(stage) == 1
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


def test_native_aov_decode_retains_metric_values_and_validates_shapes(monkeypatch):
    rgba = np.arange(24, dtype=np.uint8).reshape(2, 3, 4)
    depth = np.array([[[1.1], [2.2], [np.inf]], [[3.3], [4.4], [5.5]]], dtype=np.float32)
    images = {RGB_VAR: rgba, DEPTH_VAR: depth}
    monkeypatch.setattr(rt, "_read_aov", lambda _frame, name, _device: images[name])
    rgb, axial = rt._decode(None, 2, 3, None)
    np.testing.assert_array_equal(rgb, rgba[:, :, :3])
    np.testing.assert_array_equal(axial, depth[:, :, 0])
    assert rgb.flags.c_contiguous and axial.flags.c_contiguous
    depth[0, 0, 0] = np.nan
    with pytest.raises(RuntimeError, match="invalid axial depth"):
        rt._decode(None, 2, 3, None)
    depth[0, 0, 0] = 0.
    with pytest.raises(RuntimeError, match="unexpected LdrColor"):
        rt._decode(None, 3, 2, None)


def test_batch_publishes_mocap_and_both_cameras_at_one_ordinal():
    model, data = _scene()
    scene = rt.OvrTxRenderer.__new__(rt.OvrTxRenderer)
    scene._geom_ids = np.array([1])
    scene._cam_ids = np.array([0, 1])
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
    np.testing.assert_allclose(operations[0][2][1:, 3, :3], data.cam_xpos)
    scene._publish(data)
    assert len(operations) == 2
    data.mocap_pos[0, 0] += .1
    mj.mj_forward(model, data)
    scene._publish(data)
    assert operations[-1] == ("publish", 3)
    assert operations[-2][2][0, 3, 0] == pytest.approx(.1)

