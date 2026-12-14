"""Every robot passes the same tests through the same interfaces. A new robot only has to appear in ROBOTS."""
import numpy as np
import pytest

from embodiedosworld import Robot, RobotError, interfaces
from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation

KINDS = dict(arm=interfaces.Arm, gripper=interfaces.Gripper, base=interfaces.BaseDriver, head=interfaces.Joints,
             torso=interfaces.Joints)


@pytest.fixture(params=ROBOTS)
def name(request):
    return request.param


def place(name):
    """Somewhere to work: the worktable, or a paved yard for robots without one."""
    return {} if ROBOTS[name].station else dict(scene=dict(schema="scene.v1", ground="paving"))


def test_devices_follow_the_interfaces(name):
    with Simulation(name, **place(name)) as sim:
        assert sim.devices and sim.devices.keys() == ROBOTS[name].devices.keys() <= KINDS.keys()
        for kind, device in sim.devices.items():
            assert isinstance(device, KINDS[kind]) and isinstance(device, interfaces.Driver)
            assert getattr(sim, kind) is device
        assert "external" in sim.cameras
        position, quaternion = np.array([.3, -.2, .1]), np.array([.5, .5, .5, .5])
        for there, back in zip(sim.in_base(*sim.in_world(position, quaternion)), (position, quaternion)):
            np.testing.assert_allclose(there, back, atol=1e-9)


def test_one_program_runs_on_every_robot(name):
    with Robot(name, **place(name)) as robot:
        assert robot.camera.capture().rgb.shape == (480, 640, 3)
        if arm := robot.arm:
            assert robot.wrist.capture().frame == "base"
            q = arm.get_joint_positions()
            q[0] += .2
            arm.move_joints(q)
            np.testing.assert_allclose(arm.get_joint_positions(), q, atol=.05)
            before, _ = arm.get_tcp_pose()
            goal = before-[0, 0, .03]
            arm.move_tcp(goal)
            assert np.linalg.norm(arm.get_tcp_pose()[0]-goal) < .02
            with pytest.raises(RobotError):
                arm.move_tcp([3, 0, 0])
            with pytest.raises(RobotError):
                arm.move_joints([0])
        if gripper := robot.gripper:
            gripper.open()
            assert gripper.get_width() > gripper.max_width-.005
            assert not gripper.close()
            with pytest.raises(RobotError):
                gripper.set_width(gripper.max_width+.01)
        if base := robot.base:
            np.testing.assert_allclose(base.get_odometry(), 0, atol=.06)
            base.move(angular=.8, seconds=2)
            assert base.get_odometry()[2] > .8
            base.navigate(1, .5, 0)
            np.testing.assert_allclose(base.get_odometry(), [1, .5, 0], atol=.12)
            base.move(linear=-.3, seconds=2)
            assert base.get_odometry()[0] < .8
            assert robot.head.capture().rgb.any()
            with pytest.raises(RobotError):
                base.move(linear=5)
        robot.stop()


def test_a_scene_without_ground_keeps_walking_robots_out():
    with pytest.raises(ValueError, match="no worktable"):
        Simulation("go2", scene="apartment")
    with pytest.raises(ValueError, match="moves around"):
        Simulation("panda", scene=dict(schema="scene.v1", ground="paving"))
