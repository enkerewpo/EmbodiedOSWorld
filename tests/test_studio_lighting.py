"""Geometry checks for the HDR-matched studio key, with an optional Vulkan A/B."""

import os
from types import SimpleNamespace

import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw
import pytest

from embodiedosworld.camera import Camera
from embodiedosworld.rendering.filament import Filament
from embodiedosworld.rendering.ibl import studio_key
from embodiedosworld.rendering.studio import STUDIO


def test_bundled_studio_key_fit():
    direction, color, bulb_radius = studio_key(STUDIO)
    assert np.linalg.norm(direction) == pytest.approx(1)
    assert direction == pytest.approx((-.6553, .4418, -.6127), abs=.002)
    assert color == pytest.approx((1., .9751, .9596), abs=.002)
    assert np.degrees(np.arctan(bulb_radius)) == pytest.approx(13.08, abs=.2)


def _capture(*, blocker=True, hdr_only=False):
    block = ('<geom name="target" type="box" pos="0 0 .09" '
             'size=".037 .053 .09" rgba=".14 .31 .54 1"/>') if blocker else ''
    model = mj.MjModel.from_xml_string(f"""
    <mujoco>
      <asset><material name="chrome" rgba=".79 .79 .79 1" metallic="1" roughness=".06"/></asset>
      <statistic extent="2" center="0 0 0"/>
      <worldbody>
        <camera name="external" pos="0 0 .78"/>
        <geom name="ground" type="box" pos="0 0 -.025" size=".6 .5 .025" rgba=".48 .48 .48 1"/>
        <geom name="mirror" type="sphere" pos=".23 -.02 .075" size=".073" material="chrome"/>
        {block}
      </worldbody>
    </mujoco>
    """)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    sim = SimpleNamespace(model=model, data=data, _renderer=None)
    camera = Camera(sim, "external")
    try:
        picture = camera.capture()
        if hdr_only:
            for light in sim._renderer.filament.lights[:-1]:
                light.set_active(False)
            picture = camera.capture()
        return picture.rgb, picture.depth, camera.K
    finally:
        if sim._renderer is not None:
            sim._renderer.close()


@pytest.mark.skipif(os.environ.get("EOW_RENDERER") != "filament",
                    reason="set EOW_RENDERER=filament to test the graphics device")
def test_studio_shadow_and_reflection_agree(monkeypatch, tmp_path):
    monkeypatch.setenv("EOW_RENDER_QUALITY", "realistic")
    light = Filament._light

    def legacy_lighting(renderer, model, data):
        # Change only the direct lighting rig for the A/B. Keep the realistic
        # color transform, sampling, ambient occlusion and depth on both sides.
        renderer.realistic = False
        try:
            return light(renderer, model, data)
        finally:
            renderer.realistic = True

    with monkeypatch.context() as legacy:
        legacy.setattr(Filament, "_light", legacy_lighting)
        old, old_depth, old_intrinsics = _capture()
    rgb, depth, intrinsics = _capture()
    clear, clear_depth, _ = _capture(blocker=False)
    reflection, reflect_depth, _ = _capture(blocker=False, hdr_only=True)
    np.testing.assert_array_equal(depth, old_depth)
    np.testing.assert_array_equal(intrinsics, old_intrinsics)

    # Preserve a visual A/B under pytest's selected temporary directory.
    h, w = depth.shape
    pair = Image.new("RGB", (2*w, h+28), "white")
    pair.paste(Image.fromarray(old), (0, 28))
    pair.paste(Image.fromarray(rgb), (w, 28))
    labels = ImageDraw.Draw(pair)
    labels.text((10, 8), "Previous realistic lighting", fill="black")
    labels.text((w+10, 8), "HDR-matched realistic lighting", fill="black")
    pair.save(tmp_path/"studio-lighting-ab.png")

    direction, _, _ = studio_key(STUDIO)
    expected = np.asarray(direction)
    yy, xx = np.indices(depth.shape)
    u = (xx-intrinsics[0, 2]) / intrinsics[0, 0]
    v = -(yy-intrinsics[1, 2]) / intrinsics[1, 1]
    x, y = .78*u, .78*v
    distance = np.hypot(x, y)
    # Subtract the blocker-free reference on the shared plane, far enough
    # from the box to distinguish the cast shadow from contact darkening.
    ring = (depth > .77) & (clear_depth > .77) & (distance > .062) & (distance < .19)
    luma = np.array([.2126, .7152, .0722])
    shadow = np.where(ring, np.maximum((clear @ luma)-(rgb @ luma)-4, 0), 0)
    shadow_xy = np.array([(shadow*x).sum(), (shadow*y).sum()])
    assert shadow.sum() > 1000
    shadow_cosine = shadow_xy @ expected[:2] / (np.linalg.norm(shadow_xy)*np.linalg.norm(expected[:2]))
    assert shadow_cosine > .96

    # Recover the incident direction of the bright probe reflection from
    # the chrome ball's position, measured depth and reflection law.
    vx, vy, vz = -u*reflect_depth, -v*reflect_depth, reflect_depth
    normal = np.stack((-vx-.23, -vy+.02, .78-vz-.075), axis=-1)
    view = np.stack((vx, vy, vz), axis=-1)
    normal /= np.maximum(np.linalg.norm(normal, axis=-1, keepdims=True), 1e-8)
    view /= np.linalg.norm(view, axis=-1, keepdims=True)
    incident = 2*(normal*view).sum(axis=-1, keepdims=True)*normal-view
    intensity = reflection @ luma
    sphere = (reflect_depth < .70) & (x > .12) & (x < .33) & (y > -.14) & (y < .10)
    highlights = sphere & (intensity > np.percentile(intensity[sphere], 97))
    estimate = (incident[highlights]*intensity[highlights, None]).sum(axis=0)
    assert (-estimate @ expected) / np.linalg.norm(estimate) > .90
