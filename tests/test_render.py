"""Render integration tests, including a live classic depth reference."""
from contextlib import closing
import gzip
import json
import os
import sys
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.camera import Camera, _classic
from embodiedosworld.rendering.export import Exporter


def _scene(support="table"):
    model = mj.MjModel.from_xml_string(f"""
    <mujoco>
      <visual><quality offsamples="0"/></visual>
      <worldbody>
        <geom name="{support}" type="box" size=".5 .5 .025" rgba=".5 .5 .5 1"/>
        <camera name="external" pos="0 0 .65"/>
        <camera name="kitchen" pos=".15 .15 .8"/>
        <body pos=".1 .1 .1">
          <freejoint/>
          <geom type="sphere" size=".057" rgba="1 .1 .01 1"/>
          <camera name="wrist" pos="0 0 .65"/>
        </body>
      </worldbody>
    </mujoco>
    """)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return SimpleNamespace(model=model, data=data, _renderer=None)


def test_classic_depth_parity():
    sim = _scene()
    cameras = [Camera(sim, name) for name in ("external", "wrist", "kitchen")]
    qpos = sim.data.qpos.copy()
    reference = {}
    with closing(_classic(sim.model)) as classic:
        classic.enable_depth_rendering()
        for cam in cameras:
            classic.update_scene(sim.data, camera=cam.name)
            reference[cam.name] = classic.render().copy()
    try:
        images = []
        for cam in cameras:
            rgb, depth = cam.render(), cam.render(depth=True)
            assert rgb.dtype == np.uint8 and rgb.shape == (480, 640, 3)
            assert np.ptp(rgb) > 0 and depth.dtype == np.float32
            np.testing.assert_array_equal(depth, reference[cam.name])
            profile = cam.render_profile()
            assert (profile["width"], profile["height"], profile["depth"]) == (640, 480, "classic")
            assert "classic_context" in profile and "classic_device" in profile
            if sim._renderer.filament is not None:
                assert profile["rgb"] == "filament"
                assert profile["quality"] == os.getenv("EOW_RENDER_QUALITY", "quality")
                assert profile["msaa"] == (1 if profile["quality"] == "fast" else 4)
            else:
                assert profile["rgb"] == "classic"
            json.dumps(profile)
            images.append(rgb)
        assert not np.shares_memory(images[0], images[-1])
        if os.environ.get("EOW_RENDERER") == "filament":
            assert sim._renderer.filament is not None
        np.testing.assert_array_equal(sim.data.qpos, qpos)
    finally:
        if sim._renderer:
            sim._renderer.close()


def test_auto_fallback(monkeypatch, caplog):
    from embodiedosworld import camera

    sim = _scene()
    monkeypatch.setenv("EOW_RENDERER", "auto")
    monkeypatch.delenv("EOW_RENDER_QUALITY", raising=False)
    monkeypatch.setattr(camera, "_filament_error", lambda: "no device")
    cam = Camera(sim, "external")
    with pytest.raises(RuntimeError, match="Render a frame"):
        cam.render_profile()
    with closing(camera._Renderer(sim.model, sim.data)) as renderer:
        sim._renderer = renderer
        assert renderer.filament is None
        monkeypatch.setenv("EOW_RENDERER", "filament")
        assert cam.render_profile() == dict(requested="auto", classic_only=False, rgb="classic",
                                            width=640, height=480, depth="classic")
    assert "no device" in caplog.text and "classic" in caplog.text
    monkeypatch.setenv("EOW_RENDERER", "filament")
    with pytest.raises(RuntimeError, match="no device"):
        camera._Renderer(sim.model, sim.data)


def test_quality_render_options_use_native_mujoco_settings():
    from mujoco import mjrf
    from embodiedosworld.rendering.filament import _options

    quality = mjrf.RenderOpts()
    mjrf.model_render_opts(quality, _options(False, exposure=.05))
    assert quality.color_grading.tone_mapper == mjrf.ToneMapper.TONE_MAPPER_FILMIC
    assert quality.color_grading.exposure == pytest.approx(.05)
    assert quality.color_grading.output_color_space == mjrf.ColorSpace.COLORSPACE_SRGB
    assert quality.shadow.type == mjrf.ShadowType.SHADOW_TYPE_SOFT
    ao = quality.ambient_occlusion
    assert ao.type == mjrf.AmbientOcclusionType.AMBIENT_OCCLUSION_TYPE_GROUND_TRUTH
    assert not ao.bent_normals and ao.radius == pytest.approx(.14)
    assert quality.dithering.type == mjrf.DitheringType.DITHERING_TYPE_NONE
    assert not quality.antialiasing.tsaa_enable and quality.antialiasing.fxaa_enable
    assert not quality.bloom.enable and not quality.depth_of_field.enable


