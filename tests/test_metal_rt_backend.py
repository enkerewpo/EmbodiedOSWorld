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
            body = body.replace("rgb[pixel] = as_type<uchar4>(pack_hdr(c));", "WRITE_RGB;")
        else:
            assert "pixels[pixel].y" not in body and "pixels[pixel] =" not in body
            body = body.replace("pixels[pixel].x = pack_hdr(c);", "WRITE_RGB;")
        body = body.replace("tid.y", "position.y").replace("tid.x", "position.x").replace("size.width", "camera.image.x")
        body = re.sub(r"rgb\[.*?\] =\s*as_type<uchar4>\(pack_hdr\(c/float\(SCALE\*SCALE\)\)\);", "WRITE_RGB;", body)
        body = re.sub(r"pixels\[offset/\(SCALE\*SCALE\).*?\].x =\s*pack_hdr\(c/float\(SCALE\*SCALE\)\);", "WRITE_RGB;", body)
        helpers = helpers.split("vec4 subpixel_intrinsics")[0]
        source = helpers+body
        source = source.replace("device const float4 *raw_color, ", "").replace("raw_color,start", "start")
        for a, b in (("float2", "vec2"), ("float3", "vec3"), ("float4", "vec4"), ("int2", "ivec2")):
            source = source.replace(a, b)
        source = source.replace("select(", "mix(")
        source = source.replace("c <= vec3(.0031308)", "lessThanEqual(c,vec3(.0031308))")
        return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", source))

    assert math(metal_source, True) == math(vulkan_source, False)


def test_shared_direct_and_environment_math_matches_vulkan():
    metal_source = (metal._SOURCES / "trace.metal").read_text()
    vulkan_source = (metal._SOURCES.parent / "vulkan_rt" / "ray_query.comp").read_text()

    def body(source, name):
        start = source.index("{", source.index(" " + name + "("))
        depth = 1
        end = start+1
        while depth:
            depth += (source[end] == "{") - (source[end] == "}")
            end += 1
        return source[start:end]

    def normalize(source):
        for a, b in (("float2", "vec2"), ("float3", "vec3"), ("float4", "vec4")):
            source = source.replace(a, b)
        source = source.replace("camera.image.w", "light_count").replace("const ", "")
        source = source.replace("atan2(", "atan(")
        source = source.replace("device vec4 *texels = (device vec4 *)(lights+start);", "")
        source = re.sub(r"texels\[(y[01]\*width\+x[01])\].xyz", r"sky_texel(start,\1)", source)
        source = source.replace("blocked(scene,make_ray(p+EPSILON*geometric,light,EPSILON,limit))",
                                "occluded(p+EPSILON*geometric,light,limit)")
        source = re.sub(r"(?<=\d)f\b", "", source)
        return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", source))

    for name in ("sky", "direct", "around", "ggx_alpha", "ggx_D", "ggx_lambda", "fresnel", "brdf", "bounce_direction", "bounce_weight"):
        assert normalize(body(metal_source, name)) == normalize(body(vulkan_source, name)), name
    # Diffuse paths must be traced now that the local irradiance field is gone.
    for source in (metal_source, vulkan_source):
        assert "if (sample_2d(seed,sample_index,2u).x <" not in source
    # No unconditional ambient branch or procedural sky may bypass geometry.
    assert "radiance*(1.0-metallic)*base" not in vulkan_source
    assert "!occluded(p+EPSILON*geometric,light,limit)" in vulkan_source
    assert "base*emission;" in body(vulkan_source, "direct")
    assert "first.metallic,first.emission,seed" in vulkan_source
    assert "current.color,current.roughness,current.metallic,current.emission," in vulkan_source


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
    assert sizeof(metal._Mesh) == 104 and metal._Mesh.normals.offset == 48
    assert metal._Mesh.triangles.offset == 16 and metal._Mesh.rgb.offset == 28
    assert metal._Mesh.uvs.offset == 56 and metal._Mesh.texture.offset == 64
    assert metal._Mesh.texture_width.offset == 72 and metal._Mesh.texture_height.offset == 76
    assert metal._Mesh.casts_shadow.offset == 80 and metal._Mesh.emission.offset == 84
    for item, (points, indices, normals, uv, texture, roughness) in zip(native, keepalive):
        assert (len(points), len(indices)) == (item.vertex_count, item.triangle_count)
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.positions, shape=(points.size,)), points.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.triangles, shape=(indices.size,)), indices.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.normals, shape=(normals.size,)), normals.ravel())
        np.testing.assert_array_equal(np.ctypeslib.as_array(item.uvs, shape=(uv.size,)), uv.ravel())
    wrong = Mesh(meshes[0].positions, np.array([[0, 1, -1]]), meshes[0].rgb, .4, .1)
    with pytest.raises(ValueError, match="triangle indices"):
        metal._mesh_buffers((wrong,))


