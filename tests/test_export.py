import gzip
import json
from pathlib import Path
import runpy

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering.export import Exporter
from embodiedosworld.scenes.compose import build


def test_light_state_is_recorded_only_when_enabled(tmp_path):
    from types import SimpleNamespace
    from embodiedosworld.scenes.light import LightState

    model = mj.MjModel.from_xml_string('<mujoco><worldbody><geom size=".1"/></worldbody></mujoco>')
    data = mj.MjData(model)
    control = LightState(SimpleNamespace(model=model, data=data))
    exporter = Exporter(model, tmp_path)
    exporter.record(data, 0)
    control.set(time="23:59", speed=60)
    exporter.record(data, 1)
    expected = control.state
    control.set(time="00:01")
    exporter.record(data, 2)
    exporter.close()
    with gzip.open(tmp_path / "poses.jsonl.gz", "rt", encoding="utf-8") as track:
        legacy, first, second = map(json.loads, track)
    assert "light" not in legacy
    assert first["light"] == expected
    assert second["light"] == control.state


def _read(scene, binary, index):
    accessor = scene["accessors"][index]
    view = scene["bufferViews"][accessor["bufferView"]]
    dtype = {5125: "<u4", 5126: "<f4"}[accessor["componentType"]]
    values = np.frombuffer(binary, dtype, count=view["byteLength"]//4, offset=view["byteOffset"])
    return values.reshape(accessor["count"], -1)


def test_scene_and_motion(tmp_path):
    model, data = build(cloth=True, particles=2)
    exporter = Exporter(model, tmp_path)
    exporter.record(data, 0)
    snapshot = (tmp_path / "scene.gltf").read_bytes()
    mj.mj_step(model, data, nstep=10)
    # Change a pose without forwarding to catch stale derived positions.
    cup = model.body("cup").id
    data.joint(model.body_jntadr[cup]).qpos[0] += .1
    old_xpos = data.xpos.copy()
    exporter.record(data, 10)
    exporter.close()
    exporter.close()
    np.testing.assert_array_equal(data.xpos, old_xpos)
    mj.mj_forward(model, data)

    assert snapshot == (tmp_path / "scene.gltf").read_bytes()
    scene = json.loads(snapshot)
    nodes = {node["name"]: node for node in scene["nodes"]}
    assert scene["asset"]["version"] == "2.0"
    camera = nodes["external"]
    rotation = np.empty(9)
    mj.mju_quat2Mat(rotation, np.roll(camera["rotation"], 1))
    basis = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    expected = basis @ data.camera("external").xmat.reshape(3, 3)
    np.testing.assert_allclose(rotation.reshape(3, 3), expected, atol=1e-12)
    assert len(nodes) == len(scene["nodes"])
    binary = (tmp_path / "scene.bin").read_bytes()
    assert len(binary) == scene["buffers"][0]["byteLength"]
    for mesh in scene["meshes"]:
        primitive = mesh["primitives"][0]
        points = _read(scene, binary, primitive["attributes"]["POSITION"])
        indices = _read(scene, binary, primitive["indices"])
        assert np.isfinite(points).all()
        assert indices.size % 3 == 0 and indices.max() < len(points)
        assert "pbrMetallicRoughness" in scene["materials"][primitive["material"]]
    for i in range(model.ngeom):
        name = f"geom_{i}_{model.geom(i).name}"
        if model.geom_group[i] == 3:
            assert name not in nodes
    table = nodes[f"geom_{model.geom('table').id}_table"]
    x, y, z = model.geom("table").pos
    np.testing.assert_allclose(table["translation"], [x, z, -y])

    with gzip.open(tmp_path / "poses.jsonl.gz", "rt", encoding="utf-8") as track:
        start, end = map(json.loads, track)
    assert [start["tick"], end["tick"]] == [0, 10]
    assert end["time"] == pytest.approx(data.time)
    assert start["flex"] != end["flex"]
    cloth = scene["meshes"][nodes["flex_0_cloth"]["mesh"]]["primitives"][0]
    initial = _read(scene, binary, cloth["attributes"]["POSITION"])
    np.testing.assert_allclose(initial, np.asarray(start["flex"]["flex_0_cloth"]) @ basis.T)
    np.testing.assert_allclose(end["flex"]["flex_0_cloth"], data.flexvert_xpos)
    for name, pose in end["bodies"].items():
        assert name in nodes
        i = int(name.split("_")[1])
        np.testing.assert_allclose(pose[:3], data.xpos[i])
        np.testing.assert_allclose(pose[3:], data.xquat[i])
    frames = runpy.run_path(str(Path(__file__).parents[1] / "scripts/replay.py"))["frames"]
    assert list(frames(tmp_path, 1, None, 1)) == [end]
    assert list(frames(tmp_path, 0, 2, 2)) == [start]


def test_shapes_and_materials(tmp_path):
    model = mj.MjModel.from_xml_string("""
    <mujoco>
      <asset>
        <texture name="check" type="2d" builtin="checker" width="8" height="8"/>
        <material name="surface" texture="check" metallic=".3" roughness=".4"/>
      </asset>
      <worldbody>
        <geom type="box" size="1 1 .1" material="surface"/>
        <geom type="capsule" size=".2 .3"/>
        <geom type="ellipsoid" size=".3 .2 .1"/>
        <geom type="sphere" size=".2" rgba="1 0 0 0"/>
      </worldbody>
    </mujoco>
    """)
    exporter = Exporter(model, tmp_path)
    exporter.record(mj.MjData(model), 1)
    exporter.close()
    scene = json.loads((tmp_path / "scene.gltf").read_text(encoding="utf-8"))
    assert len(scene["meshes"]) == 3
    pbr = scene["materials"][0]["pbrMetallicRoughness"]
    assert pbr["roughnessFactor"] == pytest.approx(.4)
    assert pbr["metallicFactor"] == pytest.approx(.3)
    assert pbr["baseColorTexture"]["index"] == 0
    assert scene["images"][0]["uri"].startswith("data:image/png;base64,")
    assert "TEXCOORD_0" in scene["meshes"][0]["primitives"][0]["attributes"]
    repeated = tmp_path / "repeat"
    exporter = Exporter(model, repeated)
    exporter.record(mj.MjData(model), 1)
    exporter.close()
    for path in repeated.iterdir():
        assert path.read_bytes() == (tmp_path / path.name).read_bytes()
