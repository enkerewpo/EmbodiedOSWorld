"""Keep RGB-D observation bytes unchanged when the classic passes share a scene."""
import os
from types import SimpleNamespace

import mujoco
import numpy as np
import pytest

from embodiedosworld import camera
from embodiedosworld.camera import Camera


class Liquid:
    def __init__(self):
        self.meshes = 0

    def mesh(self):
        self.meshes += 1
        return (np.array([[-.4, -.3, .5], [.4, -.3, .5], [0, .4, .5]]),
                np.tile([0, 0, 1], (3, 1)), np.array([[0, 1, 2]]))


class Classic:
    """Count the scene builds and readbacks consumed by the Python camera path."""

    def __init__(self):
        self.scenes = self.draws = 0
        self.depth_reads = 0
        self.changed = False

    def update_scene(self, data, camera):
        self.scenes += 1

    def render(self):
        self.draws += 1
        if self.depth:
            self.depth_reads += 1
            return np.full((48, 64), .75 if self.changed and self.depth_reads % 2 == 0 else 1., np.float32)
        return np.full((48, 64, 3), 128, np.uint8)

    def enable_depth_rendering(self):
        self.depth = True

    def disable_depth_rendering(self):
        self.depth = False


def _scene(monkeypatch, liquid, modeled):
    monkeypatch.setenv("EOW_RENDERER", "classic")
    monkeypatch.setattr("embodiedosworld.rendering.studio.modeled", lambda _: modeled)
    model = mujoco.MjModel.from_xml_string("""
        <mujoco><worldbody>
          <geom type="plane" size="2 2 .01" rgba=".1 .6 .3 1"/>
          <geom type="sphere" size=".1" pos=".3 0 .2" rgba=".2 .3 .8 1"/>
          <camera name="view" pos="0 0 1"/>
          <camera name="side" pos=".2 0 1"/>
        </worldbody></mujoco>
    """)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    return SimpleNamespace(model=model, data=data, camera_width=64,
                           liquid=Liquid() if liquid else None, _renderer=None)


@pytest.mark.parametrize("liquid,modeled,changed,rasters", [
    (False, False, False, 0),
    (True, False, False, 1),
    (True, True, False, 1),
    (True, True, True, 2),
])
def test_classic_rgbd_reuses_only_matching_liquid_depth(monkeypatch, liquid, modeled, changed, rasters):
    sim = _scene(monkeypatch, liquid, modeled)
    classic = Classic()
    classic.changed = changed
    monkeypatch.setattr(camera, "_classic", lambda *_: classic)
    monkeypatch.setattr(camera, "_classic_info", lambda: {})
    water = camera._water_surface
    calls = []

    def raster(*args, **kwargs):
        calls.append(args[0])
        return water(*args, **kwargs)

    monkeypatch.setattr(camera, "_water_surface", raster)
    cam = Camera(sim, "view")
    old_rgb, old_depth = cam.render(), cam.render(depth=True)
    classic.scenes = classic.draws = classic.depth_reads = 0
    calls.clear()

    rgb, depth = cam.render_rgbd()
    assert classic.scenes == 2 and classic.draws == (3 if liquid else 2)
    assert len(calls) == rasters
    if liquid:
        assert (rgb != 128).any()  # ensure this exercises a visible water composite
    assert rgb.shape == old_rgb.shape == (48, 64, 3)
    assert depth.shape == old_depth.shape == (48, 64)
    assert rgb.dtype == old_rgb.dtype == np.uint8
    assert depth.dtype == old_depth.dtype == np.float32
    assert rgb.tobytes() == old_rgb.tobytes()
    assert depth.tobytes() == old_depth.tobytes()


@pytest.mark.skipif(os.getenv("MUJOCO_GL") not in ("egl", "osmesa"),
                    reason="requires explicitly configured headless EGL or OSMesa")
@pytest.mark.parametrize("liquid,modeled", [(False, False), (True, False), (True, True)])
def test_headless_renderer_rgbd_matches_bytes(monkeypatch, liquid, modeled):
    sim = _scene(monkeypatch, liquid, modeled)
    cams = [Camera(sim, name) for name in ["view", "side"]]
    try:
        for cam in cams * 2:
            rgb, depth = cam.render(), cam.render(depth=True)
            pair = cam.capture()
            assert pair.rgb.tobytes() == rgb.tobytes()
            assert pair.depth.tobytes() == depth.tobytes()
        assert cams[0].render().tobytes() != cams[1].render().tobytes()
    finally:
        if sim._renderer is not None:
            sim._renderer.close()
