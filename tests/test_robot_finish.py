"""Depth correspondence and physics of the modeled kitchen robot finishes."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.robots import finishes
from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.rendering.studio import parts
from embodiedosworld.scenes.compose import build


@pytest.mark.skipif(not (root()/"textures/wood/wood_grain_1.png").exists(),
                    reason="needs real task assets")
@pytest.mark.parametrize("robot, count", [("panda", 11), ("tiago", 5)])
def test_hardware(robot, count, monkeypatch):
    m, data = build(robot, kitchen="modeled")
    ids = [i for i in range(m.ngeom) if m.geom(i).name.startswith("robot:")]
    assert len(ids) == count
    assert not (m.geom_contype[ids] | m.geom_conaffinity[ids]).any()
    draws, images = parts(m)
    assert {p.geom for p in draws if "/robot:" in p.name} == set(ids)
    by_name = {p.name: p for p in draws}
    if robot == "panda":
        assert by_name["left_finger/finger_1"].rough > by_name["link1/link1"].rough
        assert by_name["hand/hand_2"].metal == 0
        assert by_name["link0/link0_2"].metal > .8
    else:
        torso = by_name["torso_lift_link/torso_lift_with_arm"]
        assert images[torso.maps["color"]].shape == images[torso.maps["orm"]].shape
        assert (torso.mesh[2][:, 1] > .5).any()
        assert by_name["base_link/base"].maps["color"] == "pal-base"
        assert by_name["head_2_link/head_2"].maps["color"] != torso.maps["color"]
    monkeypatch.setattr(finishes, "detail", lambda spec: None)
    baseline, reset = build(robot, kitchen="modeled")
    assert m.ngeom == baseline.ngeom + count
    for field in ("body_mass", "body_inertia", "body_ipos", "jnt_range", "cam_fovy"):
        np.testing.assert_array_equal(getattr(m, field), getattr(baseline, field))
    mj.mj_step(m, data, nstep=100)
    mj.mj_step(baseline, reset, nstep=100)
    for field in ("qpos", "qvel", "cam_xpos", "cam_xmat"):
        np.testing.assert_array_equal(getattr(data, field), getattr(reset, field))
