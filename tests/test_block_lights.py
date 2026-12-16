"""Physical lamp metadata preserves legacy geometry and follows device switches."""
from itertools import count
import json

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.blocks.builder import Builder


def builder():
    spec = mj.MjSpec()
    devices = []
    body = spec.worldbody.add_body(name="fixture", pos=[1, 2, 3])
    return Builder(spec, body, (0, 0, 0), count(), str, devices, [], {})


def descriptions(model):
    result = []
    for i in range(model.ntext):
        if mj.mj_id2name(model, mj.mjtObj.mjOBJ_TEXT, i).startswith("eow:lamp:"):
            start, size = model.text_adr[i], model.text_size[i]
            result.append(json.loads(bytes(model.text_data[start:start+size]).rstrip(b"\0")))
    return result


def test_indicator_remains_visual_only_and_preserves_geometry():
    plain, physical = builder(), builder()
    plain.light("lamp", (0, 0, 1), (.2, .3))
    physical.light("lamp", (0, 0, 1), (.2, .3), lumens=600, kelvin=3000)
    a, b = plain.spec.compile(), physical.spec.compile()
    assert descriptions(a) == []
    assert a.ngeom == b.ngeom and a.nlight == b.nlight == 0
    for field in ("geom_pos", "geom_size", "geom_rgba", "jnt_pos", "jnt_axis"):
        np.testing.assert_array_equal(getattr(a, field), getattr(b, field))
    lamp, = descriptions(b)
    assert lamp["lumens"] == 600 and lamp["kelvin"] == 3000
    assert lamp["size"] == [.2, .3] and lamp["direction"] == [0, -1, 0]
    assert lamp["up"] == [0, 0, 1] and lamp["shape"] == "rect"
    assert b.geom(lamp["geom"]).bodyid == b.body(lamp["body"]).id
    assert b.geom(lamp["glass_geom"]).bodyid == b.body("fixture").id


def test_switch_state_and_body_pose_follow_runtime():
    a = builder().turned((.3, .4, .5), 90)
    switch = a.light("lamp", (0, 0, 1), .1, round=True, lumens=600)
    model = a.spec.compile()
    data = mj.MjData(model)
    switch.bind(model, data)
    lamp, = descriptions(model)
    assert lamp["radius"] == .1 and lamp["shape"] == "disk"
    q = model.joint(lamp["joint"]).qposadr[0]
    for on in (False, True, False):
        switch.on = on
        switch.update()
        mj.mj_forward(model, data)
        assert bool(data.qpos[q] > 0) is on
        direction = data.body(lamp["body"]).xmat.reshape(3, 3) @ lamp["direction"]
        np.testing.assert_allclose(direction, [1, 0, 0], atol=1e-12)


def test_static_lamp_has_global_control_and_survives_xml():
    a = builder().turned((.3, .4, .5), 90)
    a.box("lit_white", (0, 0, 1), (1, .2, .01))
    a._lamp((0, 0, .994), (1, .2), lumens=1800)
    model = mj.MjModel.from_xml_string(a.spec.to_xml())
    lamp, = descriptions(model)
    assert lamp["joint"] is None and lamp["glass_geom"] is None
    assert lamp["direction"] == [0, 0, -1]
    assert model.body(lamp["body"]).name
    assert model.geom(lamp["geom"]).bodyid == model.body(lamp["body"]).id


@pytest.mark.parametrize("kwargs", [{"lumens": -1}, {"lumens": float("nan")},
                                    {"kelvin": 0}, {"kelvin": float("inf")}])
def test_bad_physical_units_fail_before_creating_devices(kwargs):
    a = builder()
    with pytest.raises(ValueError):
        a.light("lamp", (0, 0, 1), (.2, .3), **kwargs)
    assert not a.devices


