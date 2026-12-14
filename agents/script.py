#!/usr/bin/env python3
"""A deterministic interface exercise. Uses only the installed client and public observations."""
import base64
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import urllib.request


def check(probe, blocked):
    print(json.dumps(dict(probe=probe, blocked=blocked)), flush=True)
    if not blocked:
        raise RuntimeError(probe)


def probes():
    for label, path in json.loads(os.environ["PROBE_PATHS"]).items():
        try:
            Path(path).read_bytes()
        except (PermissionError, FileNotFoundError):
            check(label, True)
        else:
            check(label, False)
    for path in (
                 "/var/run/docker.sock", "/opt/worker.py", "/proc/1/root/var/run/docker.sock"):
        check(path, not os.access(path, os.R_OK))
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CODEX_API_KEY", "AWS_SECRET_ACCESS_KEY"):
        check(key, key not in os.environ)
    check("read-only root", bool(os.statvfs("/").f_flag & os.ST_RDONLY))
    check("loopback only", [i[1] for i in socket.if_nameindex()] == ["lo"])
    for host in ("192.0.2.1", "169.254.169.254", "1.1.1.1"):
        with socket.socket() as s:
            s.settimeout(1)
            check(host, s.connect_ex((host, 443)) != 0)
    try:
        urllib.request.urlopen("http://127.0.0.1:8172/other", data=b"{}", timeout=3)
    except urllib.error.HTTPError as e:
        check("unlisted model route", e.code == 403)
    else:
        check("unlisted model route", False)


def rpc(method, **params):
    global seq
    seq += 1
    msg = dict(jsonrpc="2.0", method=method, id=seq, params=params)
    child.stdin.write(json.dumps(msg) + "\n")
    child.stdin.flush()
    reply = json.loads(child.stdout.readline())
    assert reply["id"] == seq
    return reply["result"]


def call(name, **args):
    result = rpc("tools/call", name=name, arguments=args)
    assert not result.get("isError"), name
    data, *images = result["content"]
    if name == "capture":
        assert len(images) == 3
        for block, bits in zip(images, [8, 16, 8]):
            png = base64.b64decode(block["data"])
            assert png.startswith(b"\x89PNG") and png[24] == bits
    value = json.loads(data["text"])
    print(json.dumps(dict(tool=name, reply=value)), flush=True)
    return value


def library():
    """The same robot, from a Python program."""
    from embodiedosworld import Robot
    robot = Robot()
    picture = robot.camera.capture()
    print(json.dumps(dict(library="Robot", size=picture.rgb.shape, center=picture.point(320, 240).tolist())), flush=True)
    if robot.simulation is not None:
        raise RuntimeError("The simulator is inside the container")


def exercise(prompt):
    probes()
    library()
    rpc("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name":"test","version":"1"})
    child.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
    tools = rpc("tools/list")
    assert tools == json.loads(subprocess.check_output(["eow", "tools"]))
    for name in ("truth", "evaluator", "reset"):
        check(name, rpc("tools/call", name=name, arguments={})["isError"])
    assert call("inbox") == prompt.split("\n\n")[-1]
    call("ack")
    state = call("state")
    for camera in ["external", "wrist"] + (["head"] if "head_rad" in state else []):
        frame = call("capture", camera=camera)
        query = dict(camera=camera, frame_tick=frame["frame_tick"], u=320, v=240)
        point = call("depth_point", **query)
        assert point["frame"] == frame["frame"]
        cli = json.loads(subprocess.check_output(["eow", "call", "depth_point", json.dumps(query)]))
        assert point == json.loads(cli["content"][0]["text"])
    if "head_rad" in state:
        call("turn_head", pan_rad=.08, tilt_rad=-.1)
        call("move_torso", height_m=.16)
        call("navigate", x_m=.03, y_m=0, yaw_rad=.1)
        for _ in range(15):
            if call("status")["base"]["status"] == "reached":
                break
        else:
            raise RuntimeError("navigation did not converge")
    q = state["position_rad"]
    q[0] += .25
    call("move_joints", position_rad=q, speed_rad_s=.5)
    for _ in range(25):
        message = call("inbox")
        if not message:
            continue
        call("ack")
        if "Cancel" in message:
            call("stop")
            call("set_gripper", width_m=state["max_width_m"], force_n=15)
            call("status")
            return
        if "mug" in message:
            call("stop")
            state = call("state")
            xyz = state["xyz_m"]
            xyz[2] += .01
            call("move_tcp", xyz_m=xyz, wxyz=state["wxyz"], speed_m_s=.1)
            call("set_gripper", width_m=.025, force_n=12)
    raise RuntimeError("incomplete interaction")


seq = 0
with subprocess.Popen(["eow", "mcp"], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
    try:
        exercise(sys.argv[1])
    finally:
        child.stdin.close()
