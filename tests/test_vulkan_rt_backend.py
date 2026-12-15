"""CPU contract tests for a Vulkan RT backend whose hardware probe is explicit."""

import ctypes as ct
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from embodiedosworld.rendering import vulkan_backend as vk

import mujoco as mj


_XML = """
<mujoco>
  <statistic extent="3"/>
  <worldbody>
    <body name="moving" mocap="true">
      <geom type="box" size=".2 .3 .1" rgba=".8 .04 .02 1"/>
    </body>
    <camera name="left" pos="0 0 3"/>
    <camera name="right" pos=".4 0 3"/>
  </worldbody>
</mujoco>
"""


class _Fake:
    """Test double only; verify marshaling without a Vulkan device."""

    def __init__(self):
        self.transforms = []
        self.calls = []
        self.lights = []
        self.cast_shadows = []
        self.emissions = []
        self.closed = False
        self.fail = False

    def eow_vk_open(self, shader, meshes, count, w, h, ncam, index, info, _, capacity):
        assert (count, w, h, ncam, index) == (1, 8, 4, 2, -1)
        assert np.asarray(meshes[0].color).shape == (3,)
        assert meshes[0].vertex_count == 24 and meshes[0].triangle_count == 12
        assert ct.sizeof(vk._Mesh) == 104 and vk._Mesh.normals.offset == 48
        assert vk._Mesh.casts_shadow.offset == 80 and vk._Mesh.emission.offset == 84
        self.cast_shadows.append(meshes[0].casts_shadow)
        self.emissions.append(meshes[0].emission)
        assert vk._Mesh.uvs.offset == 56 and vk._Mesh.texture.offset == 64
        assert vk._Mesh.texture_width.offset == 72 and vk._Mesh.texture_height.offset == 76
        assert np.ctypeslib.as_array(meshes[0].uvs, (24, 2)).shape == (24, 2)
        assert not meshes[0].texture and meshes[0].texture_width == meshes[0].texture_height == 0
        normals = np.ctypeslib.as_array(meshes[0].normals, (24, 3))
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1)
        native = ct.cast(info, ct.POINTER(vk._Info)).contents
        native.device, native.driver = b"unit-test adapter", b"mock"
        native.vendor_id, native.physical_index = 0x1002, 3
        native.api_version = (1 << 22) | (3 << 12) | 7
        return 123

    def eow_vk_render(self, handle, change, cameras, count, lights, light_count, out, error, capacity):
        assert handle == 123
        self.transforms.append(None if change is None else np.ctypeslib.as_array(change, (16,)).copy())
        assert list(cameras[0].forward) == [0, 0, -1, 0]
        assert cameras[0].clip[3] == 1.
        self.calls.append((list(cameras[0].eye), count))
        self.lights.append(np.ctypeslib.as_array(lights, (light_count*16,)).copy())
        if self.fail:
            error.value = b"device lost in test"
            return -1
        pixels = np.ctypeslib.as_array(out, (count*4*8*2,)).reshape(count, 4, 8, 2)
        pixels[..., 0] = np.array([0x81010100,0x81020080],np.uint32)[:count,None,None]
        pixels[..., 1] = np.float32(2.5).view(np.uint32)
        pixels[:, 0, 0, 1] = 0
        return 0

    def eow_vk_close(self, handle):
        assert handle == 123
        self.closed = True


def test_vulkan_texture_uv_marshaling_retains_shared_image(tmp_path, monkeypatch):
    from dataclasses import replace

    model = mj.MjModel.from_xml_string(_XML)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    scene = vk.RigidScene(model, data)
    texture = np.array([[[20, 40, 60, 255], [250, 200, 150, 255]]], dtype=np.uint8)
    roughness = np.array([[[60, 60, 60, 255]]], dtype=np.uint8)
    mesh = replace(scene.meshes[0], texture=texture, roughness_texture=roughness)
    scene.meshes = (mesh, mesh)

    class Textured(_Fake):
        def eow_vk_open(self, shader, meshes, count, *args):
            assert count == 2
            for native in meshes:
                assert (native.roughness_width, native.roughness_height) == (1, 1)
                np.testing.assert_array_equal(np.ctypeslib.as_array(native.roughness_texture, (4,)), roughness.ravel())
                assert (native.texture_width, native.texture_height) == (2, 1)
                texels = np.ctypeslib.as_array(native.texture, (8,))
                assert texels.ctypes.data == texture.ctypes.data
                np.testing.assert_array_equal(texels, texture.ravel())
                np.testing.assert_array_equal(np.ctypeslib.as_array(native.uvs, mesh.uv.shape), mesh.uv)
            return 123

    spv = tmp_path / "ray_query.spv"
    spv.write_bytes(b"mock")
    fake = Textured()
    monkeypatch.setattr(vk, "_load_native", lambda: (fake, spv, "mock-native"))
    monkeypatch.setattr(vk, "RigidScene", lambda *args: scene)
    for key in ("EOW_VULKAN_RT_DEVICE", "RADV_EXPERIMENTAL", "RADV_PERFTEST"):
        monkeypatch.delenv(key, raising=False)
    renderer = vk.VulkanRenderer(model, data, 8, 4)
    renderer.close()
    assert fake.closed


