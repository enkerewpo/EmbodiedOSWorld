"""Tests at the public robot boundary, with the checker kept on the host."""

import base64
import io
import json

import imageio_ffmpeg
import numpy as np
from PIL import Image
import pytest

from embodiedosworld.policy_tools.world import World


def test_camera_clock_and_artifacts(tmp_path):
    world = World("showcase_stack", tmp_path)
    assert world.scene["kitchen"] == "modeled"
    for method, params in [
        ("finish", {}), ("eval", {}), ("truth", {}), ("reset", {}),
        ("state", {"objects": True}), ("camera", {"name": "head"}),
        ("wait", {"ticks": True}), ("wait", {"ticks": world.end_tick + 1}),
        ("action", {"kind": "gripper", "width_m": -.1, "force_n": 1}),
        ("action", {"kind": "base", "linear_m_s": .1, "angular_rad_s": 0}),
        ("action", {"kind": "joints", "position_rad": [float("nan")]*7, "speed_rad_s": 1}),
    ]:
        with pytest.raises(ValueError):
            world.call(method, params)
    state = world.call("state", {})
    assert state["tick"] == 0 and state["cameras"] == ["external", "wrist"]
    assert set(state["actions"]) == {"tcp", "joints", "gripper"}
    assert not {"objects", "predicates", "success", "progress"} & state.keys()
    frame = world.call("camera", {"name": "external"})
    json.dumps([state, frame], allow_nan=False)
    rgb, depth = [np.asarray(Image.open(io.BytesIO(base64.b64decode(frame[k]))))
                  for k in ("rgb_png", "depth_png")]
    assert rgb.shape == (480, 640, 3) and rgb.std() > 1
    assert depth.shape == (480, 640) and depth.dtype == np.uint16
    assert frame["K"][0][2] == 319.5
    matrix = np.asarray(frame["T_base_camera"])
    assert np.linalg.det(matrix[:3, :3]) == pytest.approx(1)
    world.call("action", dict(kind="gripper", width_m=.03, force_n=12))
    assert world.call("wait", {"ticks": 300})["tick"] == 300
    state = world.call("state", {})
    assert state["width_m"] == pytest.approx(state["target_width_m"], abs=.002)
    verdict = world.finish()
    assert not verdict["success"] and verdict["end_tick"] == 550
    assert json.loads((tmp_path / "verdict.json").read_text()) == verdict == world.finish()
    assert verdict["frame_ticks"][0] == 0 and verdict["frame_ticks"][-1] == 550
    frames = imageio_ffmpeg.read_frames(str(tmp_path / verdict["video"]))
    assert next(frames)["size"] == (640, 480)
    assert sum(1 for _ in frames) == len(verdict["frame_ticks"])
    log = [json.loads(line) for line in (tmp_path / "actions.jsonl").read_text().splitlines()]
    assert [row["method"] for row in log] == ["state", "camera", "action", "wait", "state"]
    with pytest.raises(ValueError):
        world.call("state", {})


def test_mobile_devices_and_limits(tmp_path):
    world = World("stow_bottle", tmp_path, robot="tiago")
    state = world.call("state", {})
    assert "head" in state["cameras"]
    assert world.call("camera", {"name": "head"})["depth_png"]
    with pytest.raises(ValueError):
        world.call("action", dict(kind="head", pan_rad=.2, tilt_rad=3))
    world.call("action", dict(kind="head", pan_rad=.1, tilt_rad=-.1))
    world.call("action", dict(kind="torso", height_m=.17))
    world.call("action", dict(kind="base", linear_m_s=.05, angular_rad_s=0))
    world.call("action", dict(kind="joints", position_rad=state["position_rad"], speed_rad_s=1))
    world.call("wait", {"ticks": 300})
    new = world.call("state", {})
    assert new["odometry_xy_yaw"][0] > 0
    assert new["head_rad"][0] > 0 and new["head_rad"][1] < 0
    assert new["torso_m"] > state["torso_m"]
    assert not world.finish()["success"]


def test_panda_pour_through_public_commands(tmp_path):
    """Physical positive control, including the two wrist rotations."""
    from scipy.spatial.transform import Rotation

    world = World("pour_water", tmp_path)
    state = world.call("state", {})
    start = Rotation.from_quat(state["wxyz"], scalar_first=True)

    def tcp(pos, speed, ticks, tilt=0):
        orientation = Rotation.from_euler("x", tilt, degrees=True) * start
        world.call("action", dict(kind="tcp", xyz_m=pos,
                                  wxyz=orientation.as_quat(scalar_first=True).tolist(),
                                  speed_m_s=speed))
        world.call("wait", {"ticks": ticks})

    tcp([.46, 0, .096], .32, 900)
    world.call("action", dict(kind="gripper", width_m=0, force_n=18))
    world.call("wait", {"ticks": 400})
    tcp([.46, 0, .245], .28, 1050)
    target = [.48, .17, .275]
    tcp(target, .32, 1050)
    tcp(target, .2, 1750, -85)
    tcp(target, .2, 1500, -113)
    result = world.finish()
    assert result["success"] and result["events"][0]["held"] >= 200
