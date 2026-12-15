from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pytest

from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.episodes.collection import Collection
from embodiedosworld.episodes.episode import Checker, load_episode
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.record import settle
from embodiedosworld.simulation import Simulation


EPISODE = Path(__file__).parents[1] / "episodes/changes.json"


def test_collection_dispatch_and_fault(tmp_path, monkeypatch):
    cfg = load_episode(EPISODE)
    with Simulation(kitchen=True, particles=8) as sim:
        settle(sim, cfg)
        hw = Hardware(sim, cfg, "lockstep")
        checker = Checker(sim, cfg, EPISODE.parent)
        for camera in hw.cameras:
            monkeypatch.setattr(camera, "height", 2)
            monkeypatch.setattr(camera, "width", 4)
            monkeypatch.setattr(camera, "render_rgbd", lambda: (np.ones((2, 4, 3), np.uint8),
                                                                np.full((2, 4), .123, np.float32)))
        root = tmp_path / "episode"
        with pytest.raises(ValueError):
            Collection(root, hw, checker, 1001, "os")
        with Collection(root, hw, checker, 10, "os") as rec:
            for tick in range(601):
                for event in cfg["events"]:
                    if event["tick"] == tick:
                        checker.event(event)
                        checker.ack(event["seq"], tick)
                checker.sample(tick)
                if tick == 0:
                    for name, width in (("valid", .034), ("bad", 2.)):
                        hw.submit(pb.Command(id=name, target_tick=100, expiry_tick=200,
                                             gripper=pb.Gripper(width_m=width, force_n=12)), 0, [])
                hw.apply(tick)
                if not tick % 500:
                    faults = [cfg["events"][3]] if tick else []
                    rec.frame = hw.sensors(tick, faults)
                sim.step()
            rec.finish(checker.verdict())
        assert sim.before_step is None
        assert not (root / "privileged").exists()
        meta = json.loads((root / "episode.json").read_text(encoding="utf-8"))
        assert meta["frames"] == 7 and not meta["success"]
        assert meta["config_sha256"] == sha256(json.dumps(
            cfg, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        with np.load(root / "samples.npz") as rows:
            np.testing.assert_equal(rows["tick"], np.arange(0, 601, 100))
            np.testing.assert_equal(rows["action"][1:, 7], .034)
            assert not rows["gripper_valid"][0]
            assert rows["gripper"][1, 0] > .07
            assert json.loads(rows["revisions"][1]) == {"A": 2, "B": 1}
            assert json.loads(rows["revisions"][-1]) == {"A": 2}
            assert "orange cup" in rows["instruction"][-1]
        for i in (5, 6):
            with np.load(root / "frames" / f"{i:06d}.npz") as sample:
                assert sample["external_valid"] and not sample["wrist_valid"]
                np.testing.assert_equal(sample["wrist_rgb"], 0)
                np.testing.assert_equal(sample["external_depth"], np.float32(.123))


def test_teleop_device_messages():
    import runpy

    teleop = runpy.run_path(str(EPISODE.parents[1] / "scripts" / "teleop.py"))
    hello = pb.Hello(end_tick=120, profile=pb.RobotProfile(
        physics_hz=1000, decision_ticks=50, max_width_m=.08,
        max_linear_m_s=.5, max_angular_rad_s=1.))
    packet = pb.Output(header=pb.Header(sim_tick=100), sensors=pb.SensorFrame(
        tcp=pb.Pose(xyz_m=[.45, 0, .1], wxyz=[1, 0, 0, 0])))
    reply = pb.Input()
    teleop["command"](reply, packet, hello, [0, 0, 1, 0, 0], True)
    drive, reach, grip = reply.commands
    assert drive.base.linear_m_s == drive.base.angular_rad_s == 0
    assert reach.tcp.pose.xyz_m[2] == pytest.approx(.106)
    assert grip.gripper.width_m == .08
    assert all(c.target_tick == 100 and c.expiry_tick == 120 for c in reply.commands)
    reply.Clear()
    teleop["command"](reply, packet, hello, [1, 0, 0, 1, -1], None)
    assert len(reply.commands) == 1 and reply.commands[0].base.linear_m_s > 0
