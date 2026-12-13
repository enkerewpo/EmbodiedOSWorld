# Rendering

The [modeled kitchen](modeled-kitchen.md) adds a 900 mm counter, articulated
appliances and a shared physical window to the optional `kitchen="modeled"` scene.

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

Depth starts with classic MuJoCo using the recorded model and
its native clipping planes. The live color renderer never writes a body,
geometry, camera or clipping parameter back to this model. In the
[modeled kitchen](modeled-kitchen.md), the opening, foliage, garden,
backdrop and textiles have explicit depth geometry. In the older `real`
room, pixels looking through the window retain the optical-axis depth of
the original wall plane. Its outdoor view, hood, shelves, decorations and
edge rounding are RGB-only. In modeled liquid
episodes the sensor resolves the nearest surface of the liquid triangle
mesh against that depth using the same near plane. This models an ideal
return from the surface of the water. Refraction and transmission do not
change that range. In older scenes the liquid remains RGB-only. Keep this distinction in mind when
projecting RGB onto a point cloud. The classic fallback draws the original
room and composites blue liquid triangles against classic depth.

## Kitchen lighting

Use `Simulation(robot, kitchen="real")` after fetching the
[kitchen assets](kitchen-assets.md). The kitchen observer, external and
wrist sensors and TIAGo's named `head_camera` use one retained Filament
scene per simulation. The device profile continues to expose external
and wrist RGB-D. Sensor resolution stays at 640 × 480. The
[HD showcase](showcase.md) has its own 1280 × 720 observer target.

