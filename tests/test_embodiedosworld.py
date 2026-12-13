import json
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.camera import point_cloud
from embodiedosworld.robots import ROBOTS
from embodiedosworld.scenes.compose import build, particle_counts
from embodiedosworld.sdk import Simulation


@pytest.mark.parametrize("name", ROBOTS)
def test_ik_and_grasp(name):
    with Simulation(name) as sim:
        arm = sim.arm
        for joint, limits in zip(sim.robot.joints, sim.robot.limits):
            j = sim.model.joint(joint)
            if j.limited[0]:
                np.testing.assert_allclose(j.range, limits)
            else:
                assert np.isinf(limits).all()

        _, quat = arm.get_tcp_pose()
        target = np.array(sim.robot.station) + [0, 0, .046]
        arm.move_tcp(target, quat)
        assert np.linalg.norm(arm.get_tcp_pose()[0]-target) < .005
        sim.gripper.close(14)
        assert .055 < sim.gripper.get_width() < .065
        cup = sim.data.body("cup")
        initial = cup.xpos.copy()
        target[2] += .1
        arm.move_tcp(target, quat)
        sim.step(200)
        assert np.linalg.norm(arm.get_tcp_pose()[0]-target) < .005
        assert cup.xpos[2] > initial[2]+.09
        assert np.linalg.norm(cup.xpos[:2]-target[:2]) < .02
        contacts = [{sim.model.body(sim.model.geom_bodyid[g]).name for g in c.geom}
                    for c in sim.data.contact]
        for finger in sim.robot.gripper:
            assert {"cup", finger} in contacts


@pytest.mark.parametrize("name", ROBOTS)
def test_calibration_and_projection(name):
    calibration = json.loads((Path(__file__).parents[1]/"calibration"/f"{name}.yaml").read_text())
    with Simulation(name) as sim:
        for camera in (sim.camera, sim.wrist):
            entry = calibration[camera.name]
            np.testing.assert_allclose(entry["K"], camera.K)
            np.testing.assert_allclose(entry["T_world_camera"], camera.T_world_camera, atol=1e-7)
            np.testing.assert_allclose(entry["T_base_camera"], camera.T_base_camera, atol=1e-7)

        rgb, depth, K, T = sim.camera.capture()
        center = sim.data.body("block0").xpos
        pixel = K @ (T[:3, :3].T @ (center-T[:3, 3]))
        assert pixel[2] > 0
        u, v = np.rint(pixel[:2]/pixel[2]).astype(int)
        assert 0 <= u < 640 and 0 <= v < 480
        r, g, b = rgb[v, u]
        assert r > g > 3*int(b)
        hit = point_cloud(depth, K, T)[v, u]
        assert abs(np.max(abs(hit-center))-.024) < .001
        if name == "panda":
            # Looking through the rim should hit the inside of the cup floor.
            _, depth, K, T = sim.wrist.capture()
            bottom = sim.data.body("cup").xpos + [0, 0, .006]
            pixel = K @ (T[:3, :3].T @ (bottom-T[:3, 3]))
            u, v = np.rint(pixel[:2]/pixel[2]).astype(int)
            hit = point_cloud(depth, K, T)[v, u]
            np.testing.assert_allclose(hit, bottom, atol=.001)


def test_nonblocking():
    with Simulation("xarm7") as sim:
        arm = sim.arm
        q = arm.get_joint_positions()
        goal = q.copy()
        goal[0] += .1
        arm.move_joints(goal, speed=.5, blocking=False)
        np.testing.assert_array_equal(arm.get_joint_positions(), q)
        sim.step(100)
        assert q[0] < arm.get_joint_positions()[0] < goal[0]
        sim.step(600)
        np.testing.assert_allclose(arm.get_joint_positions(), goal, atol=.002)
        with pytest.raises(ValueError):
            arm.move_joints(q + 12)
        _, quat = arm.get_tcp_pose()
        with pytest.raises(ValueError):
            arm.move_tcp(sim.robot.station, quat)


def test_particles_and_flex():
    model, data = build("xarm7", particles=16, radius=.006, cloth=True)
    assert model.nflex == 1
    assert particle_counts(data) == {"cup": 16, "bowl": 0, "mug": 0}
    mj.mj_step(model, data, nstep=300)
    assert particle_counts(data)["cup"] == 16
    assert np.ptp(data.flexvert_xpos[:, 2]) > .01
