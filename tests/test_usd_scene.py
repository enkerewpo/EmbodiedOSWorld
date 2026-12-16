"""Retained USD scene ownership and mutable-stage regression checks."""
import mujoco as mj
import numpy as np
from pxr import Gf, UsdGeom

from embodiedosworld.rendering.studio import Part
from embodiedosworld.rendering.usd_scene import Scene, scene


def _model():
    model = mj.MjModel.from_xml_string('''<mujoco><worldbody>
    <body mocap="true"><geom type="box" size=".1 .1 .1"/></body>
    <camera name="test" pos="0 0 1"/></worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def _part():
    vertices = np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
    return Part('test', (vertices, np.tile([0.,0.,1.], (3,1)), np.zeros((3,2)), np.array([[0,1,2]])),
                (.5,.6,.7,1.), .4, maps={'color': 'pixels'}, geom=0, static=False)


def test_stage_edits_and_disconnects_change_adapter_values():
    model, data = _model()
    retained = Scene(model, data, environment=False, draws=[_part()], images={'pixels': np.zeros((2,2,3),np.uint8)})
    part = retained.parts()[0][0]
    part.color = (1.,0.,0.,1.)
    part.maps.clear()
    again = retained.parts()[0][0]
    assert again.color != part.color and again.maps
    assert not again.mesh[0].flags.writeable
    shader = retained.stage.GetPrimAtPath('/Materials/Material_0/Surface')
    shader.GetAttribute('inputs:diffuseColor').Set(Gf.Vec3f(.2,.3,.4))
    shader.GetAttribute('inputs:diffuseColor').ClearConnections()
    updated = retained.parts()[0][0]
    np.testing.assert_allclose(updated.color[:3], [.2,.3,.4])
    assert not updated.maps


def test_quality_variants_select_one_geometry_and_keep_default_material():
    model, data = _model()
    retained = Scene(model, data, environment=False, draws=[_part()], images={'pixels': np.zeros((2,2,3),np.uint8)})
    alternate = _part()
    alternate.maps = {}
    alternate.color = (.9,.8,.7,1.)
    retained.add_variant('fast', [alternate], {})
    np.testing.assert_allclose(retained.parts('fast')[0][0].color[:3], [.9,.8,.7])
    assert sum(prim.IsA(UsdGeom.Mesh) for prim in retained.stage.Traverse()) == 1
    np.testing.assert_allclose(retained.parts()[0][0].color[:3], [.5,.6,.7])
    assert retained.stage.GetPrimAtPath('/World').GetVariantSets().GetVariantSet('renderQuality').GetVariantNames() == ['default','fast']


def test_pose_update_retains_mesh_array_and_model_cache():
    model, data = _model()
    retained = scene(model, data)
    assert scene(model) is retained
    first = retained.parts()[0][0].mesh[0]
    data.mocap_pos[0,0] = .25
    mj.mj_forward(model, data)
    retained.update(data)
    assert retained.parts()[0][0].mesh[0] is first
    np.testing.assert_allclose(np.asarray(retained.mesh(0).GetLocalTransformation())[3,:3], [.25,0,0])


def test_unchanged_variant_inherits_geometry_and_batching_preserves_default_pose():
    from dataclasses import replace
    model, data = _model()
    fixed = replace(_part(), name='fixed', geom=None, static=True, maps={})
    retained = Scene(model, data, environment=False, draws=[_part(), fixed],
                     images={'pixels': np.zeros((2,2,3),np.uint8)})
    default, images = retained.parts()
    retained.add_variant('unchanged', default, images)
    layer = retained.stage.GetRootLayer()
    assert layer.GetPrimAtPath('/World{renderQuality=unchanged}Mesh_0') is None
    reduced = replace(default[1], color=(.2,.3,.4,1.))
    retained.add_variant('batched', [reduced], images)
    assert len(retained.parts('batched')[0]) == 1
    spec = layer.GetPrimAtPath('/World{renderQuality=batched}Mesh_0')
    assert spec is not None and 'points' not in spec.attributes  # Equal canonical geometry remains shared.
    assert spec.customData['eow']['geom'] == -1  # Reordered draw still changes its pose source.
    assert retained._dynamic_by_variant['batched'] == {}
    assert retained._dynamic_by_variant['default'] == {'/World/Mesh_0': 0}
    retained.parts()
    data.mocap_pos[0,0] = .4
    mj.mj_forward(model, data)
    retained.update(data)
    np.testing.assert_allclose(np.asarray(retained.mesh(0).GetLocalTransformation())[3,:3], [.4,0,0])
    assert len(retained.parts()[0]) == 2


def test_material_only_variant_does_not_duplicate_mesh_arrays():
    from dataclasses import replace
    model, data = _model()
    retained = Scene(model, data, environment=False, draws=[_part()],
                     images={'pixels': np.zeros((2,2,3),np.uint8)})
    default, images = retained.parts()
    retained.add_variant('color', [replace(default[0], color=(.2,.3,.4,1.))], images)
    spec = retained.stage.GetRootLayer().GetPrimAtPath('/World{renderQuality=color}Mesh_0')
    assert spec is not None and 'points' not in spec.attributes and 'primvars:st' not in spec.attributes
    np.testing.assert_allclose(retained.parts('color')[0][0].color[:3], [.2,.3,.4])


def test_initial_authoring_seed_is_transient_and_never_replaces_cached_edits(monkeypatch):
    from embodiedosworld.rendering import studio
    from embodiedosworld.rendering.usd_scene import cached_scene
    model, data = _model()
    raw = _part()
    images = {'pixels': np.zeros((2,2,3),np.uint8)}
    monkeypatch.setattr(studio, 'author_parts', lambda _: (_ for _ in ()).throw(AssertionError('unexpected reauthor')))
    assert cached_scene(model) is None
    retained = scene(model, data, [raw], images)
    assert cached_scene(model) is retained
    before = retained.parts()[0][0].mesh[0].copy()
    raw.mesh[0][:] = 99
    np.testing.assert_array_equal(retained.parts()[0][0].mesh[0], before)
    shader = retained.stage.GetPrimAtPath('/Materials/Material_0/Surface')
    shader.GetAttribute('inputs:roughness').Set(.123)
    assert scene(model, data, [_part()], images) is retained
    assert retained.parts()[0][0].rough == np.float32(.123)


def test_raw_float64_variant_reuses_canonical_default_arrays():
    model, data = _model()
    raw = _part()
    raw.mesh[0][0,0] = .123456789123
    raw.mesh[2][0,1] = .123456789123
    retained = Scene(model, data, environment=False, draws=[raw],
                     images={'pixels': np.zeros((2,2,3),np.uint8)})
    retained.add_variant('raw', [raw], {'pixels': np.zeros((2,2,3),np.uint8)})
    assert retained.stage.GetRootLayer().GetPrimAtPath('/World{renderQuality=raw}Mesh_0') is None
    np.testing.assert_array_equal(retained.parts('raw')[0][0].mesh[0], np.asarray(raw.mesh[0],dtype=np.float32))


def test_variant_texture_resize_with_same_key_authors_new_binding():
    model, data = _model()
    raw = _part()
    retained = Scene(model, data, environment=False, draws=[raw],
                     images={'pixels': np.zeros((4,4,3),np.uint8)})
    retained.add_variant('small', [raw], {'pixels': np.zeros((2,2,3),np.uint8)})
    assert retained.parts('small')[1]['pixels'].shape == (2,2,3)
    assert retained.parts()[1]['pixels'].shape == (4,4,3)


def test_light_list_skips_geometry_and_invalidates_on_new_light():
    from types import SimpleNamespace
    from pxr import UsdLux
    from embodiedosworld.rendering.lighting import lights
    model, data = _model()
    retained = scene(model, data)
    original = lights(retained.stage)
    cached = SimpleNamespace(GetPrimAtPath=retained.stage.GetPrimAtPath,
                             Traverse=lambda: iter(()))
    assert lights(cached) == original
    UsdLux.SphereLight.Define(retained.stage, '/World/Extra')
    assert len(lights(retained.stage)) == len(original) + 1


def test_adapter_mesh_views_survive_stage_edits_and_destruction():
    from pxr import Vt
    model, data = _model()
    retained = Scene(model, data, environment=False, draws=[_part()],
                     images={'pixels': np.zeros((2, 2, 3), np.uint8)})
    before = retained.parts()[0][0].mesh[0]
    expected = before.copy()
    retained.mesh(0).GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(expected + 1))
    np.testing.assert_array_equal(retained.parts()[0][0].mesh[0], expected + 1)
    del retained
    np.testing.assert_array_equal(before, expected)