def test_realistic_sensor_profile_cannot_silently_fall_back(monkeypatch):
    from embodiedosworld import camera

    sim = _scene()
    monkeypatch.setenv("EOW_RENDER_QUALITY", "realistic")
    for mode in ("auto", "classic"):
        monkeypatch.setenv("EOW_RENDERER", mode)
        with pytest.raises(ValueError, match="Realistic RGB requires EOW_RENDERER=filament"):
            camera._Renderer(sim.model, sim.data)
    monkeypatch.setenv("EOW_RENDERER", "filament")
    with pytest.raises(ValueError, match="camera_width override"):
        camera._Renderer(sim.model, sim.data, classic=True)
    monkeypatch.setattr(camera, "_filament_error", lambda: "no device")
    with pytest.raises(RuntimeError, match="no device"):
        camera._Renderer(sim.model, sim.data)


@pytest.mark.skipif(os.environ.get("EOW_RENDERER") != "filament",
                    reason="set EOW_RENDERER=filament to test the device")
def test_realistic_sensor_rgbd_alignment(monkeypatch):
    # An opaque red sphere moves over neutral ground, with known axial depth.
    from embodiedosworld import camera

    sim = _scene(support="neutral")
    cam = Camera(sim, "external")
    monkeypatch.setenv("EOW_RENDER_QUALITY", "realistic")
    try:
        with closing(_classic(sim.model)) as classic:
            classic.enable_depth_rendering()
            prior = None
            for x in (.10, .20):
                sim.data.qpos[0] = x
                mj.mj_forward(sim.model, sim.data)
                pose, clock = sim.data.qpos.copy(), sim.data.time
                picture = cam.capture()
                profile = cam.render_profile()
                assert (profile["rgb"], profile["quality"], profile["msaa"], profile["scale"]) == (
                    "filament", "realistic", 4, 1)
                assert profile["api"] == camera.BACKEND and profile["filament_device"]
                classic.update_scene(sim.data, camera=cam.name)
                np.testing.assert_array_equal(picture.depth, classic.render())
                assert picture.rgb.shape == (480, 640, 3) and picture.rgb.dtype == np.uint8
                r, g, b = picture.rgb.transpose(2, 0, 1).astype(np.float32)
                red = (r > 35) & (r > 1.7*g) & (r > 1.7*b)
                sphere = picture.depth < .54
                assert (red & sphere).sum() / (red | sphere).sum() > .85
                # RGB may differ slightly by driver; fixed render state must not
                # produce a large camera-history effect between repeated frames.
                diff = np.abs(picture.rgb.astype(np.int16) - cam.render())
                assert (diff <= 2).mean() > .999
                center = np.nonzero(red)[1].mean()
                if prior is not None:
                    assert center - prior > 80
                prior = center
                np.testing.assert_array_equal(sim.data.qpos, pose)
                assert sim.data.time == clock
    finally:
        if sim._renderer:
            sim._renderer.close()


def test_sparse_water_and_wrist(tmp_path):
    sim = _scene()
    points, faces = np.eye(3), np.array([[0, 1, 2]])
    liquid = SimpleNamespace(mesh=lambda: (points.copy(), None, faces))
    with closing(Exporter(sim.model, tmp_path)) as export:
        export.record(sim.data, 0, liquid=liquid)
        sim.data.qpos[0] += .125
        export.record(sim.data, 40)
        points *= 2
        export.record(sim.data, 80, liquid=liquid)
    with gzip.open(tmp_path/"poses.jsonl.gz", "rt", encoding="utf-8") as f:
        start, middle, end = map(json.loads, f)
    assert middle["wrist"][0] == pytest.approx(start["wrist"][0] + .125)
    assert end["tick"] == 80
    assert sorted(p.stem for p in (tmp_path/"liquid").iterdir()) == ["000000000", "000000080"]
    with np.load(tmp_path/"liquid/000000080.npz") as water:
        np.testing.assert_array_equal(water["vertices"], points)
        np.testing.assert_array_equal(water["faces"], faces)
    doc = json.loads((tmp_path/"scene.gltf").read_text(encoding="utf-8"))
    wood = doc["materials"][0]
    assert "normalTexture" in wood
    assert "metallicRoughnessTexture" in wood["pbrMetallicRoughness"]


