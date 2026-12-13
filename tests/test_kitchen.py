"""Physical checks independent of task predicates or scripted robot actions."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.scenes.compose import build


def test_kitchen_travel():
    model, data = build(kitchen=True)
    travel = {"cabinet_left": 1.57, "cabinet_right": 1.57, "fridge_door": 1.65,
              "drawer_top": .42, "drawer_bottom": .42}
    moving = {model.body(name).id for name in travel}
    for name in ("cabinet", "fridge", "drawer_top", "drawer_bottom", "sink"):
        site = model.site(name + "_inside")
        assert site.type[0] == mj.mjtGeom.mjGEOM_BOX
        assert site.bodyid[0] == model.body(name).id
    for name, limit in travel.items():
        np.testing.assert_allclose(model.joint(name).range, [0, limit])
        for fraction in np.linspace(0, 1, 21):
            data.joint(name).qpos[0] = fraction * limit
            mj.mj_forward(model, data)
            for c in data.contact:
                bodies = {model.geom_bodyid[g] for g in c.geom if g >= 0}
                assert not moving & bodies, (name, fraction, c.dist)
        if name.startswith("drawer"):
            assert data.site(name + "_inside").xpos[1] == pytest.approx(1.16-.0678-limit)
        else:
            assert data.body(name).xmat[0] == pytest.approx(np.cos(limit))
        data.joint(name).qpos[0] = 0


def test_kitchen_settles():
    model, data = build(kitchen=True)
    towel = mj.mj_name2id(model, mj.mjtObj.mjOBJ_FLEX, "towel")
    assert towel >= 0 and model.flex_dim[towel] == 2
    assert model.flex_vertnum[towel] > 4
    assert model.camera("kitchen").id >= 0
    mj.mj_step(model, data, nstep=500)
    assert data.time == pytest.approx(.5)
    assert not data.warning.number.any()
    assert np.max(np.abs(data.qvel)) < .01
    top = data.geom("table").xpos[2] + model.geom("table").size[2]
    assert data.body("bottle").xpos[2] == pytest.approx(top, abs=.001)
    assert data.body("bottle").xmat[8] > .999
    np.testing.assert_allclose(data.flexvert_xpos[:, 2], data.body("counter").xpos[2]+.004,
                               atol=.001)


def test_drawer_carries_a_loose_block():
    model, data = build(kitchen=True)
    site = data.site("drawer_top_inside")
    block = data.body("block0")
    # Drop a free block into the tray, then apply force only to the drawer.
    q = model.jnt_qposadr[model.body("block0").jntadr[0]]
    data.qpos[q:q+3] = site.xpos
    mj.mj_step(model, data, nstep=300)
    start = block.xpos.copy()
    data.joint("drawer_top").qfrc_applied[0] = 9.
    mj.mj_step(model, data, nstep=400)
    assert not data.warning.number.any()
    assert start[1] - block.xpos[1] > .05
    np.testing.assert_allclose(block.xpos[:2], site.xpos[:2], atol=.002)
    bottom = site.xpos[2] - model.site("drawer_top_inside").size[2]
    assert block.xpos[2] == pytest.approx(bottom+.024, abs=.001)