def test_native_shadow_mask_keeps_primary_hits():
    from dataclasses import replace

    model, data = _scene()
    mesh = RigidScene(model, data).meshes[0]
    native, _ = metal._mesh_buffers((mesh, replace(mesh, casts_shadow=False)))
    assert [item.casts_shadow for item in native] == [1, 0]
    assert native[0].vertex_count == native[1].vertex_count
    source = (metal._SOURCES / "trace.metal").read_text()
    trace = source[source.index("static Hit trace("):source.index("static bool blocked(")]
    blocked = source[source.index("static bool blocked("):source.index("static float3 normal_for(")]
    assert "intersector.intersect(r, scene);" in trace
    assert "intersector.intersect(r, scene, 2u)" in blocked
    host = (metal._SOURCES / "host.mm").read_text()
    assert "instance.mask = 1u |" in host
    assert "metal_pad[1] = mesh.casts_shadow" in host


def test_native_texture_pointer_is_shared_and_rgba_bytes_survive():
    from dataclasses import replace

    model, data = _scene()
    mesh = RigidScene(model, data).meshes[0]
    texture = np.array([[[0, 64, 128, 255], [255, 32, 16, 255]]], dtype=np.uint8)
    roughness = np.array([[[60, 60, 60, 255]]], dtype=np.uint8)
    textured = replace(mesh, texture=texture, emission=.065, roughness_texture=roughness)
    native, keepalive = metal._mesh_buffers((textured, textured))
    assert native[0].texture_width == 2 and native[0].texture_height == 1
    assert native[0].emission == pytest.approx(.065)
    assert (native[0].roughness_width, native[0].roughness_height) == (1, 1)
    assert keepalive[0][5] is keepalive[1][5] is roughness
    np.testing.assert_array_equal(np.ctypeslib.as_array(native[0].roughness_texture, (4,)), roughness.ravel())
    assert keepalive[0][4] is keepalive[1][4] is texture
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
        assert light_count == 2048*1024//4+2  # sun, four HDR texels per packet, descriptor
        assert np.isfinite(np.ctypeslib.as_array(cameras, shape=(48,))).all()
        np.testing.assert_array_equal(np.ctypeslib.as_array(cameras, shape=(2, 6, 4))[:, 5, 3], 1.)
        rgba = np.ctypeslib.as_array(rgba, shape=(np.prod(shape)*4,)).reshape(*shape, 4)
        rgba.view(np.uint32)[0,...,0] = 0x81010100
        rgba.view(np.uint32)[1,...,0] = 0x81020080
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
        assert tuple(first["wrist"][0][1, 1]) == (143, 175, 105)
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
        assert profile["lighting"] == "shared-cycles-radiometry-v6"
        assert profile["samples_per_pixel"] == 64 and profile["depth_samples_per_pixel"] == 1
        assert profile["max_bounces"] == 4 and profile["temporal_history"] is False
        assert profile["backend_abi"] == 8
        assert profile["color_filter"] == "demodulated-atrous-5-depth-normal-variance-fxaa-2x2"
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
    monkeypatch.setattr(metal, "CDLL", lambda _: SimpleNamespace(eow_metal_abi=lambda: 7))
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