def test_hardware_vulkan_adapter_uses_one_shared_pose_for_views(tmp_path, monkeypatch):
    spv = tmp_path / "ray_query.spv"
    spv.write_bytes(b"dummy shader for ctypes marshaling only")
    fake = _Fake()
    monkeypatch.setattr(vk, "_load_native", lambda: (fake, spv, "mock-native"))
    for key in ("EOW_VULKAN_RT_DEVICE", "RADV_EXPERIMENTAL", "RADV_PERFTEST"):
        monkeypatch.delenv(key, raising=False)
    model = mj.MjModel.from_xml_string(_XML)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    renderer = vk.VulkanRenderer(model, data, 8, 4)
    try:
        with pytest.raises(RuntimeError, match="before requesting"):
            renderer.render_profile()
        first = renderer.render_views(data, ("left", "right"))
        np.testing.assert_array_equal(first["left"][0][1, 1], [183, 136, 100])
        np.testing.assert_array_equal(first["right"][0][1, 1], [143, 175, 105])
        assert first["right"][1][1, 1] == 2.5 and first["left"][1][0, 0] == 0
        assert fake.calls == [([0, 0, 3, 0], 2)]
        np.testing.assert_array_equal(fake.transforms[0], np.eye(4).ravel())
        renderer.render_rgbd(data, "right")
        assert fake.transforms[1] is None
        data.mocap_pos[0] = [1, 2, 3]
        mj.mj_forward(model, data)
        renderer.render_rgbd(data, "left")
        np.testing.assert_array_equal(fake.transforms[2][[3, 7, 11]], [1, 2, 3])
        info = renderer.render_profile()
        assert info["backend"] == "vulkan-rt" and info["vulkan_api"] == "1.3.7"
        assert info["material_mode"] == "opaque-pbr-color-texture"
        assert len(info["shader_spirv_sha256"]) == 64
        assert info["lighting"] == "shared-cycles-radiometry-v6"
        assert info["samples_per_pixel"] == 64 and info["depth_samples_per_pixel"] == 1
        assert info["max_bounces"] == 4 and info["temporal_history"] is False
        assert info["backend_abi"] == 8
        assert info["color_filter"] == "demodulated-atrous-5-depth-normal-variance-fxaa-2x2"
        json.dumps(info, allow_nan=False)
        fake.fail = True
        with pytest.raises(RuntimeError, match="device lost in test"):
            renderer.render_rgbd(data, "left")
        np.testing.assert_array_equal(first["left"][0][1, 1], [183, 136, 100])
    finally:
        renderer.close()
        renderer.close()
    assert fake.closed


def test_vulkan_shadow_mask_keeps_primary_hits(tmp_path, monkeypatch):
    from dataclasses import replace

    spv = tmp_path/"mock.spv"
    spv.write_bytes(b"mock")
    fake = _Fake()
    monkeypatch.setattr(vk, "_load_native", lambda: (fake, spv, "mock"))
    model = mj.MjModel.from_xml_string(_XML)
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    scene = vk.RigidScene(model, data)
    scene.meshes = tuple(replace(mesh, casts_shadow=False, emission=.065) for mesh in scene.meshes)
    monkeypatch.setattr(vk, "RigidScene", lambda *args: scene)
    renderer = vk.VulkanRenderer(model, data, 8, 4)
    renderer.close()
    assert fake.cast_shadows == [0]
    assert fake.emissions == pytest.approx([.065])
    root = Path(vk.__file__).with_name("vulkan_rt")
    shader = (root/"ray_query.comp").read_text()
    trace = shader[shader.index("bool trace("):shader.index("bool occluded(")]
    blocked = shader[shader.index("bool occluded("):shader.index("vec3 direct(")]
    assert "0xff, origin" in trace
    assert "2u, point" in blocked
    host = (root/"backend.cpp").read_text()
    assert "entry.mask = 1u |" in host
    assert "float(m.casts_shadow != 0)" in host


