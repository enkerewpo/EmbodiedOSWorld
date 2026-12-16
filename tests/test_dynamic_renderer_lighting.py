"""CPU-only checks for stage illumination updates and bounded shadows."""
import numpy as np

from embodiedosworld.rendering import filament, ibl
from embodiedosworld.rendering.filament import Filament


def lamp(path, x=0., power=1.):
    transform = np.eye(4)
    transform[3, 0] = x
    return {"path": path, "type": "DiskLight", "inputs:intensity": power,
            "inputs:color": [1., 1., 1.], "inputs:radius": .1,
            "xformOp:transform": transform.tolist()}


def test_shadow_budget_nearest_with_path_tiebreak_and_disabled_exclusion():
    sources = [lamp(f"/Lamp{i:02}", i) for i in range(12)]
    sources.append(lamp("/Off", 0., 0.))
    sources[0]["inputs:shadow:enable"] = False
    assert Filament._shadow_paths(sources, np.zeros(3)) == {f"/Lamp{i:02}" for i in range(1, 9)}
    tied = [lamp("/B", 1.), lamp("/A", -1.)]
    assert Filament._shadow_paths(tied, np.zeros(3), 1) == {"/A"}
    assert Filament._shadow_paths(sources, np.array([11., 0., 0.])) == {f"/Lamp{i:02}" for i in range(4, 12)}


def test_device_intensity_does_not_invalidate_bounce():
    source = lamp("/Device")
    before = Filament._environment_key([source])
    source["inputs:intensity"] = 0.
    assert Filament._environment_key([source]) == before
    source["type"] = "DistantLight"
    before = Filament._environment_key([source])
    source["inputs:intensity"] = 2.
    assert Filament._environment_key([source]) != before


def test_dome_stage_color_rotation_and_legacy_orientation(monkeypatch):
    pixels = np.arange(8, dtype=float)[None, :, None]*np.ones((2, 1, 3))
    monkeypatch.setattr(ibl, "_radiance", lambda path: pixels)
    source = {"inputs:texture:file": "unused", "inputs:intensity": 2.,
              "inputs:color": [1., .5, .25], "xformOp:transform": np.diag([-1., -1., 1., 1.]).tolist()}
    expected = pixels * [2., 1., .5]
    np.testing.assert_array_equal(ibl.dome_pixels(source, 12.), expected)
    source["xformOp:transform"] = np.eye(4).tolist()
    np.testing.assert_allclose(ibl.dome_pixels(source, 12.), np.roll(expected, 4, axis=1))


def test_device_update_reuses_native_light_without_bounce(monkeypatch):
    from types import SimpleNamespace
    from embodiedosworld.rendering import filament
    from embodiedosworld.scenes import light

    class Native:
        def __init__(self, params):
            self.kind = params.type
            self.intensity = params.intensity
        def get_type(self):
            return self.kind
        def __getattr__(self, name):
            return lambda *values: setattr(self, name.removeprefix("set_"), values[0] if len(values) == 1 else values)

    monkeypatch.setattr(filament.rf, "LightParams", lambda **kwargs: SimpleNamespace(**kwargs))
    monkeypatch.setattr(light, "get", lambda model: SimpleNamespace(state={}))
    added, removed = [], []
    native_scene = SimpleNamespace(add_light=added.append, remove_light=removed.append)
    renderer = Filament.__new__(Filament)
    renderer.model, renderer.fast = None, False
    renderer.renderer = SimpleNamespace(context=SimpleNamespace(create_light=Native),
                                        scene=lambda name: native_scene)
    renderer.textures = {"ibl": object()}
    source = lamp("/Device")
    renderer._light([source], np.zeros(3))
    native = renderer._native_lights["/Device"][0]
    source["inputs:intensity"] = 0.
    renderer._light([source], np.zeros(3))
    assert renderer._native_lights["/Device"][0] is native
    assert native.intensity == 0. and native.active is False
    assert len(added) == 2 and not removed


def test_stock_batch_preserves_lamp_faces_only_after_activation(monkeypatch):
    from types import SimpleNamespace
    from embodiedosworld.rendering.studio import Part, batch_stock
    from embodiedosworld.rendering import lighting
    from embodiedosworld.scenes import light
    model = SimpleNamespace(geom=lambda name: SimpleNamespace(id=0))
    data = SimpleNamespace(model=model, geom_xmat=np.tile(np.eye(3).ravel(), (2, 1)),
                           geom_xpos=np.zeros((2, 3)))
    mesh = (np.zeros((3, 3)), np.ones((3, 3)), np.zeros((3, 2)), np.array([[0, 1, 2]]))
    parts = [Part(f"room/fixture:{i}", mesh, (1., 1., 1., 1.), .5, geom=i) for i in range(2)]
    control = SimpleNamespace(state=None)
    monkeypatch.setattr(light, "get", lambda model: control)
    monkeypatch.setattr(lighting, "lamp_records", lambda model: [{"geom": "face"}])
    monkeypatch.setattr(light, "emission_records", lambda model: [])
    legacy = list(batch_stock(parts, data))
    assert len(legacy) == 1 and legacy[0].geom is None
    control.state = {}
    explicit = list(batch_stock(parts, data))
    assert explicit[0] is parts[0] and len(explicit) == 2


