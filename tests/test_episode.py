import json
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.episodes.episode import Checker, load_episode, validate_episode
from embodiedosworld.episodes.faults import FAULTS
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.record import integration, settle
from embodiedosworld.simulation import Simulation

EPISODE = Path(__file__).parents[1] / "episodes/changes.json"


def test_revisions(tmp_path):
    cfg = load_episode(EPISODE)
    cfg["events"][2]["expected_rev"] = 2
    bad = tmp_path/"bad.json"
    bad.write_text(json.dumps(cfg), encoding="utf-8")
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
        # A full reopening breaks both the opening ban and the maintained cleanup.
        violations = verdict["violations"]
        assert [v["tick"] for v in violations] == [601, 601]
        assert violations[0]["forbid"] == ["open", "drawer_top"]
        assert violations[1]["require"] == ["closed", "drawer_top"]


def test_canceled_drawer_must_stay_closed():
    cfg = load_episode(EPISODE)
    with Simulation(kitchen=True, particles=8) as sim:
        settle(sim, cfg)
        checker = Checker(sim, cfg, EPISODE.parent)
        for e in (cfg["events"][1], cfg["events"][4]):
            checker.event(e)
            checker.ack(e["seq"], e["tick"])
            checker.sample(e["tick"])
        assert checker.verdict()["success"]
        # Neither open nor closed: a ban on opening alone cannot catch this.
        joint = sim.data.joint("drawer_top")
        joint.qpos[0] = sim.model.joint("drawer_top").range.mean()
        mj.mj_forward(sim.model, sim.data)
        checker.sample(601)
        checker.sample(602)
        joint.qpos[0] = 0
        mj.mj_forward(sim.model, sim.data)
        checker.sample(603)
        result = checker.verdict()
        assert not result["success"]
        violation, = result["violations"]
        assert violation["tick"] == 601
        assert violation["require"] == ["closed", "drawer_top"]


@pytest.mark.parametrize("maintain, samples, failure", [
    (None, [False, False, True, False], None),
    (False, [True, False], None),
    (True, [False, False, True, True], None),
    (True, [False, False, False, True], 2),
    (True, [False, True, False, True], 2),
])
def test_cleanup_deadline_and_maintenance(monkeypatch, maintain, samples, failure):
    from types import SimpleNamespace

    values = iter(samples)
    state = SimpleNamespace(liquid=None, test=lambda *args: next(values))
    monkeypatch.setattr("embodiedosworld.episodes.episode.Predicates", lambda sim: state)
    rule = dict(from_seq=1, require=["closed", "drawer_top"], within_ticks=2)
    if maintain is not None:
        rule["maintain"] = maintain
    checker = Checker(None, {"checks": [rule], "end_tick": len(samples)-1}, EPISODE.parent)
    checker.event(dict(seq=1, op="fault", tick=0, until_tick=1,
                       mode="drop_frames", device="external", visibility="sensor_only"))
    for tick in range(len(samples)):
        checker.sample(tick)
    result = checker.verdict()
    assert result["success"] == (failure is None)
    assert result["checks"][0]["tick"] == (samples.index(True) if failure is None else failure)


def test_maintain_requires_boolean_and_cleanup_rule():
    cfg = load_episode(EPISODE)
    cleanup = next(c for c in cfg["checks"] if "require" in c)
    cleanup["maintain"] = "false"
    with pytest.raises(ValueError, match="maintain"):
        validate_episode(cfg)
    cfg = load_episode(EPISODE)
    cfg["checks"][-1]["maintain"] = True
    with pytest.raises(ValueError, match="maintain"):
        validate_episode(cfg)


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
            hw.submit(command, 0, [dict(device="base", mode="delay", delay_ticks=5)])
        hw.apply(4)
        assert not sim.base.velocity[0]
        hw.apply(5)
        assert sim.base.velocity[0] == .15
        assert [r.state for r in hw.receipts].count("applied") == 1
        hw.apply(20)
        assert not sim.base.velocity[0]
        command.id = "2"
        hw.submit(command, 0, [dict(device="base", mode="delay", delay_ticks=21)])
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
        frame = hw.sensors(0, [dict(device=d, mode="drop_frames") for d in ("external", "wrist")])
        assert len(frame.images) == 2 and not frame.HasField("odometry")
        assert all(not im.valid and not im.rgb8 and not im.depth_f32_le for im in frame.images)
        assert "objects" not in frame.DESCRIPTOR.fields_by_name


def _fault(device, mode, tick=0, until_tick=100, **fields):
    return dict(seq=9, op="fault", device=device, mode=mode, tick=tick, until_tick=until_tick,
                **fields)


