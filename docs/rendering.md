# Rendering

## Live RGB-D

`Camera.render()` returns uint8 RGB. `Camera.render(depth=True)` returns
float32 optical-axis metres. `Camera.capture()` returns RGB, depth, intrinsics
and the camera-to-world matrix. External, wrist and observer cameras share a
renderer per simulation. A later capture does not overwrite an earlier image.
The RPC and calibration conventions are unchanged.

On Linux use an NVIDIA driver with headless Vulkan and EGL support. Set the
environment before importing MuJoCo. The MuJoCo 4.1 install must include
Studio for Filament.

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless
EOW_RENDERER=filament uv run pytest -q tests/test_render.py
```

| `EOW_RENDERER` | Behavior |
| --- | --- |
| `auto` (default) | Probe Vulkan in a child process on Linux. Log a warning and use classic RGB-D if unavailable or on macOS. |
| `filament` | Require Filament Vulkan for RGB. Fail if unavailable. |
| `classic` | Use classic MuJoCo for RGB and depth without probing Vulkan. |

The depth channel uses classic MuJoCo with the recorded model and its native
clipping planes in all modes. `test_classic_depth_parity` compares every
pixel with a separate classic renderer for three camera views. The external
liquid surface is visual only and has no depth return. The renderer retains
the model geometry and camera poses. It does not insert the prototype's
extra furniture or replace the vessels.

Filament uses the prototype's HDR environment, lights, shadow maps and PBR
table textures. It streams the towel mesh and uses alpha for the liquid
surface. The classic fallback composites the same liquid triangles against
classic depth with a blue tint. The specular environment uses box-filtered mipmaps. This approximates
reflections. Cycles uses disk lights, an HDR environment and transmission
through a smooth liquid mesh with refractive index 1.333. The real kitchen
glass uses glTF transmission. Blender builds without OpenImageDenoise
render without denoising. Use recorded sensor
frames for perception measurements.

## Offline replay and names

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 1 --samples 16 --size 640 480
```

See [replay](replay.md) for sample selection, output names and Blender setup.
The public additions are `EOW_RENDERER`, `EOW_BLENDER_PYTHON`, the optional
`liquid` argument to `Exporter.record(data, tick, liquid=None)`, pose key
`wrist`, optional `liquid/<nine-digit-tick>.npz` with arrays `vertices` and
`faces` and optional `normals`, and CLI options `--cycles`, `--size WIDTH HEIGHT` and `--camera wrist`.
Implementation modules `_filament` and `_ibl` are private.

## Assets

The four [CC0](https://polyhaven.com/license) files in
[`render_assets`](../src/embodiedosworld/render_assets/) come from Poly Haven
via the rendering prototype. The 1K
[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) panorama is
`brown_photostudio_02_1k.hdr`. The 1K
[Wood Table 001](https://polyhaven.com/a/wood_table_001) maps are
`wood_table_001_diff_1k.jpg`, `wood_table_001_nor_gl_1k.jpg` and
`wood_table_001_rough_1k.jpg`. Total payload is 2,152,891 bytes.
