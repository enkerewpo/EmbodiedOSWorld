"""Physical clearance and calibrated work coordinates in the modeled kitchen."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld._kitchen_assets import root
from embodiedosworld.scene import build

pytestmark = pytest.mark.skipif(
    not (root()/"textures/wood/wood_grain_1.png").exists(), reason="needs real task assets")


@pytest.mark.parametrize("robot", ["tiago", "panda", "ur5e", "gen3", "xarm7", "piper"])
def test_modeled(robot):
    m, d = build(robot, kitchen="modeled")
    floor = m.geom("floor").pos[2]
    assert d.body("counter").xpos[2] == pytest.approx(floor+.9)
    swept = set()
    for i in range(m.njnt):
        joint = m.joint(i)
        body = joint.bodyid[0]
        if not joint.name or m.body(body).name != joint.name:
            continue
        if not any(m.geom(g).name.startswith("r5:") for g in np.flatnonzero(m.geom_bodyid == body)):
            continue
        swept.add(joint.name)
        for q in np.linspace(*joint.range, 21):
            d.joint(i).qpos[0] = q
            mj.mj_forward(m, d)
            for c in d.contact:
                if body in m.geom_bodyid[c.geom]:
                    pytest.fail(str((joint.name, q, c.dist, [m.geom(g).name for g in c.geom])))
        d.joint(i).qpos[0] = 0
    assert len(swept) == 21
    assert {"drawer_top", "fridge_door", "stove_door", "sink_spout"} <= swept
    mj.mj_step(m, d, nstep=500)
    assert not d.warning.number.any()
    for name in ("cup", "block0", "bowl", "glass", "mug", "cup2", "bottle", "bottle2"):
        z = floor+.9 if name.startswith("bottle") else d.geom("table").xpos[2]+.022
        assert d.body(name).xpos[2] == pytest.approx(z+(.024 if name == "block0" else 0), abs=.002)
        assert d.body(name).xmat[8] > .998


def test_modeled_draws_and_motion():
    from embodiedosworld._studio_scene import batch_stock, detail, parts
    from embodiedosworld._lightmap import receivers

    m, d = build("tiago", kitchen="modeled")
    draws, images = parts(m)
    expected = {i for i in range(m.ngeom) if m.geom(i).name.startswith("r5:")}
    assert {p.geom for p in draws if "/r5:" in p.name} == expected
    assert all(p.geom is not None for p in draws)
    assert len([p for p in draws if p.name.startswith("world/r5:lime:")]) == 7
    assert any("/r5:floor:" in draws[i].name and face == 5 for i, face, _ in receivers(draws))
    detail(draws, images, m)
    for p in draws:
        if "/r5:" in p.name and m.geom_type[p.geom] == mj.mjtGeom.mjGEOM_BOX:
            # Each vertex must stay on at least one face of the collision box.
            distance = np.abs(np.abs(p.mesh[0])-m.geom_size[p.geom])
            assert distance.min(axis=1).max() < 1e-6
    batched = list(batch_stock(draws, d))
    assert sum(len(p.mesh[3]) for p in batched) == sum(len(p.mesh[3]) for p in draws)
    for key in ("drawer_top", "drawer_bottom", "stove_door", "fridge_door"):
        body = m.body(key)
        ids = set(np.flatnonzero(m.geom_bodyid == body.id))
        assert ids and ids.issubset({p.geom for p in batched if not p.static})
        if key.startswith("drawer"):
            initial = d.site(key+"_inside").xpos.copy()
            d.joint(key).qpos[0] = .39
            mj.mj_forward(m, d)
            np.testing.assert_allclose(d.site(key+"_inside").xpos-initial, [0, -.39, 0])
