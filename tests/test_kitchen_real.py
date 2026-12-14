"""Offline checks for python -m embodiedosworld.downloads.fetch_kitchen --real."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.scenes.compose import build

pytestmark = pytest.mark.skipif(
    not (root() / "fixtures/fridges/Refrigerator032/model.xml").exists(),
    reason="requires python -m embodiedosworld.downloads.fetch_kitchen --real")


@pytest.mark.parametrize("name", ["panda", "tiago"])
def test_real_room(name):
    model, data = build(name, kitchen="real")
    assert model.camera("kitchen").id >= 0
    for fixture in ("sink", "microwave", "fridge", "stove"):
        assert model.site(fixture + "_inside").bodyid[0] == model.body(fixture).id
    for key in ("cabinet_left", "cabinet_right", "drawer_top", "drawer_bottom",
                "fridge_door", "freezer", "stove_door", "microwave_door", "sink_spout"):
        body = model.body(key).id
        for q in np.linspace(*model.joint(key).range, 11):
            data.joint(key).qpos[0] = q
            mj.mj_forward(model, data)
            for c in data.contact:
                assert body not in model.geom_bodyid[c.geom], (key, q, c.dist)
        data.joint(key).qpos[0] = 0

    # mj_ray skips transparent geoms. Expose just the collision layer to the probe.
    model.geom_rgba[model.geom_group == 3, 3] = 1
    for key in ("glass", "cup", "cup2", "mug", "bowl", "bottle", "bottle2", "sink"):
        ids = np.where((model.geom_bodyid == model.body(key).id) &
                       (model.geom_type == mj.mjtGeom.mjGEOM_MESH))[0]
        collision = ids[model.geom_contype[ids] > 0]
        assert len(collision) >= 4 and len(ids) > len(collision)
        if key.startswith("bottle") or key == "sink":
            continue
        # Check a probe can enter the hollow mesh without touching any walls.
        site = data.site(key+"_inside")
        hit = np.zeros(1, dtype=np.int32)
        distance = mj.mj_ray(model, data, site.xpos+[0, 0, .15], np.array([0., 0., -1.]),
                             np.array([0, 0, 0, 1, 0, 0], dtype=np.uint8), 1, -1, hit)
        assert hit[0] >= 0 and model.geom_bodyid[hit[0]] == model.body(key).id
        assert distance == pytest.approx(.15+model.site(key+"_inside").size[1], abs=1e-5)

    mj.mj_step(model, data, nstep=500)
    assert not data.warning.number.any()
    for key in ("glass", "cup", "cup2", "mug", "bowl", "bottle", "bottle2"):
        top = (data.body("counter").xpos[2] if key.startswith("bottle") else
               data.geom("table").xpos[2] + model.geom("table").size[2])
        assert data.body(key).xpos[2] == pytest.approx(top, abs=.002)
        assert data.body(key).xmat[8] > .998
