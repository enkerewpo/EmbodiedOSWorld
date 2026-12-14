"""What a ROS 2 system gets: a robot description that matches the robot, and sensors that match the scene."""
import json
from queue import Queue
from xml.etree import ElementTree as ET

import grpc
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import sensors
from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc
from embodiedosworld.connect.server import World, serve
from embodiedosworld.robots import ROBOTS
from embodiedosworld.simulation import Simulation
from embodiedosworld.urdf import describe

YARD = {"schema": "scene.v1", "ground": "paving"}


@pytest.mark.parametrize("name", ROBOTS)
def test_the_description_moves_like_the_robot(name):
    place = dict(scene=YARD) if ROBOTS[name].mobile else {}
    with Simulation(name, **place) as sim:
        if sim.arm:
            middle = sim.arm.limits.mean(axis=1)
            sim.data.qpos[[sim.model.joint(j).qposadr[0] for j in sim.robot.joints]] += .2*np.sign(
                np.where(np.isfinite(middle), middle, 0)-sim.arm.get_joint_positions())
        mj.mj_kinematics(sim.model, sim.data)
        text, joints, _ = describe(sim)
        spec = mj.MjSpec.from_string(text)
        spec.compiler.fusestatic = False
        model = spec.compile()
        data = mj.MjData(model)
        for joint in joints:
            data.qpos[model.joint(joint).qposadr[0]] = sim.data.joint(joint).qpos[0]
        mj.mj_kinematics(model, data)
        names = [model.body(b).name for b in range(1, model.nbody)]
        checked = 0
        for body in range(sim.model.nbody):
            part = sim.model.body(body).name
            if part in names and part != "base_link":
                position, quaternion = sim.in_base(sim.data.xpos[body], sim.data.xquat[body])
                np.testing.assert_allclose(data.body(part).xpos, position, atol=1e-5, err_msg=part)
                assert abs(data.body(part).xquat @ quaternion) == pytest.approx(1, abs=1e-6), part
                checked += 1
        assert checked >= (len(sim.robot.joints) or 12)
        if sim.arm:
            np.testing.assert_allclose(data.body("tcp").xpos, sim.in_base(*sim.arm.get_tcp_pose())[0], atol=1e-5)


def test_links_that_never_touch_are_named():
    with Simulation("tiago", scene=YARD) as sim:
        _, _, text = describe(sim)
    apart = {frozenset((pair.get("link1"), pair.get("link2")))
             for pair in ET.fromstring(text).iter("disable_collisions")}
    assert {"arm_1_link", "arm_3_link"} in apart
    assert not any(pair in apart for pair in (
        {"arm_6_link", "base_link"}, {"arm_5_link", "head_2_link"}, {"arm_4_link", "torso_lift_link"}))


def test_lidars_measure_a_wall_and_the_inertial_unit_gravity():
    wall = dict(YARD, blocks=[dict(block="office", at=[0, 6])])
    with Simulation("tiago", scene=wall, start=(0, -3, np.pi/2)) as sim:
        lidar = sensors.Lidar(sim)
        ranges, hit = lidar.scan(), np.zeros(1, np.int32)
        assert np.isfinite(ranges).sum() > 100 and len(ranges) == sensors.SCAN_BEAMS
        start = sim.data.body("base_link").xpos+[0, 0, sim.base.laser]
        for i in np.flatnonzero(np.isfinite(ranges))[5::40]:
            way = np.pi/2-np.pi+i*2*np.pi/sensors.SCAN_BEAMS  # the robot looks along +y
            true = mj.mj_ray(sim.model, sim.data, start, np.array([np.cos(way), np.sin(way), 0]), None, 1,
                             sim.model.body("base_link").id, hit)
            assert ranges[i] == pytest.approx(true, abs=1e-6)
        points = lidar.cloud()
        assert len(points) > 500
        low = points[points[:, 2] < -.2]
        assert len(low) and low[:, 2].mean() == pytest.approx(-sim.base.laser, abs=.03)  # the ground
        mid360 = sensors.Lidar(sim, "mid360")
        first = mid360.cloud()
        up = np.arctan2(first[:, 2], np.linalg.norm(first[:, :2], axis=1))
        assert len(first) > 500 and -7.01 < np.rad2deg(up).min() and np.rad2deg(up).max() < 52.01
        sim.step(1500)
        assert not np.isin(mid360.cloud()[:, 0], first[:, 0]).any()  # other directions in every sweep
        quaternion, turning, force = sensors.Imu(sim).read()
        assert abs(turning).max() < .05 and force[2] == pytest.approx(9.81, abs=.2)
        assert abs(quaternion @ [np.cos(np.pi/4), 0, 0, np.sin(np.pi/4)]) > .999


