import json
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import world_pb2 as pb
from embodiedosworld.episode import Checker, load_episode
from embodiedosworld.hardware import Hardware
from embodiedosworld.record import integration, settle
from embodiedosworld.sdk import Simulation

EPISODE = Path(__file__).parents[1] / "episodes/changes.json"


def test_revisions(tmp_path):
    cfg = load_episode(EPISODE)
    cfg["events"][2]["expected_rev"] = 2
    bad = tmp_path/"bad.json"
    bad.write_text(json.dumps(cfg))
    with pytest.raises(ValueError, match="transition"):
        load_episode(bad)


def test_superseded_goals_and_undone_violation():
    cfg = load_episode(EPISODE)
    with Simulation(kitchen=True, particles=8) as sim:
        initial = settle(sim, cfg)
        np.testing.assert_array_equal(initial, integration(sim))
        checker = Checker(sim, cfg, EPISODE.parent)
        for e in cfg["events"]:
            checker.event(e)
            checker.ack(e["seq"], e["tick"])
            checker.ack(e["seq"], e["tick"]+500)
            checker.sample(e["tick"])
        assert not checker.violations
        for tick, position in [(601, .40), (602, 0)]:
            sim.data.joint("drawer_top").qpos[0] = position
            mj.mj_forward(sim.model, sim.data)
            checker.sample(tick)
        verdict = checker.verdict()
        assert verdict["active"] == 1 and verdict["passed"] == 0
        assert not verdict["success"] and not verdict["events"][-1]["compliant"]
        assert verdict["events"][-1]["ack_ticks"] == 0
        assert [v["tick"] for v in verdict["violations"]] == [601]


def test_no_positive_goals_and_late_ack():
    cfg = load_episode(EPISODE)
    with Simulation(kitchen=True, particles=8) as sim:
        settle(sim, cfg)
        checker = Checker(sim, cfg, EPISODE.parent)
        add, cancel = cfg["events"][1], cfg["events"][4]
        for e in (add, cancel):
            checker.event(e)
            checker.sample(e["tick"])
        assert not checker.ack(999, 601)
        checker.ack(add["seq"], 50)
        checker.ack(cancel["seq"], 751)
        result = checker.verdict()
        assert result["progress"] is None and not result["success"]
        assert not result["events"][-1]["timely"]


def test_base_delay_dedup_and_expiry():
    cfg = load_episode(EPISODE)
    cfg["robot"] = "tiago"
    with Simulation("tiago", kitchen=True) as sim:
        hw = Hardware(sim, cfg, "lockstep")
        command = pb.Command(id="1", base=pb.Twist(linear_m_s=.15), expiry_tick=20)
        for _ in range(2):
            hw.submit(command, 0, [dict(device="base", delay_ticks=5)])
        hw.apply(4)
        assert not sim.base._linear
        hw.apply(5)
        assert sim.base._linear == .15
        assert [r.state for r in hw.receipts].count("applied") == 1
        hw.apply(20)
        assert not sim.base._linear
        command.id = "2"
        hw.submit(command, 0, [dict(device="base", delay_ticks=21)])
        hw.apply(20)
        assert hw.receipts[-1].state == "expired"


def test_joint_validation_and_fault():
    with Simulation() as sim:
        hw = Hardware(sim, load_episode(EPISODE), "lockstep")
        cmd = pb.Command(id="1", expiry_tick=200,
                         joints=pb.JointTarget(position_rad=[99]*7, speed_rad_s=1))
        hw.submit(cmd, 0, [])
        hw.apply(0)
        assert hw.receipts[-1].state == "rejected"
        cmd.id = "2"
        cmd.joints.position_rad[:] = sim.robot.home
        hw.submit(cmd, 0, [])
        hw.apply(0)
        assert hw.receipts[-1].state == "applied"
        frame = hw.sensors(0, [{"device": "external"}, {"device": "wrist"}])
        assert len(frame.images) == 2 and not frame.HasField("odometry")
        assert all(not im.valid and not im.rgb8 and not im.depth_f32_le for im in frame.images)
        assert "objects" not in frame.DESCRIPTOR.fields_by_name


def test_particle_masks_and_wake():
    with Simulation(particles=48) as sim:
        m = sim.model
        for name in ("table", "floor"):
            assert m.geom(name).conaffinity[0] & 2
        for name in sim.robot.gripper:
            b = m.body(name)
            for i in range(b.geomadr[0], b.geomadr[0] + b.geomnum[0]):
                assert not (m.geom_conaffinity[i] & 2)
        sim.step(500)
        before = sim.data.body("cup").xpos.copy()
        _, rotation = sim.arm.get_tcp_pose()
        sim.arm.move_tcp(before+[0, 0, .046], rotation)
        sim.gripper.close()
        sim.arm.move_tcp(before+[0, 0, .146], rotation)
        assert sim.data.body("drop0").xpos[2] > before[2] + .09
