"""Exercise the actual application boundary, including two full-size RGB-D images."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys

import grpc
import numpy as np
import pytest

from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc
from embodiedosworld.connect.server import World, serve


@pytest.mark.parametrize("observer_video", [True, False])
def test_reference_trial(tmp_path, observer_video):
    root = Path(__file__).parents[1]
    output = tmp_path/"trial"
    world = World(root/"episodes/changes.json", output, observer_video=observer_video)
    server, port = serve(world, "127.0.0.1:0")
    try:
        subprocess.run([sys.executable, str(root/"scripts/client.py"),
                        "--address", f"127.0.0.1:{port}"], check=True, timeout=600)
    finally:
        server.stop(5).wait()
    assert world.done.is_set() and world.error is None
    result = json.loads((output/"result.json").read_text(encoding="utf-8"))
    assert result["success"] and result["active"] == result["passed"] == 1
    assert result["observer_video"] is observer_video
    assert (output/"observer.mp4").is_file() is observer_video
    assert result["rendering"]["rgb"] in {"classic", "filament"}
    assert result["rendering"]["depth"] == "classic"
    manifest = json.loads((output/"manifest.json").read_text(encoding="utf-8"))
    assert {"code/__init__.py", "code/robots/__init__.py", "inputs/episode.json"} <= manifest["sha256"].keys()
    assert result["events"][2]["held"] >= 200
    assert all(check["outcome"] for check in result["checks"])
    for name, digest in result["sha256"].items():
        assert sha256((output/name).read_bytes()).hexdigest() == digest
    sensors = [json.loads(line) for line in (output/"sensors.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(s["tick"], s["images"]["wrist"]) for s in sensors if s["images"]][:3] == [
        (0, True), (500, False), (1000, True)]
    with np.load(output/"truth.npz") as trace:
        np.testing.assert_array_equal(trace["integration"][0], np.load(output/"start.npy"))
        np.testing.assert_array_equal(trace["tick"], np.arange(0, 2601, 20))
    with gzip.open(output/"poses.jsonl.gz") as track:
        assert [json.loads(row)["tick"] for row in track] == list(range(2601))


@pytest.mark.parametrize("clock", ["lockstep", "realtime"])
def test_silent_faults_while_driving(tmp_path, monkeypatch, clock):
    """The stream and the recording show the same frozen picture and odometry error."""
    monkeypatch.setenv("EOW_RENDERER", "classic")
    root = Path(__file__).parents[1]
    cfg = json.loads((root/"episodes/changes.json").read_text(encoding="utf-8"))
    cfg.update(robot="tiago", end_tick=500, camera_ticks=100, pose_ticks=50, checks=[
        {"for": "A@1", "final": str(root/"tasks/move_mug.bddl")}])
    cfg["events"] = cfg["events"][:1] + [
        dict(tick=180, op="fault", until_tick=400, visibility="sensor_only", **fault) for fault in (
            dict(seq=2, device="wrist", mode="freeze"),
            dict(seq=3, device="odometry", mode="drift", drift_m_s=.2))]
    episode = tmp_path/"episode.json"
    episode.write_text(json.dumps(cfg), encoding="utf-8")
    world = World(episode, tmp_path/"trial", clock, record_fps=50)
    server, port = serve(world, "127.0.0.1:0")
    frames = {}
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}", options=[
                ("grpc.max_receive_message_length", 8 << 20)]) as channel:
            replies = Queue()
            for packet in rpc.WorldStub(channel).Run(iter(replies.get, None), timeout=300):
                if packet.finished:
                    break
                assert all(event.op != "fault" for event in packet.events)
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    reply.ready.protocol = packet.hello.protocol
                    reply.ready.profile_sha256 = packet.hello.profile_sha256
                reply.acks.extend(pb.Ack(event_id=e.event_id) for e in packet.events)
                if packet.HasField("sensors"):
                    tick = packet.sensors.capture_tick
                    frames[tick] = packet.sensors
                    reply.commands.add(id=str(tick), target_tick=packet.header.sim_tick+100,
                                       expiry_tick=500, base=pb.Twist(linear_m_s=.4))
                replies.put(reply)
            replies.put(None)
    finally:
        server.stop(5).wait()
    assert world.error is None
    pictures = {t: {i.calibration.name: i for i in f.images} for t, f in frames.items() if f.images}
    assert list(pictures) == [0, 100, 200, 300, 400]
    assert all(image.valid and image.rgb8 for p in pictures.values() for image in p.values())
    wrist = {t: (p["wrist"].rgb8, p["wrist"].depth_f32_le) for t, p in pictures.items()}
    assert wrist[100] == wrist[200] == wrist[300] != wrist[400]
    assert pictures[200]["external"].rgb8 != pictures[300]["external"].rgb8
    with np.load(tmp_path/"trial/recording/samples.npz") as rows:
        tick, x = rows["tick"], rows["odometry"][:, 0]
        assert x[tick == 300] == pytest.approx(frames[300].odometry.x_m, abs=1e-3)
        # TIAGo starts at heading zero, so the world gives the true distance.
        error = x - (rows["base"][:, 0] - rows["base"][0, 0])
        np.testing.assert_allclose(error, .2*(np.clip(tick, 180, 400)-180)/1000, atol=1e-3)
    for i in range(9, 20):
        with np.load(tmp_path/f"trial/recording/frames/{i:06d}.npz") as sample:
            assert sample["wrist_valid"] and sample["wrist_rgb"].tobytes() == wrist[100][0]
            assert sample["wrist_depth"].tobytes() == wrist[100][1]
    with gzip.open(tmp_path/"trial/poses.jsonl.gz") as track:  # at pose_ticks and video_ticks
        assert [json.loads(row)["tick"] for row in track] == [
            tick for tick in range(501) if tick % 50 == 0 or tick % cfg["video_ticks"] == 0]


def test_a_robot_dog_passes_a_scored_task(tmp_path, monkeypatch):
    """Legs take the same messages as wheels, and a curb in the way."""
    monkeypatch.setenv("EOW_RENDERER", "classic")
    (tmp_path/"cross.bddl").write_text("""(define (problem cross-0) (:domain embodiedosworld)
        (:objects agent.n.01_1 - agent.n.01 far_side - location.n.01)
        (:init ) (:goal (and (in_region ?agent.n.01_1 ?far_side))))""", encoding="utf-8")
    cfg = dict(
        schema="episode.v1", instance="yard-01/cross", robot="go2", seed=0, physics_hz=1000, end_tick=6000,
        decision_ticks=100, camera_ticks=500, video_ticks=500, trace_ticks=20, settle_ticks=500, task_ack_limit_ticks=500,
        scene=dict(schema="scene.v1", ground="paving", blocks=[dict(block="stairs", at=[1.6, 0], turn=-90, options=dict(rise=.17, width=1.6))],
                   locations=[dict(name="far_side", at=[3, 0], size=[1, 2])]),
        events=[dict(tick=0, seq=1, op="add", task="A", rev=1, text="Cross the yard")],
        checks=[{"for": "A@1", "final": str(tmp_path/"cross.bddl")}])
    episode = tmp_path/"episode.json"
    episode.write_text(json.dumps(cfg), encoding="utf-8")
    world = World(episode, tmp_path/"trial")
    server, port = serve(world, "127.0.0.1:0")
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}", options=[("grpc.max_receive_message_length", 8 << 20)]) as channel:
            replies, x = Queue(), 0
            for packet in rpc.WorldStub(channel).Run(iter(replies.get, None), timeout=300):
                if packet.finished:
                    break
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    assert not packet.hello.profile.joints and packet.hello.profile.max_linear_m_s > .5
                    reply.ready.protocol = packet.hello.protocol
                    reply.ready.profile_sha256 = packet.hello.profile_sha256
                reply.acks.extend(pb.Ack(event_id=e.event_id) for e in packet.events)
                if packet.HasField("sensors"):
                    x, now = packet.sensors.odometry.x_m, packet.header.sim_tick
                    reply.commands.add(id=str(now), target_tick=now+100, expiry_tick=now+400,
                                       base=pb.Twist(linear_m_s=.6 if x < 3 else 0))
                replies.put(reply)
            replies.put(None)
    finally:
        server.stop(5).wait()
    assert world.error is None and x > 2.5
    assert json.loads((tmp_path/"trial/result.json").read_text(encoding="utf-8"))["success"]