def test_vulkan_rejects_stale_native_abi_before_binding_render(tmp_path, monkeypatch):
    library = tmp_path / "old.so"
    shader = tmp_path / "old.spv"
    monkeypatch.setattr(vk, "_paths", lambda: (library, shader))
    monkeypatch.setattr(vk.ct, "CDLL", lambda _: SimpleNamespace(eow_vk_abi=lambda: 7))
    with pytest.raises(RuntimeError, match="ABI mismatch"):
        vk._load_native()


def test_vulkan_uploads_light_changes_without_geometry_refit(tmp_path, monkeypatch):
    spv = tmp_path / "ray_query.spv"
    spv.write_bytes(b"mock")
    fake = _Fake()
    monkeypatch.setattr(vk, "_load_native", lambda: (fake, spv, "mock-native"))
    for key in ("EOW_VULKAN_RT_DEVICE", "RADV_EXPERIMENTAL", "RADV_PERFTEST"):
        monkeypatch.delenv(key, raising=False)
    model = mj.MjModel.from_xml_string(_XML.replace('<camera name="left"',
        '<light pos="1 2 3" cutoff="180"/><camera name="left"'))
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    renderer = vk.VulkanRenderer(model, data, 8, 4)
    try:
        light = np.zeros((1, 4, 4), dtype=np.float32)
        light[0, 0, 0] = 1
        monkeypatch.setattr(renderer._scene, "lights", lambda _: light)
        renderer.render_rgbd(data, "left")
        light[0, 0, 0] = 4
        renderer.render_rgbd(data, "left")
        light = np.zeros((0, 4, 4), dtype=np.float32)
        renderer.render_rgbd(data, "left")
    finally:
        renderer.close()
    assert fake.transforms[1:] == [None, None]
    assert [frame.size for frame in fake.lights] == [16, 16, 0]
    assert fake.lights[0][0] == 1 and fake.lights[1][0] == 4


def test_unbuilt_vulkan_is_unavailable_not_software(tmp_path, monkeypatch):
    monkeypatch.setattr(vk.sys, "platform", "linux")
    monkeypatch.setenv("EOW_VULKAN_RT_LIBRARY", str(tmp_path / "missing.so"))
    result = vk.probe()
    assert result["available"] is False
    assert result["backend"] == "vulkan-rt"
    assert "missing" in result["reason"]


@pytest.mark.parametrize("key", ("RADV_EXPERIMENTAL", "RADV_PERFTEST"))
def test_vulkan_rejects_explicit_software_ray_emulation(monkeypatch, key):
    monkeypatch.setenv(key, "sam,emulate_rt")
    monkeypatch.setattr(vk, "_load_native", lambda: pytest.fail("emulated driver must not be loaded"))
    result = vk.probe()
    assert not result["available"]
    assert "emulate_rt" in result["reason"]


def test_compiler_emits_real_vulkan_ray_query(tmp_path):
    compiler = shutil.which("glslangValidator") or shutil.which("glslang")
    validator = shutil.which("spirv-val")
    disassembler = shutil.which("spirv-dis")
    if not (compiler and validator and disassembler):
        pytest.skip("Vulkan shader compiler/SPIR-V tools are optional")
    shader = Path(vk.__file__).with_name("vulkan_rt") / "ray_query.comp"
    spv = tmp_path / "ray_query.spv"
    subprocess.run([compiler, "--target-env", "vulkan1.2", "-V", "-S", "comp", str(shader), "-o", str(spv)],
                   check=True, capture_output=True)
    subprocess.run([validator, "--target-env", "vulkan1.2", str(spv)], check=True, capture_output=True)
    instructions = subprocess.check_output([disassembler, str(spv)], text=True)
    assert "OpCapability RayQueryKHR" in instructions
    assert "OpRayQueryInitializeKHR" in instructions
