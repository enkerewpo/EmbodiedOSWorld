# Rendering

There are three ways to draw a scene. They differ in speed and realism, and you can switch without changing the physics.

| Renderer | Looks | Needs | Use it for |
| --- | --- | --- | --- |
| Classic | Plain colours | Any computer | Tests and development |
| Filament | Textures, reflections and sun shadows in real time | Linux with a Vulkan GPU | Camera images for your system |
| [Cycles](replay.md) | Path traced, like a photograph | Blender, a few seconds to a minute per image | Pictures and videos |

| Filament | Cycles |
| --- | --- |
| ![TIAGo in the modeled kitchen, drawn in real time](media/modeled-kitchen.jpg) | ![The same kitchen, path traced](media/gallery/modeled.jpg) |

From Python, take a picture like this.

```python
from embodiedosworld.sdk import Simulation

with Simulation("panda") as sim:
    rgb, depth, K, pose = sim.camera.capture()
    print(rgb.shape, depth.shape)
```

## Choose the real-time renderer

At the default resolution, `render()` returns 480 × 640 × 3 uint8 RGB.
`render(depth=True)` returns 480 × 640 float32 metres. Captures remain
valid across views. The device profile exposes external and wrist cameras.
TIAGo also has `head_camera` in the SDK.

| `EOW_RENDERER` | Behavior |
| --- | --- |
| `auto` (default) | Probe Vulkan in a child process on Linux. Log a warning and use classic RGB-D if unavailable or on macOS. |
| `filament` | Require Filament Vulkan for RGB. Fail if unavailable. |
| `classic` | Use classic MuJoCo for RGB and depth without probing Vulkan. |

On Linux with headless Vulkan, EGL and MuJoCo 4.1 Studio, set these
variables before importing MuJoCo. The demo writes four PNGs to `out/panda/`.

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
uv run scripts/demo.py --robot panda
EOW_RENDERER=filament uv run pytest -q tests/test_render.py
```

Depth uses classic geometry and clipping. In the [textured kitchen](kitchen-assets.md)
the window returns wall depth. Its outdoor view, hood, shelves, bevels and
decorations affect only RGB. The [modeled kitchen](modeled-kitchen.md)
includes the opening, garden, backdrop and textiles in depth. It also
takes the nearer hit from geometry and the [liquid](liquid.md) mesh,
even for transparent surfaces. Older scenes show liquid in RGB alone.

## Kitchen lighting

In the textured kitchen `EOW_RENDER_QUALITY=quality` uses ACES, sRGB,
4× MSAA, FXAA and 2× supersampling on each axis. Direct shadows move.
The Cycles bake supplies static diffuse light, ambient occlusion and a
reflection probe. Reflections omit moving objects. C++17 enables approximate
single-interface refraction for glass and water within the current image.
This affects RGB alone and can break at silhouettes.

`EOW_RENDER_QUALITY=fast` keeps outdoor HDR, ACES, FXAA and a 1024-pixel
sun shadow. It skips this kitchen's bake, finish maps, contact shading,
refraction and supersampling. Both [modeled presets](modeled-kitchen.md#render)
use a bake. See [frame and bake times](scene-measurements.md#textured-kitchen).

## Bake and verify

Fetch the [textured assets](kitchen-assets.md) and install Blender 4.x
on `PATH` or set `EOW_BLENDER_PYTHON` to Python with `bpy`.
Verify [optional maps](#assets) and precompute TIAGo lighting.

```sh
uv run scripts/fetch_render.py
uv run python -m scripts.bake_kitchen --robot tiago
```

The first uncached quality draw tries a CPU bake (32 samples, seed 23).
Set `EOW_LIGHT_CACHE` to override `third_party/kitchen/render/lighting/`.
Static layout, materials, sampling and lighting determine the key.
`EOW_AUTO_BAKE=0` reuses existing bakes only. Missing bakes fall back to
outdoor lighting, missing HDR to the bundled panorama. Rendering never downloads.
Supported Cycles builds accept `--device CUDA`, `OPTIX`, `HIP` or `METAL`.

Audit materials across six robots, verify depth against classic captures,
render matched Cycles views and time physics with the episode camera schedule.

```sh
for robot in panda tiago ur5e gen3 xarm7 piper; do
  uv run python -m scripts.bake_kitchen --robot "$robot"
done
mkdir -p out
uv run python -m scripts.render_audit out/materials.csv
EOW_RENDERER=filament uv run python -m scripts.render_check \
  out/check/after --robots tiago
uv run python -m scripts.bake_kitchen \
  --cameras out/check/after/tiago/cameras.json \
  --samples 64 --output out/check/cycles
EOW_RENDERER=filament uv run python -m scripts.render_rates \
  episodes/pour.json out/rates.json
```

The schedule excludes recording, RPC and policy execution.
With a prior capture in `out/check/before`, run
`uv run python -m scripts.render_compare out/check` to compare poses,
depth hashes and images. Render one kitchen frame with [offline replay](replay.md).

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

## Bake the apartment, patio and connected scenes

This needs Linux, a Vulkan GPU and Blender 4.0.2. Set `GPU_UUID` to the GPU to use. `render_scenes` saves pictures from every camera. With `--clip` it films TIAGo crossing the doorway.

```sh
uv run scripts/fetch_render.py
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for scene in apartment patio connected; do
  uv run python -m scripts.bake_kitchen --scene "$scene"
  uv run python -m scripts.render_scenes out/photos \
    --scene "$scene" --uuid "$GPU_UUID"
done
uv run python -m scripts.render_scenes out/photos \
  --scene connected --clip --uuid "$GPU_UUID"
```

The pictures of robots and scenes on this site are Cycles renders. Make one yourself with `uv run python scripts/render_gallery.py apartment out/gallery --device CUDA`.

## Assets

[Poly Haven](https://polyhaven.com/license) supplies bundled
[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02)
and [Wood Table 001](https://polyhaven.com/a/wood_table_001) maps (1K, CC0).
The [fetcher](../scripts/fetch_render.py) verifies additional CC0 files
by length and SHA-256.

| Asset | Download | Use |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | Outdoor lighting, window and Cycles environment |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | Brushed steel roughness and OpenGL normals |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | Coated steel detail adapted for enamel and scaled roughness for smoked glass |

See the [ambientCG CC0 notice](https://docs.ambientcg.com/license/) and the
[kitchen attribution and modifications](kitchen-assets.md#attribution-and-modifications).
The kitchen credits also apply to the derived lightmaps and interior probes.