def test_portable_sampling_profile_and_dispatch_contract():
    from embodiedosworld.rendering.portable_rt_scene import SAMPLES_PER_PIXEL, MAX_BOUNCES, ATROUS_PASSES

    assert (SAMPLES_PER_PIXEL, MAX_BOUNCES, ATROUS_PASSES) == (64, 4, 5)
    sources = [(metal._SOURCES / "trace.metal").read_text(),
               (metal._SOURCES.parent / "vulkan_rt/ray_query.comp").read_text()]
    for source in sources:
        assert f"uint SAMPLES = {SAMPLES_PER_PIXEL//4};" in source
        assert f"uint BOUNCES = {MAX_BOUNCES};" in source
        assert "bounce < BOUNCES" in source
        assert f"stage == {ATROUS_PASSES+1}u" in source
        assert f"stage == {ATROUS_PASSES+2}u" in source
        # RGB must integrate coverage, with an independent unjittered depth ray.
        assert "sample_2d(seed,sample_index,0u)-.5" not in source
        assert "uint SCALE = 2;" in source
        assert "subpixel_intrinsics(" in source
        assert "stage == 8u" in source
        assert "if (dot(outgoing," in source
    host = (metal._SOURCES / "host.mm").read_text()
    backend = (metal._SOURCES.parent / "vulkan_rt/backend.cpp").read_text()
    assert f"stage<{ATROUS_PASSES+4}" in host
    assert f"pass<{ATROUS_PASSES+5}" in backend  # includes the trace dispatch
    # Metal clz(SAMPLES)+1 == GLSL 32-findMSB(SAMPLES).
    assert "reverse_bits(sample_index)>>(clz(SAMPLES)+1u)" in sources[0]
    assert "bitfieldReverse(sample_index)>>(32u-uint(findMSB(SAMPLES)))" in sources[1]
    for count in (1, 2, 4, 8, 32, 64, 256):
        bits = count.bit_length()-1
        reverse = [int(f"{i:032b}"[::-1], 2) >> (32-bits) for i in range(count)]
        assert sorted(reverse) == list(range(count))


def test_ggx_sampled_energy_matches_independent_brdf_quadrature(tmp_path):
    """Execute actual shader formulas on CPU: catch PDF/Fresnel double counting."""
    compiler = shutil.which("c++")
    if not compiler:
        pytest.skip("C++ compiler required for the shader math check")
    shader = (metal._SOURCES.parent / "vulkan_rt/ray_query.comp").read_text()
    helpers = shader[shader.index("vec2 disk_sample("):shader.index("struct Hit")]
    # C++ float literals keep min/max overloads equivalent to shader floats.
    helpers = re.sub(r"(?<![\w.])(\d*\.\d+(?:e[+-]?\d+)?|\d+e[+-]?\d+)(?![\w.])", r"\1f", helpers)
    source = tmp_path / "bsdf.cpp"
    source.write_text(Path(__file__).with_name("portable_bsdf_check.cpp").read_text().replace("// SHADER_HELPERS", helpers))
    binary = tmp_path / "bsdf"
    subprocess.run([compiler, "-std=c++17", "-O2", str(source), "-o", str(binary)],
                   check=True, capture_output=True, text=True, timeout=30)
    subprocess.run([str(binary)], check=True, capture_output=True, text=True, timeout=30)


def test_metal_rejects_supersampled_index_overflow_before_native(monkeypatch):
    monkeypatch.setattr(metal, "_native", lambda: pytest.fail("must reject before loading native"))
    with pytest.raises(ValueError, match="dimensions exceed"):
        metal.MetalRenderer(None, None, width=16384, height=16384)
    renderer = object.__new__(metal.MetalRenderer)
    renderer._width, renderer._height = 8192, 8192
    with pytest.raises(ValueError, match="batch exceeds"):
        renderer.render_views(None, ["a", "b", "c", "d"])
