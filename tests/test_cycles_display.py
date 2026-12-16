"""The standalone Blender worker shares the linear HDR display pipeline."""
import ast
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import zlib

import numpy as np
from PIL import Image
import pytest

from embodiedosworld.rendering import display


@pytest.mark.parametrize("metering", [None, False, True])
def test_cycles_single_render_uses_shared_display(tmp_path, monkeypatch, metering):
    # Load only worker functions: importing its script would launch Blender.
    worker = Path(display.__file__).with_name("cycles_room.py")
    source = ast.parse(worker.read_text())
    functions = ast.Module(body=[node for node in source.body
                                if isinstance(node, ast.FunctionDef)
                                and node.name in ("render", "save_png")], type_ignores=[])
    rgba = np.array([[[.002, .003, .004, 1], [.01, .02, .03, 1]],
                     [[1., 2., 3., 1], [.1, .2, .3, 1]]], np.float32)
    settings = dict(metering=metering, exposure=.5, max_gain=8,
                    look="AgX - Medium High Contrast")
    if metering is None:
        settings.pop("metering")
    scene = SimpleNamespace(render=SimpleNamespace(image_settings=SimpleNamespace()))
    calls, removed = [], []
    def pixels(target):
        target[:] = rgba.ravel()

    image = SimpleNamespace(pixels=SimpleNamespace(foreach_get=pixels))

    def trace(**kwargs):
        calls.append(kwargs)
        if metering:
            assert scene.render.image_settings.file_format == "OPEN_EXR"
            assert scene.render.image_settings.color_depth == "32"
        else:
            assert not vars(scene.render.image_settings)
            assert scene.render.filepath == str(output)
        Path(scene.render.filepath).touch()

    def load(path, **kwargs):
        assert Path(path).exists()
        assert kwargs == {"check_existing": False}
        return image

    bpy = SimpleNamespace(ops=SimpleNamespace(render=SimpleNamespace(render=trace)),
                          data=SimpleNamespace(images=SimpleNamespace(load=load, remove=removed.append)))
    monkeypatch.setitem(sys.modules, "display", display)
    namespace = dict(scene=scene, bpy=bpy, np=np, cfg={"display": settings}, struct=struct, zlib=zlib)
    exec(compile(functions, str(worker), "exec"), namespace)
    output = tmp_path / "camera.png"
    namespace["render"](output, (2, 2))
    if metering:
        np.testing.assert_array_equal(np.asarray(Image.open(output)),
                                      display.display_rgb(rgba[::-1, :, :3], settings))
    assert calls == [{"write_still": True}]
    assert removed == ([image] if metering else [])
    assert not output.with_suffix(".exr").exists()
