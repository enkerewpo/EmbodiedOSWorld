"""Strict model-facing RTX dispatch and opt-in physical-device qualification."""

import base64
import io
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from embodiedosworld import camera as camera_module
from embodiedosworld.camera import Camera
from embodiedosworld.connect import world_pb2 as pb
from embodiedosworld.connect.tools import RobotTools, catalog
from embodiedosworld.episodes.hardware import Hardware
from embodiedosworld.episodes.trial import Trial

import mujoco as mj


_SCENE = """
<mujoco model="paired-axial-depth">
  <option timestep=".001" gravity="0 0 0"/>
  <visual><map znear=".01" zfar="50"/></visual>
  <worldbody>
    <body name="base_link" pos=".1 .2 .05"><site size=".001" rgba="0 0 0 0"/></body>
    <geom name="blue_background" type="box" pos="0 0 -.01" size="1.9 1.2 .01"
          rgba=".02 .04 .8 1"/>
    <body name="moving_occluder" mocap="true" pos="-.55 0 1">
      <geom name="red_foreground" type="box" size=".2 .23 .04" rgba=".8 .025 .02 1"/>
    </body>
    <camera name="external" pos="0 0 3" fovy="48"/>
    <camera name="wrist" pos=".12 0 3" fovy="48"/>
  </worldbody>
</mujoco>
"""


class SmallCamera(Camera):
    width, height = 128, 96


@pytest.fixture
def rt_scene(monkeypatch):
    monkeypatch.setenv("EOW_RENDER_PROFILE", "realtime-rt")
    monkeypatch.setenv("EOW_RT_BACKEND", "ovrtx")
    monkeypatch.setenv("NVIDIA_OMNIVERSE_PRODUCT_TELEMETRY_DISABLED", "1")
    for legacy in ("EOW_RENDERER", "EOW_RENDER_QUALITY"):
        monkeypatch.delenv(legacy, raising=False)

    def reject_raster(*args, **kwargs):
        pytest.fail("strict realtime-rt attempted a raster renderer")

    monkeypatch.setattr(camera_module, "_classic", reject_raster)
    monkeypatch.setattr(camera_module, "_filament_error", reject_raster)
    model = mj.MjModel.from_xml_string(_SCENE)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    sim = SimpleNamespace(
        model=model, data=data, _renderer=None, camera_width=None, liquid=None,
        robot=SimpleNamespace(base="base_link"), arm=None, base=None, gripper=None, gnss=None,
        head=None, torso=None, devices={}, window=None,
    )
    sim.camera, sim.wrist = (SmallCamera(sim, name) for name in ("external", "wrist"))
    sim.cameras = {cam.name: cam for cam in (sim.camera, sim.wrist)}
    try:
        yield sim
    finally:
        if sim._renderer is not None:
            sim._renderer.close()


def _mcp_tools(sim, tick):
    tools = RobotTools.__new__(RobotTools)
    tools.sim, tools.tick, tools.pictures = sim, tick, {}
    tools.tools = catalog(sim)
    # Observe the frame before the MCP caller's scheduled tool-call advance.
    tools.advance = lambda _: None
    return tools


def _call_mcp_capture(tools, camera):
    return tools.answer("tools/call", {"name": "capture", "arguments": {"camera": camera}})


@pytest.fixture
def fake_rt(monkeypatch):
    from embodiedosworld.rendering import ovrtx_backend

    class FrameBackend:
        """CPU test double; proves dispatch, not GPU execution."""
        calls = []

        def __init__(self, model, data, width, height):
            self.shape = (height, width)

        def render_views(self, data, names):
            tick = round(data.time * 1000)
            self.calls.append((tuple(names), tick))
            return {name: self.frame(name, tick) for name in names}

        def render_rgbd(self, data, camera):
            return self.render_views(data, (camera,))[camera]

        def frame(self, name, tick):
            indicator = 20 if name == "wrist" else 10
            rgb = np.full((*self.shape, 3), indicator + tick, dtype=np.uint8)
            depth = np.full(self.shape, 1.25 + indicator / 10 + tick / 1000, dtype=np.float32)
            depth[0, 0] = np.inf
            return rgb, depth

        def render_profile(self):
            return {"test_source": "cpu_mock_not_hardware"}

        def close(self):
            pass

    monkeypatch.setattr(ovrtx_backend, "OvrTxRenderer", FrameBackend)
    return FrameBackend