The following settings describe `EOW_RENDER_QUALITY=quality` in the `real` room.
The [modeled room](modeled-kitchen.md#render) uses native resolution, its own
lighting and shadow sizes, and a bake on both quality and fast presets.

- Sunlight enters through a framed aperture. The sun uses a 2048-pixel
  shadow map. Two ceiling spots use 1024-pixel maps. Studio requests
  soft shadows, screen-space contact shadows and high-quality ambient
  occlusion. The worktop adds analytic contact masks that fade as objects
  lift. The mobile base has a separate soft footprint.
- A static Cycles bake stores diffuse indirect illumination, ambient
  occlusion and an interior HDR reflection probe. The outdoor HDR panorama
  remains visible through the window. The baker retains the original
  materials and uses separate UVs for the atlas. Studio has one UV set,
  so the loader resamples the albedo and light maps onto the same grid.
  It multiplies linear albedo by filtered indirect light and adds the result
  through the material's emissive texture. The direct sun still sees the
  original wood grain. Baked visibility also attenuates probe lighting in
  corners. The gains approximate the fill missing from the probe. Moving
  objects receive direct light and probe illumination, with a constant
  bounce estimate on painted cabinet fronts. A separate RGB pass corrects
  reflection parallax on the refrigerator, freezer and glazed oven and
  microwave doors. It intersects each reflected ray with the room bounds,
  then samples the panorama from the probe center toward that hit. This
  static probe cannot show a moving arm or an opening door in a reflection.
- Filament applies ACES and outputs sRGB. Exposure is +0.82 EV in the
  furnished kitchen and −1 EV on the open tabletop. Kitchen sunlight uses
  156,000 lux and the two spots use 37,000 lumens each. The light colors
  match the Cycles sun and ceiling lights. The image light uses intensity
  25,000 and a diffuse scale of 0.29. These are calibrated Studio settings.
  Cycles uses an outdoor environment, disk lights and AgX, so individual
  highlights and shadows still differ. The view requests
  4× MSAA and FXAA. A 2× render in each dimension resolves to the requested
  image size with a box filter, without temporal history between cameras.
- Color maps use sRGB. Normal, roughness, metallic, occlusion and packed
  ORM maps use linear samples. The sparse fixture downloads supply mostly
  color atlases. The optional [finish maps](#assets) give the refrigerator
  doors horizontal brush grain. The masks distinguish exposed steel from
  enamel and trim. Roughness and normal strength are estimates. Directional
  grain approximates brushing without an anisotropic shading model. TIAGo
  uses its projected color and ORM atlases. The table combines RoboCasa
  oak with Poly Haven normal and roughness maps.
- Glass and water use angle-dependent opacity and specular highlights.
  A C++17 pass projects the visible triangles while Studio renders.
  It bends rays at the nearest interface using refractive indices of 1.50
  and 1.333, then samples the current RGB frame with a short estimated path
  length. The source already contains the tinted surface. There is no
  off-screen information, second interface or caustic transport. Near-plane
  crossings and silhouettes can show discontinuities. The private visibility
  buffer never replaces or modifies sensor depth. Without a C++17 compiler,
  a warning indicates that only Studio shading is available.

For bulk runs in the original `real` kitchen set `EOW_RENDER_QUALITY=fast`. It keeps the room, outdoor HDR
lighting, ACES, FXAA and a 1024-pixel hard sun shadow. It skips the interior
bake and probe, ceiling shadows, screen-space and analytic contact shading,
mapped appliance finishes, box projection, refraction, bevels, MSAA and
supersampling. Without a bake, the floor uses a constant irradiance
estimate modulated by the wood albedo. Depth is identical.

### Earlier six-robot measurements

With the window lighting and supersampling above, 1280 × 720 room RGB
averaged **15.96–21.20 ms** across six robots in quality mode and
**7.79–8.64 ms** in fast mode on a shared NVIDIA DGX Spark (GB10, aarch64).
At 640 × 480, quality external and wrist draws averaged 12.05 and 9.67 ms
on Panda and 12.63 and 9.90 ms on TIAGo. Each mean covers 40 synchronous
draws after five warmups, excluding setup, baking and encoding. The newer
[modeled room measurements](modeled-kitchen.md#frame-time-and-image-quality)
use a different scene and preset settings.

## Bake and verify

Fetch the optional inputs after the [real kitchen](kitchen-assets.md).
The fetcher verifies the byte count and SHA-256 of each download and each
cached file. Rendering itself never downloads assets.

```sh
uv run scripts/fetch_render.py
```

The first draw using baked lighting runs Blender 4.x on the CPU if
`blender` is on the path or `EOW_BLENDER_PYTHON` names a Python interpreter
with `bpy`. Cycles uses 32 samples, seed 23 and fixed sampling. The cache
lives under `third_party/kitchen/render/lighting/` by default. Set
`EOW_LIGHT_CACHE` to choose a writable location. Its key includes static
mesh data, transforms, colors, textures, panorama, light and probe settings,
sample count and bake revision. The material-preserving bake uses revision
6 and requires a new bake for layouts cached by earlier revisions. Moving
a vessel leaves the key unchanged.

For an immediate start, set `EOW_AUTO_BAKE=0`. A cache miss with baking
disabled, missing Blender or a failed bake logs a warning and uses outdoor
IBL and real-time lighting. Without the outdoor HDR, the bundled studio
panorama provides the fallback. Existing caches still work without Blender.
To precompute a layout, run the following command. For a supported GPU add
`--device CUDA`, `OPTIX`, `HIP` or `METAL` and use a compatible Cycles build.

```sh
uv run python -m scripts.bake_kitchen --robot tiago
```

A TIAGo bake on an Apple silicon laptop CPU took 29 seconds with Blender
4.2.0 and a headless compatibility wrapper. With Blender 4.0.2 on an
NVIDIA GB10, the TIAGo CUDA bake took 148 seconds including first-time
kernel compilation. The other five layouts took 6.5–6.8 seconds each
with compiled kernels. This build required a local update to the CUDA
launch bounds for compute capability 12.1. These times include scene
preparation. Use a consistent Blender build and device for comparisons.

To audit all six layouts, precompute each one first. For example, on a
machine with the assets and Blender installed, run the following commands.

```sh
for robot in panda tiago ur5e gen3 xarm7 piper; do
  uv run python -m scripts.bake_kitchen --robot "$robot"
done
mkdir -p out
uv run python -m scripts.render_audit out/materials.csv
EOW_RENDERER=filament uv run python -m scripts.render_check out/check/after --robots tiago
uv run python -m scripts.bake_kitchen --cameras out/check/after/tiago/cameras.json \
    --samples 64 --output out/check/cycles
EOW_RENDERER=filament uv run python -m scripts.render_rates episodes/pour.json out/rates.json
```

With captures under `before/`, `after/` and `cycles/`, run
`uv run python -m scripts.render_compare out/check` on their parent directory
to assemble matched image strips. The script verifies identical camera records
and depth hashes before writing the sensor sheet.

The audit lists material factors and maps for every visible rigid part.
An ORM multiplier of 1 uses the full range encoded in the map. The capture
check compares each depth array to a fresh classic draw and saves hashes,
camera poses, RGB timings and real-time factors. The rate check runs
stationary physics and device captures with the episode's configured cadence,
without recording, RPC transport or a policy. Reference stills use the same
rigid meshes and poses with Cycles area lights, transmission and AgX.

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

[Poly Haven](https://polyhaven.com/license) releases the following assets
under CC0. The package includes the
[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) 1K
panorama and the [Wood Table 001](https://polyhaven.com/a/wood_table_001)
1K color, OpenGL normal and roughness maps.

The [render asset fetcher](../scripts/fetch_render.py) installs three additional
CC0 downloads in the ignored kitchen cache. The table lists their source files.

| Asset | Download | Use |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | Outdoor lighting, window and Cycles environment |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | Brushed steel roughness and OpenGL normals |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | Coated steel detail adapted for enamel and scaled roughness for smoked glass |

See the [ambientCG CC0 notice](https://docs.ambientcg.com/license/) and the
[kitchen attribution and modifications](kitchen-assets.md#attribution-and-modifications).
The kitchen credits also apply to the derived lightmaps and interior probes.
