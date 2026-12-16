"""UsdLux to MuJoCo visualization mapping without a graphics context."""
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest
from pxr import Usd, UsdLux

from embodiedosworld.rendering import classic, lighting


def _stage():
    return lighting.description(dict(floor=-.72, sun=(.2, -.3, -1.),
                                     lamps=((1., 2., 3.),), modeled=True, park="sky.hdr"))


def test_classic_reads_all_stage_lights_without_changing_model(monkeypatch):
    model = mj.MjModel.from_xml_string('<mujoco><worldbody><light diffuse=".1 .2 .3"/></worldbody></mujoco>')
    before = model.light_diffuse.copy()
    scene, stage = mj.MjvScene(), _stage()
    monkeypatch.setattr(classic, "_ambient", lambda path, clamp: np.array([.1, .2, .3]))
    display = lighting.display_settings(dict(modeled=True))
    classic.apply_classic(scene, stage, display)
    sources = lighting.lights(stage)
    assert scene.nlight == len(sources)
    for source, actual in zip(sources, scene.lights):
        np.testing.assert_allclose(actual.pos, source["xformOp:transform"][3][:3])
        assert not actual.headlight
        if source["type"] == "DomeLight":
            np.testing.assert_allclose(actual.ambient, np.array([.1, .2, .3])*1.35)
            assert not actual.castshadow
        else:
            assert np.all(actual.diffuse > 0)
    np.testing.assert_array_equal(model.light_diffuse, before)
    sun = UsdLux.DistantLight(stage.GetPrimAtPath('/World/Light_0'))
    sun.CreateIntensityAttr(2.)
    sun.CreateExposureAttr(1.)
    classic.apply_classic(scene, stage, display)
    np.testing.assert_allclose(scene.lights[0].diffuse, np.array(sun.GetColorAttr().Get())*4)


def test_classic_sphere_cone_and_capacity():
    stage = Usd.Stage.CreateInMemory()
    sphere = UsdLux.SphereLight.Define(stage, '/Lamp')
    sphere.CreateIntensityAttr(2.)
    shaping = UsdLux.ShapingAPI.Apply(sphere.GetPrim())
    shaping.CreateShapingConeAngleAttr(30.)
    scene = mj.MjvScene()
    classic.apply_classic(scene, stage, {})
    assert scene.lights[0].type == mj.mjtLightType.mjLIGHT_SPOT
    assert scene.lights[0].cutoff == 30.
    with pytest.raises(ValueError, match="capacity"):
        classic.apply_classic(SimpleNamespace(lights=[]), stage, {})


def test_classic_rgb_path_applies_stage_after_scene_update(monkeypatch):
    from embodiedosworld.camera import _Renderer
    calls = []
    stage = _stage()
    monkeypatch.setattr(lighting, 'build_lighting', lambda *args: stage)
    monkeypatch.setattr(lighting, 'build_display_settings', lambda model: {})
    monkeypatch.setattr(classic, 'apply_classic', lambda scene, lights, display: calls.append(('lights', lights)))
    renderer = _Renderer.__new__(_Renderer)
    renderer.model = object()
    renderer.classic = SimpleNamespace(scene=object(), update_scene=lambda *a, **kw: calls.append(('update', kw)))
    assert renderer._classic_scene(object(), 'observer') is renderer.classic
    assert [entry[0] for entry in calls] == ['update', 'lights']
    assert calls[1][1] is stage


@pytest.mark.parametrize('depth', [False, True])
def test_realtime_snapshot_only_maps_rgb_lights(monkeypatch, depth):
    from embodiedosworld.episodes.realtime import Plane
    calls = []
    plane = Plane.__new__(Plane)
    plane.depth, plane.name = depth, 'observer'
    plane.lighting, plane.display = object(), {}
    plane.renderer = SimpleNamespace(scene=object(), update_scene=lambda *a, **kw: calls.append('update'))
    plane.pool = SimpleNamespace(submit=lambda fn: calls.append('draw'))
    monkeypatch.setattr(classic, 'apply_classic', lambda *args: calls.append('lights'))
    plane.submit(object())
    assert calls == (['update', 'draw'] if depth else ['update', 'lights', 'draw'])