def test_native_emission_follows_bound_stage_input(monkeypatch):
    monkeypatch.setattr(filament, "_texture", lambda context, role, pixels: pixels)
    from types import SimpleNamespace
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade
    stage = Usd.Stage.CreateInMemory()
    mesh = UsdGeom.Mesh.Define(stage, "/World/Face")
    mesh.GetPrim().SetCustomDataByKey("eow", {"name": "face"})
    material = UsdShade.Material.Define(stage, "/Materials/Lamp")
    shader = UsdShade.Shader.Define(stage, "/Materials/Lamp/Surface")
    emission = shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f)
    emission.Set(Gf.Vec3f(0.))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
    updates = []
    native = SimpleNamespace(color=[1., .5, .25, 1.], emissive=2.)
    renderer = Filament.__new__(Filament)
    renderer.textures, renderer.renderer = {}, SimpleNamespace(context=None)
    renderer.rig, renderer._lighting_active, renderer._render_variant = stage, True, "quality_lit"
    renderer.usd = SimpleNamespace(_select=lambda variant: None,
        _lamp_materials={"quality_lit": [(0, emission, Gf.Vec3f(2., 1., .5))]})
    renderer._surface_bindings = None
    renderer._surface_materials = {"face": (SimpleNamespace(set_material=lambda mat: updates.append(mat.emissive)), native)}
    renderer._sync_lamp_surfaces()
    renderer._sync_lamp_surfaces()
    emission.Set(Gf.Vec3f(2., 1., .5))
    renderer._sync_lamp_surfaces()
    assert updates == [0., 2.]


def test_native_window_emission_preserves_warm_rgb_and_restores_dark_diffuse(monkeypatch):
    monkeypatch.setattr(filament, "_texture", lambda context, role, pixels: pixels)
    from types import SimpleNamespace
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade
    stage = Usd.Stage.CreateInMemory()
    mesh = UsdGeom.Mesh.Define(stage, "/World/Window")
    mesh.GetPrim().SetCustomDataByKey("eow", {"name": "window"})
    material = UsdShade.Material.Define(stage, "/Materials/Window")
    shader = UsdShade.Shader.Define(stage, "/Materials/Window/Surface")
    emission = shader.CreateInput("emissiveColor", Sdf.ValueTypeNames.Color3f)
    emission.Set(Gf.Vec3f(2.4, 1.35, .55))
    UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(material)
    dark = [.055, .065, .07, 1.]
    native = SimpleNamespace(color=list(dark), emissive=0.)
    updates = []
    renderer = Filament.__new__(Filament)
    renderer.textures, renderer.renderer = {}, SimpleNamespace(context=None)
    renderer.rig, renderer._lighting_active, renderer._render_variant = stage, True, "quality_lit"
    renderer.usd = SimpleNamespace(_select=lambda variant: None,
        _lamp_materials={"quality_lit": [(0, emission, Gf.Vec3f(2.4, 1.35, .55))]})
    renderer._surface_materials = {"window": (SimpleNamespace(set_material=lambda mat: updates.append(1)), native)}
    for on in (True, False, True, False):
        emission.Set(Gf.Vec3f(2.4, 1.35, .55) if on else Gf.Vec3f(0.))
        renderer._sync_lamp_surfaces()
        if on:
            hue = native.emissive_texture[0, 0]/255
            np.testing.assert_allclose(hue*native.emissive, [2.4, 1.35, .55], atol=2.4/31)
        else:
            assert native.emissive == 0.
        assert native.color == dark
    assert len(updates) == 4


def test_nearest_active_lamps_survive_native_budget_when_camera_moves():
    sources = [lamp(f"/Lamp{i:03}", i) for i in range(100)]
    sources += [lamp(f"/Off{i:03}", 99., 0.) for i in range(80)]
    for eye in (np.zeros(3), np.array([99., 0., 0.])):
        drawn = Filament._draw_sources(sources, eye)
        assert len(drawn) == 64
        assert all(s["inputs:intensity"] > 0 for s in drawn)
        assert Filament._shadow_paths(sources, eye) <= {s["path"] for s in drawn}
    assert Filament._draw_sources(sources, np.array([99., 0., 0.]))[0]["path"] == "/Lamp099"


def test_night_bloom_is_restrained_and_has_no_flare():
    from embodiedosworld.rendering.filament import _options
    day, night = _options(False), _options(False, night=True)
    assert day.numeric("filament.bloom.enabled").data[0] == 0
    assert night.numeric("filament.bloom.enabled").data[0] == 1
    assert night.numeric("filament.bloom.strength").data[0] == .005
    assert night.numeric("filament.bloom.lens_flare").data[0] == 0


def test_bracket_scales_before_grading_and_restores_after_failure():
    from types import SimpleNamespace
    import pytest
    skies = []
    scene = SimpleNamespace(set_skybox=skies.append)
    lamp = SimpleNamespace(power=2.)
    lamp.set_intensity = lambda value: setattr(lamp, "power", value)
    material = SimpleNamespace(emissive=3.)
    obj = SimpleNamespace(set_material=lambda material: None)
    renderer = Filament.__new__(Filament)
    renderer.renderer = SimpleNamespace(scene=lambda name: scene, context=None)
    renderer._native_lights = {"lamp": (lamp, "signature")}
    renderer._native_powers = {"lamp": 2.}
    renderer._surface_materials = {"head": (obj, material)}
    with pytest.raises(RuntimeError):
        with renderer._radiance_bracket(8.):
            assert lamp.power == 512.
            assert material.emissive == 768.
            raise RuntimeError("readback failure")
    assert lamp.power == 2. and material.emissive == 3.
    assert not skies  # The skybox follows the image light; scaling it too would square the gain.
