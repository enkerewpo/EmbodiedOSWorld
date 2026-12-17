"""Native hands and planar mobile-base control."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation


@pytest.mark.parametrize("name", [name for name, robot in ROBOTS.items() if robot.station])
def test_native_aperture(name):
    with Simulation(name) as sim:
        hand = sim.gripper
        assert hand.get_width() == pytest.approx(hand.max_width)
        assert all(sim.model.body(n).geomnum[0] for n in sim.robot.gripper)
        if name in ("ur5e", "gen3"):
            assert sim.model.tendon_num[sim.model.tendon("rq_split").id] == 2
            assert sim.model.body("rq_base_mount").id > 0
        for invalid in (-.01, hand.max_width+.01, np.nan):
            with pytest.raises(ValueError):
                hand.set_width(invalid)
        with pytest.raises(ValueError):
            hand.set_width(.02, force=0)
        target = hand.max_width/2
        hand.set_width(target, force=14)
        assert sim.data.time == 0
        sim.step(800)
        assert hand.get_width() == pytest.approx(target, abs=.001)
        hand.open()
        assert hand.get_width() > hand.max_width - .004


def test_relative_odometry():
    with Simulation("tiago", kitchen=True) as sim:
        base = sim.base
        for velocity in ((.5, 0), (0, 2), (np.nan, 0)):
            with pytest.raises(ValueError):
                base.set_velocity(*velocity)
        base.set_velocity(0, 1)
        sim.step(500)
        base.stop()
        sim.step(100)
        np.testing.assert_allclose(base.get_odometry(), [0, 0, .5], atol=.001)
        start = sim.data.body("base_link").xpos.copy()
        base.reset_odometry()
        np.testing.assert_array_equal(base.get_odometry(), np.zeros(3))
        base.set_velocity(.1, 0)
        sim.step(500)
        base.stop()
        sim.step(100)
        np.testing.assert_allclose(base.get_odometry(), [.05, 0, 0], atol=.001)
        travel = sim.data.body("base_link").xpos - start
        np.testing.assert_allclose(travel, .05*np.array([np.cos(.5), np.sin(.5), 0]),
                                   atol=.001)


@pytest.mark.parametrize("name", [name for name, robot in ROBOTS.items() if robot.mobile and "arm" in robot.devices])
def test_hand_gets_to_the_heights_that_are_listed(name):
    robot, rng = ROBOTS[name], np.random.default_rng(0)
    with Simulation(name, scene=dict(schema="scene.v1", ground="paving")) as sim:
        sim.step(1500)
        m, d = sim.model, mj.MjData(sim.model)
        d.qpos[:] = sim.data.qpos
        joints = [m.joint(j).qposadr[0] for j in robot.joints]
        torso = [m.joint("torso_lift_joint").qposadr[0]] if sim.torso else []
        heights = []
        for _ in range(60000):
            d.qpos[joints] = rng.uniform(*sim.arm.limits.T)
            d.qpos[torso] = rng.uniform(0, .35)
            mj.mj_kinematics(m, d)
            hand = d.site(robot.tcp)
            # Well ahead of the robot and less than about 30 degrees from level.
            if hand.xpos[0]-sim.data.body(robot.base).xpos[0] > .62 and hand.xmat[2] > .85:
                heights.append(hand.xpos[2])
    low, high = robot.hand_height
    for height in (low, high):
        assert np.abs(np.array(heights)-height).min() < .03
    assert max(heights) < high+.2