def test_classic_water_respects_occlusion():
    from embodiedosworld.camera import _water_rgb

    camera = SimpleNamespace(xpos=np.zeros(3), xmat=np.eye(3))
    rgb = np.zeros((80, 100, 3), dtype=np.uint8)
    depth = np.ones((80, 100), dtype=np.float32)
    depth[:, :50] = .2
    reference = depth.copy()
    vertices = np.array([[-.3, -.3, -.5], [.3, -.3, -.5], [0, .3, -.5]])
    normals = np.tile([0., 0., 1.], (3, 1))
    _water_rgb(rgb, depth, camera, 90, (vertices, normals, np.array([[0, 1, 2]])))
    assert not rgb[:, :50].any()
    assert rgb[40, 52, 2] > rgb[40, 52, 1] > rgb[40, 52, 0]
    np.testing.assert_array_equal(depth, reference)


def test_textured_glass_transmission(tmp_path):
    model = mj.MjModel.from_xml_string("""
    <mujoco>
      <asset>
        <texture name="check" type="2d" builtin="checker" width="8" height="8"/>
        <material name="glass_body" rgba=".6 .9 1 .3" texture="check"/>
        <mesh name="tetra" vertex="0 0 0  1 0 0  0 1 0  0 0 1"
              face="0 2 1  0 1 3  0 3 2  1 2 3" texcoord="0 0  1 0  0 1  1 1"/>
      </asset>
      <worldbody>
        <body name="glass">
          <geom type="mesh" mesh="tetra" material="glass_body"/>
        </body>
      </worldbody>
    </mujoco>
    """)
    with closing(Exporter(model, tmp_path)) as export:
        export.record(mj.MjData(model), 0)
    doc = json.loads((tmp_path/"scene.gltf").read_text(encoding="utf-8"))
    assert "KHR_materials_transmission" in doc["materials"][0]["extensions"]
    attributes = doc["meshes"][0]["primitives"][0]["attributes"]
    assert doc["accessors"][attributes["TEXCOORD_0"]]["count"] == doc["accessors"][attributes["POSITION"]]["count"]


def test_realtime_snapshot_matches_synchronous_rgbd(monkeypatch):
    from embodiedosworld.episodes import realtime
    from embodiedosworld.connect import world_pb2 as pb

    monkeypatch.setenv("EOW_RENDERER", "classic")
    sim = _scene()
    sim.camera, sim.wrist = (Camera(sim, name) for name in ("external", "wrist"))
    try:
        reference = {c.name: (c.render(), c.render(depth=True)) for c in (sim.camera, sim.wrist)}
        with realtime.Capture(sim, (sim.camera, sim.wrist)) as capture:
            capture.start(sim.data, reference)
            # Advancing physics before readback must not change the captured scene.
            sim.data.qpos[0] += .1
            mj.mj_forward(sim.model, sim.data)
            frame = pb.SensorFrame()
            for name in reference:
                frame.images.add(valid=True, calibration=pb.Calibration(name=name))
            capture.finish(frame)
            for image in frame.images:
                rgb, depth = reference[image.calibration.name]
                assert image.rgb8 == rgb.tobytes()
                assert image.depth_f32_le == depth.astype("<f4", copy=False).tobytes()
    finally:
        sim._renderer.close()



def test_wrist_camera_sees_its_own_fingers_outdoors(monkeypatch):
    from embodiedosworld.simulation import Simulation

    monkeypatch.setenv("EOW_RENDERER", "classic")
    scene = {"schema": "scene.v1", "ground": "paving", "blocks": []}
    with Simulation("tiago", scene=scene) as sim:
        assert .02 < Camera(sim, "wrist").render(depth=True).min() < .2


@pytest.mark.skipif(sys.platform != "darwin", reason="only a Mac draws with the help of the main thread")
def test_drawing_beside_a_waiting_main_thread_does_not_hang(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from embodiedosworld import camera

    monkeypatch.setenv("EOW_RENDERER", "auto")
    sim = _scene()
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(camera._Renderer, sim.model, sim.data)
        assert job.result(timeout=20).filament is None


def test_large_streets_fit_the_classic_renderer(monkeypatch):
    from embodiedosworld import camera

    asked = {}
    monkeypatch.setattr(camera.mj, "Renderer", lambda model, **options: asked.update(options))
    camera._classic(SimpleNamespace(ngeom=17000))
    assert asked["max_geom"] > 17000


def test_depth_leaves_out_only_what_the_camera_cannot_see():
    from embodiedosworld.simulation import Simulation

    with Simulation("tiago", kitchen="modeled") as sim:
        sim.step(50)
        groups = sim.model.geom_group.copy()
        whole = _classic(sim.model)
        whole.enable_depth_rendering()
        for name in ("external", "head_camera"):
            depth = sim.cameras["head"].render(depth=True) if name == "head_camera" else sim.camera.render(depth=True)
            whole.update_scene(sim.data, camera=name)
            assert sim._renderer.classic.scene.ngeom < whole.scene.ngeom
            np.testing.assert_array_equal(depth, whole.render())
            np.testing.assert_array_equal(sim.model.geom_group, groups)
        whole.close()