def test_rt_unavailable_fails_for_sdk_and_mcp(rt_scene, monkeypatch):
    from embodiedosworld.rendering import ovrtx_backend

    def no_rt_device(*args, **kwargs):
        raise RuntimeError("no compatible GPU (fixture)")

    monkeypatch.setattr(ovrtx_backend, "OvrTxRenderer", no_rt_device)
    with pytest.raises(ValueError, match="ovrtx unavailable: no compatible GPU"):
        rt_scene.camera.capture()
    answer = _call_mcp_capture(_mcp_tools(rt_scene, 42), "external")
    assert answer["isError"]
    assert len(answer["content"]) == 1
    assert "no compatible GPU" in json.loads(answer["content"][0]["text"])
    assert rt_scene._renderer is None


def test_rt_rejects_liquid_instead_of_silently_omitting_it(rt_scene, fake_rt):
    rt_scene.liquid = object()
    with pytest.raises(ValueError, match="liquid"):
        rt_scene.camera.capture()
    assert fake_rt.calls == []


def test_model_facing_mcp_rt_capture_uses_one_paired_draw(rt_scene, fake_rt):
    rt_scene.data.time = 0.042
    tools = _mcp_tools(rt_scene, 42)
    answer = _call_mcp_capture(tools, "external")
    assert not answer.get("isError")
    meta, color, depth, _ = answer["content"]
    meta = json.loads(meta["text"])
    assert meta["frame_tick"] == 42 and meta["frame"] == "base"
    assert meta["missing_mm"] == 0
    images = [np.asarray(Image.open(io.BytesIO(base64.b64decode(x["data"])))) for x in (color, depth)]
    rgb, mm = images
    assert rgb[10, 10].tolist() == [52, 52, 52]
    assert mm[10, 10] == 2292 and mm[0, 0] == 0
    np.testing.assert_array_equal(meta["K"], rt_scene.camera.K)
    np.testing.assert_array_equal(meta["T_base_camera"], rt_scene.camera.T_base_camera)
    assert tools.depth_point("external", 42, 0, 0)["depth_m"] is None
    assert fake_rt.calls == [(("external",), 42)]
    profile = rt_scene.camera.render_profile()
    assert profile["rgb"] == profile["depth"] == profile["backend"] == "ovrtx"
    assert profile["test_source"] == "cpu_mock_not_hardware"
    rt_scene.data.time, tools.tick = 0.043, 43
    next_answer = _call_mcp_capture(tools, "external")
    assert not next_answer.get("isError")
    assert json.loads(next_answer["content"][0]["text"])["frame_tick"] == 43
    with pytest.raises(ValueError, match="newer picture"):
        tools.depth_point("external", 42, 10, 10)


def test_model_facing_grpc_rt_uses_one_same_tick_batch_for_two_views(rt_scene, fake_rt):
    hardware = Hardware.__new__(Hardware)
    hardware.sim, hardware.cameras = rt_scene, list(rt_scene.cameras.values())
    hardware.capture, hardware.pictures, hardware.extra, hardware._sweep = None, {}, {}, 0
    hardware.views = None
    hardware.hello = pb.Hello(profile=pb.RobotProfile(camera_ticks=10))
    shape = (SmallCamera.height, SmallCamera.width)
    for tick in (20, 30):
        rt_scene.data.time = tick / 1000
        frame = pb.SensorFrame.FromString(hardware.sensors(tick, ()).SerializeToString())
        assert frame.capture_tick == frame.delivery_tick == tick
        assert len(frame.images) == 2
        for image, indicator in zip(frame.images, (10, 20)):
            cam = rt_scene.cameras[image.calibration.name]
            assert image.valid
            rgb = np.frombuffer(image.rgb8, dtype=np.uint8).reshape(*shape, 3)
            depth = np.frombuffer(image.depth_f32_le, dtype="<f4").reshape(shape)
            assert rgb[1, 1].tolist() == [indicator + tick] * 3
            assert depth[1, 1] == pytest.approx(1.25 + indicator / 10 + tick / 1000)
            assert depth[0, 0] == 0
            np.testing.assert_array_equal(image.calibration.k, cam.K.ravel())
            transform = cam.T_world_camera if cam.name == "external" else cam.T_base_camera
            np.testing.assert_array_equal(image.calibration.transform, transform.ravel())
    assert fake_rt.calls == [(("external", "wrist"), 20), (("external", "wrist"), 30)]