def _run(hw, start, end, faults=()):
    """Run the clock over [start, end) and return the odometry of the last tick."""
    for tick in range(start, end):
        hw.apply(tick, faults)
        hw.sim.step()
    return hw.sensors(end, faults).odometry


@pytest.mark.parametrize("robot,fault", [
    ("panda", _fault("odometry", "drift", drift_m_s=.1)),
    ("panda", _fault("base", "stall")),
    ("panda", _fault("base", "delay", delay_ticks=5)),
    ("panda", _fault("arm", "freeze")),
    ("panda", _fault("gripper", "delay", delay_ticks=5)),
    ("panda", _fault("wrist", "stall")),
    ("panda", _fault("wrist", "freeze")),
    ("panda", _fault("wrist", "blur")),
    ("panda", _fault("arm", "stall", tick=100)),
    ("tiago", _fault("base", "delay", delay_ticks=0)),
    ("tiago", _fault("odometry", "stall")),
    ("tiago", _fault("odometry", "drift", drift_m_s=0)),
    ("tiago", _fault("odometry", "drift", drift_m_s=float("nan"))),
])
def test_unsupported_faults(robot, fault):
    cfg = load_episode(EPISODE)
    cfg.update(robot=robot, events=[*cfg["events"], fault])
    with pytest.raises(ValueError, match="fault"):
        validate_episode(cfg)


def test_supported_faults():
    cfg = load_episode(EPISODE)
    cfg["robot"] = "tiago"
    faults = [_fault(device, mode, tick=1, delay_ticks=20, drift_m_s=-.1)
              for mode, fault in FAULTS.items() for device in fault.devices if device != "gnss"]
    for seq, fault in enumerate(faults, 10):
        fault["seq"] = seq
    cfg["events"] += faults
    validate_episode(cfg)


def test_camera_freeze():
    faults = [_fault("wrist", "freeze")]
    with Simulation(camera_width=64) as sim:
        hw = Hardware(sim, dict(load_episode(EPISODE), camera_ticks=100), "lockstep")

        def pictures(tick, faults):
            frame = hw.sensors(tick, faults)
            assert all(image.valid for image in frame.images)
            return {i.calibration.name: (i.rgb8, i.depth_f32_le) for i in frame.images}

        before = pictures(0, [])
        sim.arm.move_joints(np.array(sim.robot.home) + [.3, 0, 0, 0, 0, 0, 0], speed=3)
        during = pictures(100, faults)
        assert during["wrist"] == before["wrist"] and during["external"] != before["external"]
        assert pictures(200, faults)["wrist"] == before["wrist"]
        after = pictures(300, [])
        assert after["wrist"] != before["wrist"] and after["external"] == during["external"]


def test_odometry_drift():
    cfg = load_episode(EPISODE)
    cfg["robot"] = "tiago"
    with Simulation("tiago") as sim:
        hw = Hardware(sim, cfg, "lockstep")
        hw.submit(pb.Command(id="turn", expiry_tick=400, base=pb.Twist(angular_rad_s=1.5)), 0, [])
        yaw = _run(hw, 0, 500).yaw_rad
        assert yaw > .5
        hw.submit(pb.Command(id="drive", target_tick=500, expiry_tick=2000,
                             base=pb.Twist(linear_m_s=.2)), 500, [])
        drift = [_fault("odometry", "drift", drift_m_s=.1)]
        offset = .05*np.array([np.cos(yaw), np.sin(yaw), 0])
        # The error grows for 500 ms and then stays, while the base keeps driving.
        for start, end, faults in ((500, 1000, drift), (1000, 1200, [])):
            seen = _run(hw, start, end, faults)
            np.testing.assert_allclose([seen.x_m, seen.y_m, seen.yaw_rad],
                                       sim.base.get_odometry() + offset, atol=2e-4)


@pytest.mark.parametrize("device", ["arm", "gripper"])
def test_stall(device):
    fault = [_fault(device, "stall")]
    with Simulation() as sim:
        hw = Hardware(sim, load_episode(EPISODE), "lockstep")
        if device == "arm":
            target = dict(joints=pb.JointTarget(position_rad=np.array(sim.robot.home) + .2, speed_rad_s=2))
            state = sim.arm.get_joint_positions
        else:
            target = dict(gripper=pb.Gripper(width_m=.01, force_n=4))
            state = sim.gripper.get_width
        start = state()
        hw.submit(pb.Command(id="1", expiry_tick=1000, **target), 0, [])
        _run(hw, 0, 40)
        hw.submit(pb.Command(id="2", target_tick=45, expiry_tick=1000, **target), 40, fault)
        _run(hw, 40, 140, fault)
        stopped = state()
        assert .003 < np.max(np.abs(stopped - start))
        _run(hw, 140, 440, fault)
        np.testing.assert_allclose(state(), stopped, atol=.001)
        assert [(r.state, r.reason) for r in hw.receipts if r.id == "2"] == [
            ("accepted", ""), ("rejected", "device fault")]
        # The old motion does not resume. A new command works again.
        _run(hw, 440, 640)
        np.testing.assert_allclose(state(), stopped, atol=.001)
        hw.submit(pb.Command(id="3", target_tick=640, expiry_tick=2000, **target), 640, [])
        _run(hw, 640, 1140)
        assert hw.receipts[-1].state == "applied" and np.max(np.abs(state() - stopped)) > .02