def _run(tmp_path, robot, seconds, wanted, commands):
    """Serve one episode, ask for sensors, send commands by tick and return every sensor frame."""
    (tmp_path/"go.bddl").write_text("""(define (problem go-0) (:domain embodiedosworld)
        (:objects agent.n.01_1 - agent.n.01 spot - location.n.01)
        (:init ) (:goal (and (in_region ?agent.n.01_1 ?spot))))""", encoding="utf-8")
    cfg = dict(
        schema="episode.v1", instance="yard-01/go", robot=robot, seed=0, physics_hz=1000, end_tick=1000*seconds,
        decision_ticks=20, camera_ticks=500, video_ticks=500, trace_ticks=20, settle_ticks=500, task_ack_limit_ticks=500,
        scene=dict(YARD, blocks=[dict(block="office", at=[0, 6])], locations=[dict(name="spot", at=[1, 0], size=[1, 1])],
                   gnss=dict(latitude=40, longitude=116, north=90)),
        events=[dict(tick=0, seq=1, op="add", task="A", rev=1, text="Go")],
        checks=[{"for": "A@1", "final": str(tmp_path/"go.bddl")}])
    episode = tmp_path/"episode.json"
    episode.write_text(json.dumps(cfg), encoding="utf-8")
    world = World(episode, tmp_path/"trial")
    server, port = serve(world, "127.0.0.1:0")
    frames, receipts, hello = [], {}, None
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}", options=[("grpc.max_receive_message_length", 8 << 20)]) as channel:
            replies = Queue()
            for packet in rpc.WorldStub(channel).Run(iter(replies.get, None), timeout=300):
                receipts.update({r.id: r for r in packet.receipts})
                if packet.finished:
                    break
                reply, now = pb.Input(header=packet.header), packet.header.sim_tick
                if packet.HasField("hello"):
                    hello = packet.hello
                    reply.ready.CopyFrom(pb.Ready(protocol=hello.protocol, profile_sha256=hello.profile_sha256,
                                                  sensors=wanted))
                reply.acks.extend(pb.Ack(event_id=e.event_id) for e in packet.events)
                if packet.HasField("sensors"):
                    frames.append(packet.sensors)
                    for name, target in commands.pop(now, {}).items():
                        reply.commands.add(id=name, target_tick=now, expiry_tick=1000*seconds-1, **{name: target})
                replies.put(reply)
            replies.put(None)
    finally:
        server.stop(5).wait()
    assert world.error is None
    return hello, frames, receipts


def test_tiago_streams_what_navigation_needs_and_follows_a_path(tmp_path, monkeypatch):
    monkeypatch.setenv("EOW_RENDERER", "classic")
    home = np.array(ROBOTS["tiago"].home)
    path = np.array([home, home+[.3, 0, 0, 0, 0, 0, 0], home+[.3, -.3, 0, 0, 0, 0, 0]])
    hello, frames, receipts = _run(tmp_path, "tiago", 4, ("scan", "points", "imu", "joints", "head_camera"), {
        200: dict(trajectory=pb.Trajectory(position_rad=path.ravel(), time_s=[0, 1, 2]), head=pb.Posture(position=[.3, -.2]),
                  base=pb.Twist(linear_m_s=.3))})
    assert {r.state for r in receipts.values()} == {"applied"}
    sweeps = [f.capture_tick for f in frames if f.HasField("scan")]
    assert sweeps == [f.capture_tick for f in frames if f.HasField("points")] == list(range(0, 4000, 100))
    assert {i.calibration.name for f in frames for i in f.images} == {"external", "wrist", "head_camera"}
    last, names = frames[-1], list(hello.urdf_joints)
    assert last.odometry.linear_m_s == pytest.approx(.3, abs=.02) and last.odometry.x_m > 1
    assert last.joint_position[names.index("head_1_joint")] == pytest.approx(.3, abs=.02)
    np.testing.assert_allclose(last.position_rad, path[-1], atol=.02)
    halfway = next(f for f in frames if f.capture_tick == 1200)
    assert halfway.position_rad[0] == pytest.approx(path[1, 0], abs=.03)
    # The robot looks along +x, which is south here.
    half = np.arctan2(last.imu.wxyz[3], last.imu.wxyz[0])
    assert np.cos(2*half-(-np.pi/2)) == pytest.approx(1, abs=.01)


def test_the_dog_walks_sideways(tmp_path, monkeypatch):
    monkeypatch.setenv("EOW_RENDERER", "classic")
    hello, frames, receipts = _run(tmp_path, "go2", 4, ("scan", "joints"), {0: dict(base=pb.Twist(lateral_m_s=.2))})
    assert {r.state for r in receipts.values()} == {"applied"}
    assert frames[-1].odometry.y_m > .4 and frames[10].scan.leveled and len(hello.urdf_joints) == 12
    assert hello.base_height_m == pytest.approx(.34)
