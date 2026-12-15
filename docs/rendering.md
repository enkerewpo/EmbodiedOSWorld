# Rendering

The renderer changes images, not physics. Choose a configuration from the [setup table](render-profiles.md#setup), then check which backend actually ran.

| Renderer | Images | Needs | Use it for |
| --- | --- | --- | --- |
| Classic | Plain colors | Software OpenGL; no GPU needed | Tests and development |
| Filament | Raster RGB with textures, reflections and shadows; Classic depth | A working graphics backend | Training and evaluation images |
| [Metal RT](render-profiles.md#what-works-today) | Experimental RGB-D; noisy, averaged texture colors | Apple M3 or later; backend probe must pass | Open tabletop experiments only; apartment nearly black, modeled kitchen refused for glass |
| [Vulkan RT](render-profiles.md#what-works-today) | Experimental RGB-D | Supported Vulkan RT GPU and driver | Compiles on Linux; no physical GPU test yet |
| [NVIDIA OVRTX](render-profiles.md#what-works-today) | Experimental RGB-D; scene translation handles textures and glass | Supported RTX GPU on native Linux | No physical RTX GPU test yet; includes offline PathTracing |
| [Cycles](replay.md) | Path tracing | Blender | Pictures and videos |

| Filament | Cycles |
| --- | --- |
| ![TIAGo in the modeled kitchen, drawn in real time](media/modeled-kitchen.jpg) | ![The same kitchen, path traced](media/gallery/modeled.jpg) |

From Python, take a picture like this.

```python
from embodiedosworld.simulation import Simulation

with Simulation("panda") as sim:
    picture = sim.camera.capture()
    print(picture.rgb.shape, picture.depth.shape)
    print(sim.camera.render_profile())
```

## Choose the real-time renderer

At the default resolution, `render()` returns 480 × 640 × 3 uint8 RGB.
`render(depth=True)` returns 480 × 640 float32 meters. Captures remain
valid across views. The device profile exposes external and wrist cameras.
TIAGo also has `head_camera` in the SDK.

| `EOW_RENDERER` | Behavior |
| --- | --- |
| `auto` (default) | Try Filament in a child process first, with Vulkan on Linux and Windows and OpenGL on macOS. If that fails, log a warning and use classic RGB-D. |
| `filament` | Require Filament for RGB. Fail if unavailable. |
| `classic` | Use classic MuJoCo for RGB and depth without trying Filament. |

### Pin a camera profile for research

| RGB profile | How to select it | Trade-off |
| --- | --- | --- |
| Classic | `EOW_RENDERER=classic` | No Filament effects. On Linux, `MUJOCO_GL=osmesa` enables software drawing without a GPU. |
| Filament fast | `EOW_RENDERER=filament EOW_RENDER_QUALITY=fast` | Native resolution, 1× MSAA, hard shadows. |
| Filament quality | `EOW_RENDERER=filament EOW_RENDER_QUALITY=quality` | 4× MSAA and soft shadows. Native resolution in modeled rooms; otherwise 2× on each axis before downsampling. |
| Filament realistic (experimental) | `EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic` | Native resolution and 4× MSAA. PBR Neutral color, soft shadows, and short-range ambient occlusion. Applies to policy RGB, not only preview. |

`auto` checks availability, not speed. A nonempty domain override or an explicit
`camera_width` selects Classic even if Filament was requested, except `realistic`,
which fails rather than changing the sensor profile. The worker saves
the resolved profile in `result.json` under `rendering`. For Filament, compare the
device, sky filename, lighting cache key (`null` if unused) and native optics availability
as well as the quality setting. These are configuration checks, not asset hashes
or proof of identical pixels. Keep the same assets, camera cadence and clock;
validate fixed poses across machines before combining results. If inputs must
be byte-identical, compare recorded sensor packets in open-loop tests. A shared
rendering host reduces variation for live policies but cannot guarantee identical
inputs once their actions diverge.

For a Linux CPU baseline, use `MUJOCO_GL=osmesa EOW_RENDERER=classic ./quickstart`.
For a separate GPU track, pin Filament quality and verify that all machines can
sustain it. The profile reports the Classic context when initialized, including
for depth; `classic_device` is the OpenGL renderer string where available on EGL
or OSMesa, **not** the Filament device. EGL can be software. Do not change
resolution, quality or cadence mid-trial to compensate for slow hardware.

| Check before pooling runs | Acceptance criterion |
| --- | --- |
| Replay fixed poses with all cameras | Same intrinsics, dimensions and ticks. Compare RGB and metric depth separately, including edges, using predeclared tolerances or exact hashes for strict replay. |
| Repeat a scripted lockstep trial | Match event order and outcomes. Investigate diverging traces before claiming equivalence. |
| Run the complete realtime trial | Report invalid runs separately and check frame delay against the policy budget, not just worker lag. |

### Realistic RGB for training and validation

On a Linux machine with working Vulkan and EGL:

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless \
  EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic ./quickstart
```

This profile uses the same scene materials, HDR environment and baked lighting as
`quality`, with a PBR Neutral sRGB transform to preserve material colors in bright
areas, contact-hardening shadows, and short-range ground-truth ambient occlusion
(GTAO, still a screen-space approximation) with bent normals for specular
occlusion. It uses higher-resolution lamp shadows in the modeled kitchen and drops
the hand-shaped contact overlays. It keeps scene exposure fixed and disables
temporal AA and temporal dithering. Rendering at the native resolution limits cost
compared with the 2× supersampling used by `quality` in some scenes.

On the open tabletop, the `realistic` key light follows the bundled Brown
Photostudio HDR used for reflections. The renderer fits one soft shadow caster
to the brightest 2% above the horizon, weighting panorama samples by solid
angle. The same HDR remains the fill. This replaces the generic sun and two
fill lights; it is a single-source approximation of the studio softboxes, not a
calibrated multi-light rig. Rooms retain their existing lights and bakes. To
check the light and reflection directions and generate a same-pose image pair:

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament \
  uv run pytest -q tests/test_studio_lighting.py --basetemp out/studio-light-test
```

The test saves `studio-lighting-ab.png` under `out/studio-light-test/`. For
fixed-tick sensor comparisons across hosts, see [RGB-D validation](rgbd-validation.md).

The profile does not change physics, camera calibration, capture ticks, or Classic
metric depth. Precompute and pin lighting assets when training; do not mix this
profile with `quality`, `fast` or `classic` in a fixed-profile evaluation. Treat CPU
Vulkan as another candidate for fixed-scene rendering, not a realtime guarantee or
proof of GPU-equivalent pixels. For exact observations, replay the same recorded
sensor frames: separate runs can differ slightly even on the same device. To test
an installed renderer with a moving, depth-checked target, run
`EOW_RENDERER=filament uv run pytest -q tests/test_render.py -k realistic`.

This is rasterized PBR, not Isaac Sim RTX or path tracing. RGB-only decorations and
approximations for reflections, glass, and liquid can disagree with depth. Validate
the visual domain against matched real or path-traced views before drawing any
sim-to-real conclusions.

The first picture of a street takes a few seconds, because its textures move to the GPU. The picture of the sky, 6.5 MB, is downloaded once.

`./quickstart` uses the classic renderer, so that it runs everywhere. Put `EOW_RENDERER=filament` in front of it to see the same test with textures and shadows.

On a Mac, macOS lets only the main thread open the graphics processor. `eow serve`, `eow mcp` and the Python library take care of that. If your own program draws from another thread while the main thread is blocked, EmbodiedOSWorld logs a warning and draws with the classic renderer.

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

## How fast it runs {#speed}

Warm external RGB pictures per second at 640 × 480 pixels (Filament: `quality`).
This is not a full RGB-D episode rate.

| Scene | Mac M3, Filament | Mac M3, classic | NVIDIA GB10, Filament |
| --- | --- | --- | --- |
| Tabletop | 72 | 368 | 101 |
| Modeled kitchen | 73 | 86 | 101 |
| Apartment | 64 | 251 | 88 |
| Patio | 123 | 241 | 147 |
| Indoors to outdoors | 79 | 213 | 95 |
| Factory | 249 | 265 | 186 |
| Library | 101 | 36 | 157 |
| Street and office | 39 | 7 | 64 |

The first picture takes longer, because meshes and textures move to the graphics processor. On the Mac that is 12 seconds for the street and 5 seconds or less for the others. After that, physics is the smaller part: on the Mac the street runs 3 times faster than real time, and the tabletop 60 times.

Measure your own computer. The scenes download their models the first time.

```sh
EOW_RENDERER=filament uv run python scripts/measure_speed.py
EOW_RENDERER=filament uv run python scripts/measure_speed.py "Street and office"
```

To include RGB and depth for the default cameras (external plus wrist or
head where present), add `--rgbd`, e.g. `uv run python scripts/measure_speed.py --rgbd Tabletop`.
The script reports the first set separately, then measures 60 sets with one
physics step each. The p95 is the 57th shortest interval. This serial test
omits transport, video encoding and client work. Check a [realtime episode](world.md)
on the same machine before relying on a deadline.

Scenes with many parts, such as the street and the library, are faster with Filament. Small rooms are faster with the classic renderer. If drawing is too slow, set `EOW_RENDER_QUALITY=fast` or ask for fewer pictures.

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
use a bake.

## Bake the light

Fetch the [textured assets](kitchen-assets.md) and install Blender 4.x
on `PATH` or set `EOW_BLENDER_PYTHON` to Python with `bpy`.
Verify [optional maps](#assets) and precompute TIAGo lighting.

```sh
uv run python -m embodiedosworld.downloads.fetch_render
uv run python -m scripts.bake_kitchen --robot tiago
```

The first uncached quality draw tries a CPU bake (32 samples, seed 23).
Set `EOW_LIGHT_CACHE` to override `third_party/kitchen/render/lighting/`.
Static layout, materials, sampling and lighting determine the key.
`EOW_AUTO_BAKE=0` reuses existing bakes only. Missing bakes fall back to
outdoor lighting. A missing park HDR may trigger a download to the block cache.
That copy can supply the sky, but the bake needs the render asset in place.
If the download fails, the bundled panorama substitutes for the park.
Supported Cycles builds accept `--device CUDA`, `OPTIX`, `HIP` or `METAL`.

Render one frame of a recording with [offline replay](replay.md).

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

## Bake the apartment, patio and connected scenes

This needs Linux, a Vulkan GPU and Blender 4.0.2.

```sh
uv run python -m embodiedosworld.downloads.fetch_render
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for scene in apartment patio connected; do
  uv run python -m scripts.bake_kitchen --scene "$scene"
done
```

The pictures of robots and scenes on this site are Cycles renders. Make one yourself with `uv run python scripts/render_gallery.py apartment out/gallery --device CUDA`.

## Assets

[Poly Haven](https://polyhaven.com/license) supplies bundled
[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02)
and [Wood Table 001](https://polyhaven.com/a/wood_table_001) maps (1K, CC0).
The [fetcher](../src/embodiedosworld/downloads/fetch_render.py) verifies additional CC0 files
by length and SHA-256.

| Asset | Download | Use |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | Outdoor lighting, window and Cycles environment |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | Brushed steel roughness and OpenGL normals |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | Coated steel detail adapted for enamel and scaled roughness for smoked glass |

See the [ambientCG CC0 notice](https://docs.ambientcg.com/license/) and the
[kitchen attribution and modifications](kitchen-assets.md#attribution-and-modifications).
The kitchen credits also apply to the derived lightmaps and interior probes.