def test_base_stall():
    cfg = load_episode(EPISODE)
    cfg["robot"] = "tiago"
    fault = [_fault("base", "stall")]
    with Simulation("tiago") as sim:
        hw = Hardware(sim, cfg, "lockstep")

        def drive(name, tick, faults):
            hw.submit(pb.Command(id=name, target_tick=tick, expiry_tick=2000,
                                 base=pb.Twist(linear_m_s=.3)), tick, faults)

        drive("1", 0, [])
        assert _run(hw, 0, 200).x_m > .04
        drive("2", 200, fault)
        stopped = _run(hw, 200, 250, fault).x_m
        assert hw.receipts[-1].state == "rejected"
        assert _run(hw, 250, 500, fault).x_m == pytest.approx(stopped, abs=.001)
        assert _run(hw, 500, 600).x_m == pytest.approx(stopped, abs=.001)
        drive("3", 600, [])
        assert _run(hw, 600, 800).x_m > stopped + .04


def test_stalled_gripper_keeps_its_grip():
    with Simulation() as sim:
        hw = Hardware(sim, load_episode(EPISODE), "lockstep")
        cup = sim.data.body("cup").xpos.copy()
        _, rotation = sim.arm.get_tcp_pose()
        sim.arm.move_tcp(cup+[0, 0, .046], rotation)
        hw.submit(pb.Command(id="1", expiry_tick=500, gripper=pb.Gripper(force_n=14)), 0, [])
        _run(hw, 0, 400)
        hw.submit(pb.Command(id="2", target_tick=400, expiry_tick=3000,
                             gripper=pb.Gripper(width_m=.08, force_n=14)), 400, [])
        hw.apply(400, [_fault("gripper", "stall")])
        sim.arm.move_tcp(cup+[0, 0, .146], rotation)
        assert sim.data.body("cup").xpos[2] > cup[2] + .09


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


@pytest.mark.parametrize("field", ["outcome", "previous", "tick"])
def test_no_preloaded_rule_state(tmp_path, field):
    cfg = load_episode(EPISODE)
    cfg["checks"][-1][field] = True
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="rule state"):
        load_episode(path)


def test_unreachable_boundary(tmp_path):
    cfg = load_episode(EPISODE)
    cfg["events"][0]["tick"] = .5
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(ValueError, match="boundary"):
        load_episode(path)


def test_forbid_numpy_false_to_true():
    with Simulation(kitchen=True) as sim:
        fault = dict(seq=1, op="fault", tick=0, until_tick=10,
                     mode="drop_frames", device="external", visibility="sensor_only")
        rule = dict(from_seq=1, forbid=["inside", "bottle", "fridge"])
        checker = Checker(sim, {"checks": [rule]}, EPISODE.parent)
        checker.event(fault)
        # Containment and support can return NumPy scalar booleans.
        values = iter(np.array([False, True]))
        checker.state.test = lambda *args: next(values)
        checker.sample(0)
        checker.sample(1)
        assert [v["tick"] for v in checker.violations] == [1]
        json.dumps(checker.verdict())


def test_hold_requires_the_last_consecutive_samples():
    cfg = load_episode(EPISODE)
    with Simulation(kitchen=True, particles=8) as sim:
        settle(sim, cfg)
        checker = Checker(sim, cfg, EPISODE.parent)
        event = cfg["events"][2]
        checker.event(cfg["events"][0])
        checker.ack(1, 0)
        checker.event(event)
        checker.ack(3, event["tick"] + cfg["task_ack_limit_ticks"])
        # One failed sample resets a previously verified hold.
        checker.state.test = lambda *args: True
        for tick in range(100, 300):
            checker.sample(tick)
        assert checker.verdict()["success"]
        checker.state.test = lambda *args: args[0] != "grasped"
        checker.sample(300)
        checker.state.test = lambda *args: True
        for tick in range(301, 500):
            checker.sample(tick)
        verdict = checker.verdict()
        assert verdict["progress"] == 1 and not verdict["success"]
        assert verdict["events"][-1]["held"] == 199
        checker.sample(500)
        assert checker.verdict()["success"]