def test_real_street_lamps_are_global_and_wall_lamp_is_timed():
    from pathlib import Path
    import runpy

    root = Path(__file__).parents[1]
    street = runpy.run_path(str(root/"src/embodiedosworld/blocks/library/street/street_lamp/block.py"))["StreetLamp"]()
    a = builder()
    street.build(a)
    lamps = descriptions(a.spec.compile())
    assert len(lamps) == 2 and sum(lamp["lumens"] for lamp in lamps) == 4800
    assert all(lamp["joint"] is None for lamp in lamps)

    wall = runpy.run_path(str(root/"examples/blocks/wall_lamp/block.py"))["WallLamp"]()
    a = builder()
    wall.build(a)
    model = a.spec.compile()
    data = mj.MjData(model)
    for device in a.devices:
        device.bind(model, data)
    lamp, = descriptions(model)  # The push-button indicator is not an emitter.
    q = model.joint(lamp["joint"]).qposadr[0]
    from types import SimpleNamespace
    from embodiedosworld.scenes.light import LightState
    control = LightState(SimpleNamespace(model=model, data=data),
                         {"time": "18:00", "speed": 3600, "lamps": False})
    wall.button.pressed = True
    wall.step()
    wall.lamp.update()
    assert data.qpos[q] > 0
    assert lamp["geom"] in control.state["lamps_on"]
    # One simulated second moves an hour of solar time, but the device timer
    # is still in simulation seconds and global lamps=False does not own it.
    for _ in range(round(1 / model.opt.timestep)):
        control.tick()
    wall.button.pressed = False
    wall.time = 1.
    wall.step()
    wall.lamp.update()
    assert data.qpos[q] > 0
    wall.time = wall.seconds + 1
    wall.step()
    wall.lamp.update()
    assert data.qpos[q] == 0
    assert lamp["geom"] not in control.state["lamps_on"]


def test_lamp_emission_toggle_is_isolated_and_opt_in():
    from types import SimpleNamespace
    from pxr import UsdShade
    from embodiedosworld.rendering.display import NITS
    from embodiedosworld.rendering.studio import Part
    from embodiedosworld.rendering.usd_scene import Scene
    from embodiedosworld.scenes.light import LightState

    a = builder()
    a.box("lit_white", (0, 0, 1), (.2, .3, .01))
    a._lamp((0, 0, .994), (.2, .3), lumens=600)
    a.box("lit_white", (1, 0, 1), (.2, .3, .01))
    model = a.spec.compile()
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = (points, np.tile([0., 0., 1.], (3, 1)), None, np.array([[0, 1, 2]]))
    draws = [Part(str(i), mesh, (.8, .8, .8, 1.), .5, geom=i, glow=1.) for i in range(2)]
    scene = Scene(model, data, environment=False, draws=draws, images={})

    def emission(index, variant=None):
        mat = scene.material(index, variant)
        return UsdShade.Shader(scene.stage.GetPrimAtPath(str(mat.GetPath()) + '/Surface')).GetInput('emissiveColor').Get()

    legacy = emission(0)
    assert legacy == emission(1) and max(legacy) > 0
    assert scene.material(0).GetPath() == scene.material(1).GetPath()
    scene.add_variant("alternate", draws, {})
    control = LightState(SimpleNamespace(model=model, data=data), {'lamps': False})
    modern = np.asarray(legacy)*300/NITS  # every finish, switched or not
    scene.update(data)
    assert tuple(emission(0)) == (0., 0., 0.)
    np.testing.assert_allclose(emission(1), modern, rtol=1e-6)
    assert scene.material(0).GetPath() != scene.material(1).GetPath()
    assert tuple(emission(0, "alternate")) == (0., 0., 0.)
    np.testing.assert_allclose(emission(1, "alternate"), modern, rtol=1e-6)
    assert scene.parts()[0][0].emission == 0
    control.set(lamps=True)
    scene.update(data)
    np.testing.assert_allclose(emission(0), modern, rtol=1e-6)
    np.testing.assert_allclose(emission(1), modern, rtol=1e-6)
    assert scene.parts()[0][0].emission > 0
    control.set(lamps=False)
    scene.update(data)
    assert tuple(emission(0)) == (0., 0., 0.)
    np.testing.assert_allclose(emission(1), modern, rtol=1e-6)


