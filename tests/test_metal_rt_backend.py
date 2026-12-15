"""CPU contract checks for the portable Metal ABI, not hardware acceptance."""

from ctypes import sizeof
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.rendering import metal_rt_backend as metal
from embodiedosworld.rendering.portable_rt_scene import Mesh, RigidScene


def test_spatial_filter_math_matches_vulkan_and_cannot_write_depth():
    metal_source = (metal._SOURCES / "trace.metal").read_text()
    vulkan_source = (metal._SOURCES.parent / "vulkan_rt" / "ray_query.comp").read_text()

    def math(source, native):
        source = source[source.index("float luminance("):]
        if not native:
            source = source[:source.index("void main()")]
        helpers, body = source.split("    uint pixel = offset", 1)
        helpers = helpers[:helpers.index("kernel void" if native else "void filter_rgb")]
        body = "    uint pixel = offset" + body
        if native:
            assert "depth[" not in body
            body = body.replace("rgb[pixel] = uchar4(uchar3(clamp(c*255.0+.5,0.0,255.0)),255);", "WRITE_RGB;")
        else:
            assert "pixels[pixel].y" not in body and "pixels[pixel] =" not in body
            body = body.replace("pixels[pixel].x = packUnorm4x8(vec4(c,1.0));", "WRITE_RGB;")
        source = helpers+body
        source = source.replace("device const float4 *raw_color, ", "").replace("raw_color,start", "start")
        for a, b in (("float2", "vec2"), ("float3", "vec3"), ("float4", "vec4"), ("int2", "ivec2")):
            source = source.replace(a, b)
        source = source.replace("select(", "mix(")
        source = source.replace("c <= vec3(.0031308)", "lessThanEqual(c,vec3(.0031308))")
        return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", source))

    assert math(metal_source, True) == math(vulkan_source, False)


