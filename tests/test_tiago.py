"""Regression checks for the shared live and replay material path."""
from contextlib import closing
import json

import mujoco as mj
import numpy as np

from embodiedosworld.robots import tiago_finishes
from embodiedosworld.rendering.export import Exporter, _geometry, _pixels, _texture_id
from embodiedosworld.scenes.compose import build


def test_finishes_preserve_physics_and_calibration(monkeypatch):
    model, data = build("tiago")
    monkeypatch.setattr(tiago_finishes, "install", lambda spec: None)
    original, reset = build("tiago")
    for field in ("geom_type", "geom_size", "geom_dataid", "geom_pos", "geom_quat",
                  "geom_contype", "geom_conaffinity", "mesh_vert", "mesh_face",
                  "mesh_normal", "jnt_range", "body_mass", "body_inertia", "cam_fovy"):
        np.testing.assert_array_equal(getattr(model, field), getattr(original, field))
    for m, d in ((model, data), (original, reset)):
        mj.mj_step(m, d, nstep=100)
    for field in ("qpos", "qvel", "ctrl", "cam_xpos", "cam_xmat"):
        np.testing.assert_array_equal(getattr(data, field), getattr(reset, field))


def test_projected_finishes_and_gltf(tmp_path):
    model, data = build("tiago")
    with closing(Exporter(model, tmp_path)) as exporter:
        exporter.record(data, 0)
    scene = json.loads((tmp_path / "scene.gltf").read_text(encoding="utf-8"))
    for name in ("head_2", "torso_lift_with_arm", "wheel", "sick_tim551", "gripper_link"):
        i = np.flatnonzero(model.geom_dataid == model.mesh(name).id)[0]
        node = next(n for n in scene["nodes"] if n["name"].startswith(f"geom_{i}_"))
        primitive, = scene["meshes"][node["mesh"]]["primitives"]
        assert "TEXCOORD_0" in primitive["attributes"]
        pbr = scene["materials"][primitive["material"]]["pbrMetallicRoughness"]
        assert pbr["baseColorTexture"] != pbr["metallicRoughnessTexture"]
        _, _, _, uv = _geometry(model, i)
        assert np.all((uv >= 0) & (uv <= 1))
        if name == "head_2":
            atlas = _pixels(model, _texture_id(model, i))
            for sign in (-1, 1):
                # Project the centers of both molded recesses from STL coordinates.
                mesh = model.mesh(name)
                rot = np.empty(9)
                mj.mju_quat2Mat(rot, model.mesh_quat[mesh.id])
                point = ([.107, .080, sign * .03625] - model.mesh_pos[mesh.id]) @ rot.reshape(3, 3)
                u, v = tiago_finishes.project(model, mesh.id, np.tile(point, (3, 1)))[0]
                assert atlas[int(v*len(atlas)), int(u*atlas.shape[1])].max() < 100
        elif name in ("sick_tim551", "wheel"):
            assert len(np.unique(uv, axis=0)) == 2
    bellows = model.mat("tiago_bellows").id
    i, = np.flatnonzero(model.geom_matid == bellows)
    points, _, _, uv = _geometry(model, i)
    np.testing.assert_allclose(uv[:, 1]*.019, points[:, 2])