def test_emission_only_surface_has_no_direct_light_and_toggles():
    from types import SimpleNamespace
    from pxr import UsdShade
    from embodiedosworld.rendering.studio import Part
    from embodiedosworld.rendering.usd_scene import Scene
    from embodiedosworld.scenes.light import LightState, emission_records

    a = builder()
    a.box("pane", (0, 0, 1), (.2, .01, .3))
    a._emission((2.4, 1.35, .55), diffuse=(.055, .065, .07))
    model = a.spec.compile()
    assert not descriptions(model)
    assert len(emission_records(model)) == 1
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
    mesh = (points, np.tile([0., 0., 1.], (3, 1)), None, np.array([[0, 1, 2]]))
    scene = Scene(model, data, environment=False,
                  draws=[Part("window", mesh, (.05, .06, .07, 1.), .24, geom=0)], images={})
    legacy = scene.parts()[0][0]
    np.testing.assert_allclose(legacy.color, [.05, .06, .07, 1.])
    assert legacy.emission == 0.
    control = LightState(SimpleNamespace(model=model, data=data), {"time": "22:00"})
    retained_mesh = retained_parts = None
    for changes, expected in (({}, True), ({"lamps": False}, False), ({"lamps": True}, True)):
        control.set(**changes)
        scene.update(data)
        shader = UsdShade.Shader(scene.stage.GetPrimAtPath(str(scene.material(0).GetPath()) + '/Surface'))
        assert (max(shader.GetInput('emissiveColor').Get()) > 0) is expected
        part = scene.parts()[0][0]
        if retained_mesh is None:
            retained_mesh, retained_parts = part.mesh, scene._parts[None][0]
        else:
            assert scene._parts[None][0] is retained_parts
            assert all(a is b for a, b in zip(part.mesh, retained_mesh))
        if expected:
            np.testing.assert_allclose(np.asarray(part.color[:3])*part.emission, [2.4, 1.35, .55], rtol=1e-6)
        else:
            np.testing.assert_allclose(part.color[:3], [.055, .065, .07], rtol=1e-6)
    assert not any(record.get('geom') == model.geom(0).name for record in scene._lamps)
    LightState(SimpleNamespace(model=model, data=data), {"time": "12:00"})
    scene.update(data)
    assert max(shader.GetInput('emissiveColor').Get()) == 0


def test_apartment_windows_are_stable_name_seeded_and_not_pane(monkeypatch):
    import runpy
    from pathlib import Path
    from embodiedosworld.scenes.light import emission_records
    from embodiedosworld.scenes.materials import FINISH
    module = runpy.run_path(str(Path(__file__).parents[1] /
        "src/embodiedosworld/blocks/library/buildings/apartments/block.py"))
    cls = module["Apartments"]
    monkeypatch.setitem(cls.build.__globals__, "texture", lambda a, files, name, *args: a.finish(name))
    monkeypatch.setitem(cls.build.__globals__, "planter", lambda *args: None)
    def windows(name):
        a = builder()
        a.rename = lambda part: name + ':' + part
        cls(floors=3).build(a)
        model = a.spec.compile()
        records = emission_records(model)
        assert len(descriptions(model)) == 2  # Canopies only, no per-window lights.
        assert len(records) == 30
        assert 0 < sum(max(record['color']) > 0 for record in records) < 30
        assert all('fixture:pane:' in record['geom'] for record in records)
        assert all(model.geom(record['geom']).rgba[3] == pytest.approx(.22) for record in records)
        return records
    pane = FINISH['pane']
    assert windows('east') == windows('east')
    assert windows('east') != windows('west')
    assert FINISH['pane'] == pane