def test_realtime_trial_warmup_never_starts_classic_capture(rt_scene, fake_rt):
    def reject_classic(*args, **kwargs):
        pytest.fail("realtime trial started a Classic camera pipeline with strict RTX selected")

    trial = Trial.__new__(Trial)
    trial.hw = SimpleNamespace(sim=rt_scene, cameras=list(rt_scene.cameras.values()), capture=None)
    trial.rec = SimpleNamespace(sample=lambda _: None, enter_context=reject_classic)
    trial.lockstep = False
    trial.warm_up()
    assert trial.hw.capture is None
    assert fake_rt.calls and all(tick == 0 for _, tick in fake_rt.calls)


@pytest.mark.parametrize("failure", ["nan_depth", "negative_depth", "bad_shape"])
def test_malformed_native_pair_is_not_published(rt_scene, fake_rt, monkeypatch, failure):
    old_frame = fake_rt.frame

    def broken_frame(self, name, tick):
        rgb, depth = old_frame(self, name, tick)
        if failure == "bad_shape":
            return rgb[:-1], depth
        depth[1, 1] = np.nan if failure == "nan_depth" else -1
        return rgb, depth

    monkeypatch.setattr(fake_rt, "frame", broken_frame)
    with pytest.raises(ValueError, match="Invalid"):
        rt_scene.camera.capture()


def _assert_surface(picture, x, expected_world_z, color_channel):
    # Project an off-axis interior point from the known slab rather than
    # looking at an AA silhouette. A raw Euclidean range fails this assay.
    camera_point = picture.T[:3, :3].T @ (np.array([x, 0, expected_world_z]) - picture.T[:3, 3])
    u, v = np.rint((picture.K @ camera_point)[:2] / camera_point[2]).astype(int)
    assert abs(u - picture.K[0, 2]) > 10
    pixels = picture.rgb[v - 2 : v + 3, u - 2 : u + 3].astype(int)
    wrong_channels = np.delete(pixels, color_channel, axis=-1)
    assert np.median(pixels[..., color_channel] - np.max(wrong_channels, axis=-1)) > 0
    np.testing.assert_allclose(picture.depth[v - 2 : v + 3, u - 2 : u + 3], camera_point[2], atol=.005)
    assert picture.point(u, v)[2] == pytest.approx(expected_world_z, abs=.005)


@pytest.mark.skipif(os.getenv("EOW_TEST_HARDWARE_RT") != "1", reason="requires explicit NVIDIA RTX qualification")
def test_physical_rt_same_sample_color_axial_depth_and_motion(rt_scene):
    cam = rt_scene.camera
    initial_time = rt_scene.data.time
    first = cam.capture()
    assert rt_scene.data.time == initial_time
    _assert_surface(first, -.55, 1.04, 0)
    _assert_surface(first, .55, 0, 2)
    profile = cam.render_profile()
    assert profile["profile"] == "realtime-rt"
    assert profile["backend"] == profile["rgb"] == profile["depth"] == "ovrtx"
    assert profile["hardware"] is True
    assert profile["api"] == "vulkan" and profile["mode"] == "RealTimePathTracing"
    for name in ("device", "cuda_uuid", "cuda_driver_api", "ovrtx_version", "ovstage_version"):
        assert profile[name], name
    print("Qualified renderer provenance:", json.dumps(profile, sort_keys=True))
    rt_scene.data.mocap_pos[0, 0] = .55
    mj.mj_step(rt_scene.model, rt_scene.data)
    mj.mj_forward(rt_scene.model, rt_scene.data)
    next_time = rt_scene.data.time
    second = cam.capture()
    assert rt_scene.data.time == next_time > initial_time
    _assert_surface(second, -.55, 0, 2)
    _assert_surface(second, .55, 1.04, 0)
    # The previous result is retained across a new SDK-mapped frame.
    _assert_surface(first, -.55, 1.04, 0)
    _assert_surface(first, .55, 0, 2)
    np.testing.assert_array_equal(first.K, second.K)
    np.testing.assert_array_equal(first.T, second.T)
