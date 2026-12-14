"""Native hands and planar mobile-base control."""
import numpy as np
import pytest

from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation


@pytest.mark.parametrize("name", ROBOTS)
def test_native_aperture(name):
    with Simulation(name) as sim:
        hand = sim.gripper
        assert (sim.base is not None) == (name == "tiago")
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
