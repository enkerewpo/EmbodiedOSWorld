"""Offline asset delivery, first-use baking and RGB-only optical effects."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from embodiedosworld import _lightmap
from embodiedosworld._optics import Optics
from embodiedosworld._studio_scene import Part
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import fetch_render
finally:
    sys.path.pop(0)


def test_verified_fetch_and_cache_repair(tmp_path, monkeypatch):
    payload = b"verified"
    path = tmp_path/"test.hdr"
    monkeypatch.setattr(fetch_render, "ROOT", tmp_path)
    monkeypatch.setattr(fetch_render, "FILES", {
        path.name: ("https://example.org/", len(payload), sha256(payload).hexdigest())})
    path.write_bytes(b"corrupt!")
    monkeypatch.setattr(fetch_render, "urlopen", lambda *a, **kw: BytesIO(b"invalid!"))
    with pytest.raises(ValueError, match="SHA-256"):
        fetch_render.fetch()
    assert path.read_bytes() == b"corrupt!"
    monkeypatch.setattr(fetch_render, "urlopen", lambda *a, **kw: BytesIO(payload))
    fetch_render.fetch()
    assert path.read_bytes() == payload
    monkeypatch.setattr(fetch_render, "urlopen", lambda *a, **kw: pytest.fail("cache miss"))
    fetch_render.fetch()


def test_first_draw_and_missing_bake(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("EOW_LIGHT_CACHE", str(tmp_path))
    monkeypatch.setenv("EOW_AUTO_BAKE", "0")
    args = ([], {}, None)
    cache = _lightmap.cache_path(*args)
    assert cache != _lightmap.cache_path(*args, samples=1)
    assert _lightmap.resolve(*args, 0) is None
    assert "real-time lighting" in caplog.text
    monkeypatch.setenv("EOW_AUTO_BAKE", "1")
    monkeypatch.setenv("EOW_BLENDER_PYTHON", "python")

    def bake(*args):
        assert args[-1] == cache
        cache.mkdir()
        (cache/"light.npz").touch()
        (cache/"probe.hdr").touch()

    monkeypatch.setattr(_lightmap, "generate", bake)
    assert _lightmap.resolve(*args, 0) == cache
    assert _lightmap.resolve(*args, 0) == cache  # A second bake would fail mkdir.


def _plane(name, z):
    vertices = np.array([[-.1, -.1, z], [.1, -.1, z], [0, .1, z]])
    normals = np.tile([.8, 0, .6], (3, 1))
    mesh = vertices, normals, np.zeros((3, 2)), np.array([[0, 1, 2]])
    return Part(name, mesh, (1.,)*4, .5)


def _render(optics, rgb, surface=None, eye=0.):
    data = SimpleNamespace(cam_xpos=np.array([[eye, 0., 0.]]), cam_xmat=np.eye(3).reshape(1, 9),
                           geom_xpos=np.empty((0, 3)), geom_xmat=np.empty((0, 9)))
    future = optics.prepare(rgb, data, 0, .01, 50., surface)
    assert future is not None
    return optics.resolve(rgb, future)


@pytest.mark.parametrize("liquid", [True, False])
@pytest.mark.parametrize("scale", [1, 2])
def test_refraction_visibility_and_empty_frame(liquid, scale):
    glass = _plane("glass/test", -.2)
    p, n, _, f = glass.mesh
    water = (p, n, f) if liquid else None
    parts = [] if liquid else [glass]
    background = np.broadcast_to(np.arange(80, dtype="uint8")[None, :, None]*3, (60, 80, 3))
    rgb = background.repeat(scale, axis=0).repeat(scale, axis=1)
    optics = Optics(parts or [_plane("background", -1)], 0., None, scale)
    result = _render(optics, rgb, water)
    assert result[30, 40, 0] < background[30, 40, 0]
    np.testing.assert_array_equal(result[0, 0], background[0, 0])
    covered = Optics(parts+[_plane("foreground", -.1)], 0., None, scale)
    np.testing.assert_array_equal(_render(covered, rgb, water), background)
    if liquid:
        np.testing.assert_array_equal(_render(optics, rgb), background)


def test_box_projection_uses_surface_position():
    # Two parallel center rays strike the same plane at different points.
    # An infinite environment lookup would give both rays the same color.
    panel = _plane("fridge panel", -.2)
    panel.mesh[1][:] = [0., 0., 1.]
    optics = Optics([panel], -1., None)
    optics.probe = np.zeros((2, 128, 256, 3), dtype="uint8")
    optics.probe[:, :, :, 0] = np.arange(256, dtype="uint8")
    frame = np.zeros((122, 162, 3), dtype="uint8")
    colors = [_render(optics, frame, eye=x)[30, 40, 0] for x in (-.04, .04)]
    assert 0 < colors[0] < colors[1]