def _scene():
    model = mj.MjModel.from_xml_string("""
    <mujoco><worldbody>
      <geom size=".3 .3 .02" type="box" rgba=".1 .1 .9 1"/>
      <body mocap="true" pos=".15 0 .2">
        <geom size=".10 .10 .02" type="box" rgba=".9 .1 .1 1"/>
      </body>
      <camera name="external" pos="0 0 1" fovy="48"/>
      <camera name="wrist" pos=".2 .1 1.5" xyaxes="0 1 0 -1 0 0" fovy="48"/>
    </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def test_metal_abi_packs_rotated_camera_and_axial_distance():
    model, data = _scene()
    scene = RigidScene(model, data)
    cameras = metal._camera_inputs(scene, data, ("external", "wrist"), 128, 96, .03, 9.)
    assert cameras.shape == (2, 6, 4) and cameras.dtype == np.float32 and cameras.flags.c_contiguous
    np.testing.assert_allclose(cameras[1, 1, :3], [0., 1., 0.], atol=1e-7)
    np.testing.assert_allclose(cameras[1, 2, :3], [-1., 0., 0.], atol=1e-7)
    np.testing.assert_allclose(cameras[1, 3, :3], [0., 0., -1.], atol=1e-7)
    for params in cameras:
        x, y = 108., 15.  # deliberately off axis
        fx, fy, cx, cy = params[4]
        assert (cx, cy) == (63.5, 47.5)
        eye, right, up, forward = params[:4, :3]
        direction = forward + ((x-cx)/fx)*right + ((cy-y)/fy)*up
        direction /= np.linalg.norm(direction)
        # Independent intersection with a world plane normal to the optical
        # axis. The native normalized-ray hit distance is NOT the axial depth.
        plane = eye + 2.0*forward
        ray_length = np.dot(plane-eye, forward) / np.dot(direction, forward)
        assert ray_length > 2.1
        assert ray_length * np.dot(direction, forward) == pytest.approx(2.)
        np.testing.assert_allclose(params[5, :2], [.03, 9.])


def test_native_mesh_abi_keeps_indices_local_and_validates_inputs():
    model, data = _scene()
    meshes = RigidScene(model, data).meshes
    native, keepalive = metal._mesh_buffers(meshes)
    assert sizeof(metal._Mesh) == 80 and metal._Mesh.normals.offset == 48
    assert metal._Mesh.triangles.offset == 16 and metal._Mesh.rgb.offset == 28
    assert metal._Mesh.uvs.offset == 56 and metal._Mesh.texture.offset == 64
    assert metal._Mesh.texture_width.offset == 72 and metal._Mesh.texture_height.offset == 76
    for item, (points, indices, normals, uv, texture) in zip(native, keepalive):
        assert (len(points), len(indices)) == (item.vertex_count, item.triangle_count)
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.positions, shape=(points.size,)), points.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.triangles, shape=(indices.size,)), indices.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.normals, shape=(normals.size,)), normals.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.uvs, shape=(uv.size,)), uv.ravel())
    wrong = Mesh(meshes[0].positions, np.array([[0, 1, -1]]), meshes[0].rgb, .4, .1)
    with pytest.raises(ValueError, match="triangle indices"):
        metal._mesh_buffers((wrong,))


def test_native_texture_pointer_is_shared_and_rgba_bytes_survive():
    from dataclasses import replace

    model, data = _scene()
    mesh = RigidScene(model, data).meshes[0]
    texture = np.array([[[0, 64, 128, 255], [255, 32, 16, 255]]], dtype=np.uint8)
    textured = replace(mesh, texture=texture)
    native, keepalive = metal._mesh_buffers((textured, textured))
    assert native[0].texture_width == 2 and native[0].texture_height == 1
    assert keepalive[0][-1] is keepalive[1][-1] is texture
    assert np.ctypeslib.as_array(native[0].texture, (8,)).ctypes.data == texture.ctypes.data
    np.testing.assert_array_equal(np.ctypeslib.as_array(native[1].texture, (8,)), texture.ravel())


def test_native_instance_layout_matches_row_major_input(tmp_path):
    compiler = shutil.which("c++")
    if not compiler:
        pytest.skip("C++ compiler required for the portable native packing check")
    source = tmp_path / "abi_test.cc"
    source.write_text("""
    #include "abi.h"
    #include <cassert>
    int main() {
      // 90 degree rotation about the world Z axis, followed by translation.
      const float matrix[16] = {0,-1,0,5, 1,0,0,7, 0,0,1,9, 0,0,0,1};
      const float expected[12] = {0,1,0, -1,0,0, 0,0,1, 5,7,9};
      float packed[12] = {};
      pack_instance_transform(matrix, packed);
      for (int i=0; i<12; ++i) assert(packed[i]==expected[i]);
      assert(packed[0]*2 + packed[3]*3 + packed[6]*4 + packed[9]==2);
      assert(packed[1]*2 + packed[4]*3 + packed[7]*4 + packed[10]==9);
      assert(packed[2]*2 + packed[5]*3 + packed[8]*4 + packed[11]==13);
    }
    """, encoding="utf-8")
    output = tmp_path / "abi_test"
    subprocess.run([compiler, "-std=c++17", "-I", str(metal._SOURCES), str(source), "-o", str(output)],
                   check=True, capture_output=True, text=True, timeout=30)
    subprocess.run([str(output)], check=True, timeout=10)


def test_repeated_camera_pairs_refit_only_for_changed_geometry(monkeypatch):
    model, data = _scene()
    shape = (2, 5, 6)
    calls = []

    def create(shader, width, height, meshes, count, device, *_):
        assert Path(shader.decode()).is_file()
        assert (width, height, count) == (6, 5, 2)
        device.value = b"CPU test double, not hardware"
        return 1

    def render(handle, poses, update, cameras, count, lights, light_count, rgba, depth, *_):
        calls.append((int(update), np.ctypeslib.as_array(poses, shape=(32,)).copy()))
        assert handle == 1 and count == 2
        assert light_count == 1  # studio environment, no model lights
        assert np.isfinite(np.ctypeslib.as_array(cameras, shape=(48,))).all()
        np.testing.assert_array_equal(np.ctypeslib.as_array(cameras, shape=(2, 6, 4))[:, 5, 3], 1.)
        rgba = np.ctypeslib.as_array(rgba, shape=(np.prod(shape)*4,)).reshape(*shape, 4)
        rgba[0] = [5, 30, 100, 255]
        rgba[1] = [12, 50, 110, 255]
        meters = np.ctypeslib.as_array(depth, shape=(np.prod(shape),)).reshape(shape)
        meters[0] = 1.2
        meters[1] = 2.5
        meters[:, 0, 0] = 0
        return 0

    def destroy(handle):
        calls.append(("closed", handle))

    monkeypatch.setattr(metal, "_native", lambda: SimpleNamespace(
        eow_metal_create=create, eow_metal_render=render, eow_metal_destroy=destroy))
    renderer = metal.MetalRenderer(model, data, 6, 5)
    try:
        with pytest.raises(RuntimeError, match="Render a frame"):
            renderer.render_profile()
        first = renderer.render_views(data, ("external", "wrist"))
        second = renderer.render_views(data, ("external", "wrist"))
        np.testing.assert_array_equal(first["external"][0], second["external"][0])
        assert tuple(first["wrist"][0][1, 1]) == (12, 50, 110)
        assert first["wrist"][1][1, 1] == pytest.approx(2.5)
        assert first["wrist"][1][0, 0] == 0.
        assert first["wrist"][0].flags.c_contiguous and first["wrist"][1].flags.c_contiguous
        data.mocap_pos[0, 0] += .07
        mj.mj_forward(model, data)
        renderer.render_views(data, ("external", "wrist"))
        assert [entry[0] for entry in calls] == [1, 0, 1]
        assert calls[2][1].reshape(2, 4, 4)[1, 0, 3] == pytest.approx(.22)
        profile = renderer.render_profile()
        assert profile["material_mode"] == "opaque-pbr-color-texture"
        assert profile["shader_sha256"] == sha256((metal._SOURCES / "trace.metal").read_bytes()).hexdigest()
        assert profile["lighting"] == "model-lights-studio-sh-neutral-v4"
        assert profile["samples_per_pixel"] == 4 and profile["depth_samples_per_pixel"] == 1
        assert profile["max_bounces"] == 1 and profile["temporal_history"] is False
        assert profile["backend_abi"] == 3
        assert profile["color_filter"] == "demodulated-atrous-3-depth-normal-variance-fxaa"
    finally:
        renderer.close()
    assert calls[-1] == ("closed", 1)
    with pytest.raises(RuntimeError, match="closed"):
        renderer.render_views(data, ("external", "wrist"))


def test_metal_probe_fails_closed_without_native_platform(monkeypatch):
    monkeypatch.setattr(metal.sys, "platform", "linux")
    unavailable = metal.probe()
    assert unavailable["available"] is False
    assert unavailable["backend"] == "metal"
    assert "native arm64 macOS" in unavailable["reason"]


def test_metal_rejects_stale_native_abi_before_binding_render(tmp_path, monkeypatch):
    library = tmp_path / "old.dylib"
    library.touch()
    monkeypatch.setattr(metal, "_require_mac", lambda: None)
    monkeypatch.setattr(metal, "_library_path", lambda: library)
    monkeypatch.setattr(metal, "CDLL", lambda _: SimpleNamespace(eow_metal_abi=lambda: 1))
    with pytest.raises(RuntimeError, match="ABI mismatch"):
        metal._native()


def test_metal_uploads_moving_and_deactivated_lights_without_geometry_refit(monkeypatch):
    model, data = _scene()
    light = np.zeros((1, 4, 4), dtype=np.float32)
    light[0, 0] = [2, 3, 4, 1]
    frames = []

    def render(handle, poses, update, cameras, count, lights, light_count, rgba, depth, *_):
        frames.append((update, np.ctypeslib.as_array(lights, shape=(light_count*16,)).copy()))
        np.ctypeslib.as_array(rgba, shape=(count*4,))[:] = 0
        np.ctypeslib.as_array(depth, shape=(count,))[:] = 0
        return 0

    monkeypatch.setattr(metal, "_native", lambda: SimpleNamespace(
        eow_metal_create=lambda *args: 1, eow_metal_render=render, eow_metal_destroy=lambda _: None))
    renderer = metal.MetalRenderer(model, data, 1, 1)
    monkeypatch.setattr(renderer._scene, "lights", lambda _: light)
    try:
        renderer.render_rgbd(data, "external")
        light[0, 0, 0] = 9
        renderer.render_rgbd(data, "external")
        light = light[:0]
        renderer.render_rgbd(data, "external")
    finally:
        renderer.close()
    assert [frame[0] for frame in frames] == [True, False, False]
    assert [frame[1].size for frame in frames] == [16, 16, 0]
    assert frames[0][1][0] == 2 and frames[1][1][0] == 9

