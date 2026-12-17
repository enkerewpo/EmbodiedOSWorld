# Rendering

The renderer changes images, not physics. See [which level to choose](render-profiles.md#levels) for quality and speed, set it with the [setup table](render-profiles.md#setup), then check which backend actually ran.

| Renderer | Images | Needs | Use it for |
| --- | --- | --- | --- |
| Classic | Plain colors | Software OpenGL; no GPU needed | Tests and development |
| Filament | Raster RGB with textures, reflections and shadows; Classic depth | A working graphics backend | Training and evaluation images |
| [Metal RT](render-profiles.md#what-works-today) | Experimental RGB-D with textures, soft shadows and up to four bounces | Apple M3 or later; backend probe must pass | Scenes without glass, such as the tabletop and the apartment |
| [Vulkan RT](render-profiles.md#what-works-today) | Experimental RGB-D | Supported Vulkan RT GPU and driver | Compiles on Linux; no physical GPU test yet |
| [NVIDIA OVRTX](render-profiles.md#what-works-today) | Experimental RGB-D; scene translation handles textures and glass | Supported RTX GPU on native Linux | Tested on an RTX 2060; includes offline PathTracing |
| [Cycles](replay.md) | Path tracing | Blender | Pictures and videos |

| Filament | Cycles |
| --- | --- |
| ![TIAGo in the modeled kitchen, drawn in real time](https://embodiedos.world/media/modeled-kitchen.jpg) | ![The same kitchen, path traced](https://embodiedos.world/media/gallery/modeled.jpg) |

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
| Filament quality | `EOW_RENDERER=filament EOW_RENDER_QUALITY=quality` | Native resolution, 4× MSAA, soft shadows and short-range ambient occlusion. |
| Filament quality, no fallback | `EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic` | Same pictures as `quality`. Stops with an error instead of switching to Classic. |

`auto` checks availability, not speed. A nonempty domain override or an explicit
`camera_width` selects Classic even if Filament was requested, except `realistic`,
which fails rather than changing the sensor profile. The worker saves
the resolved profile in `result.json` under `rendering`. For Filament, compare the
device, sky filename and native optics availability
as well as the quality setting. These are configuration checks, not asset hashes
or proof of identical pixels. Keep the same assets, camera cadence and clock;
validate fixed poses across machines before combining results. If inputs must
be byte-identical, compare recorded sensor packets in open-loop tests. A shared
rendering host reduces variation for live policies but cannot guarantee identical
inputs once their actions diverge.

For a Linux CPU baseline, use `EOW_RENDER_PROFILE=nogpu eosworld quickstart`.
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
  EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic eosworld quickstart
```

`realistic` draws the same pictures as `quality` and never falls back to Classic, so every recorded picture comes from Filament. It uses physically based materials, an HDR environment, AgX color, soft shadows and short-range ground-truth ambient occlusion (GTAO, a screen-space approximation). Exposure stays fixed for each scene, and no effect depends on the previous picture.

For fixed-tick sensor comparisons across hosts, see [RGB-D validation](rgbd-validation.md).

The profile does not change physics, camera calibration, capture ticks, or Classic
metric depth. Keep lighting assets fixed when training; do not mix this
profile with `fast` or `classic` in a fixed-profile evaluation. Treat CPU
Vulkan as another candidate for fixed-scene rendering, not a realtime guarantee or
proof of GPU-equivalent pixels. For exact observations, replay the same recorded
sensor frames: separate runs can differ slightly even on the same device. To test
an installed renderer with a moving, depth-checked target, run
`EOW_RENDERER=filament uv run pytest -q tests/test_render.py -k realistic`.

This is rasterized PBR, not Isaac Sim RTX or path tracing. RGB-only decorations and
approximations for reflections, glass, and liquid can disagree with depth. Validate
the visual domain against matched real or path-traced views before drawing any
sim-to-real conclusions.

The first picture of a large scene [takes longer](#speed). The picture of the sky, 6.5 MB, is downloaded once.

`eosworld quickstart` uses Filament if it finds a GPU, and the classic renderer otherwise. Put `EOW_RENDERER=classic` in front of it to choose the classic renderer.

On a Mac, macOS lets only the main thread open the graphics processor. `eosworld serve`, `eosworld mcp` and the Python library take care of that. If your own program draws from another thread while the main thread is blocked, EmbodiedOSWorld logs a warning and draws with the classic renderer.

On Linux with headless Vulkan, EGL and MuJoCo 4.1 Studio, set these
variables before importing MuJoCo. The demo writes four PNGs to `out/panda/`.

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
eosworld run scripts/demo.py --robot panda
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
This is not a full RGB-D episode rate. The Mac is a MacBook Air with M3 and 16 GB of memory, the GB10 is a DGX Spark
([full configuration](render-profiles.md#how-fast-it-is)).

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

The first picture takes longer, because the program builds the shapes and moves them and their textures to the GPU. On the Mac with Filament at `quality`, that is about 20 seconds for the street and 7 seconds for the library. After that, physics is the smaller part: on the same Mac the street runs 3 times faster than real time, and the tabletop 60 times.

Measure your own computer. The scenes download their models the first time.

```sh
EOW_RENDERER=filament eosworld run scripts/measure_speed.py
EOW_RENDERER=filament eosworld run scripts/measure_speed.py "Street and office"
```

To include RGB and depth for the default cameras (external plus wrist or
head where present), add `--rgbd`, e.g. `eosworld run scripts/measure_speed.py --rgbd Tabletop`.
The script reports the first set separately, then measures 60 sets with one
physics step each. The p95 is the 57th shortest interval. This serial test
omits transport, video encoding and client work. Check a [realtime episode](world.md)
on the same machine before relying on a deadline.

Scenes with many parts, such as the street and the library, are faster with Filament. Small rooms are faster with the classic renderer. If drawing is too slow, set `EOW_RENDER_QUALITY=fast` or ask for fewer pictures.

## Lighting

One OpenUSD stage describes the scene's appearance. Geometry uses `UsdGeom.Mesh`
with vertex normals and the `st` texture coordinate primvar. Materials use
`UsdShade`, `UsdPreviewSurface`, and `UsdUVTexture`. A mesh records its MuJoCo
geom ID for rigid motion. MuJoCo links and native mesh parameters use USD
`customData`. MJCF remains the physics description.

Renderer presets use USD variants. Cycles shader features outside
`UsdPreviewSurface` use a native `cycles` render context on the same material.
The small `Part` objects are array views read from USD. They avoid parsing the
stage during a frame and do not define a separate scene.

Scene lights are OpenUSD UsdLux prims: `DistantLight`, `DiskLight`, `RectLight`,
`SphereLight` with `ShapingAPI`, and `DomeLight`. Positions and sizes use meters;
angles use degrees. The dome references the HDR panorama, and shaping can
reference an IES file. Exposure and the AgX look are separate display settings.

Filament, Cycles, the portable ray tracers, and OVRTX read this stage and its lights.
Adapters map fields and units. Blender receives USD mesh arrays and UsdShade
and UsdLux fields through the existing file handoff, since its bundled Python
has no `pxr`.
Classic uses MuJoCo's own renderer for depth and as the last RGB fallback.
It reads the MuJoCo model, not the USD stage.
Filament and the portable ray tracers read rotationally symmetric Type-C IES
files with `TILT=NONE`. Portable RT samples shaping cones into angular tables.

Filament uses the same sun, lamps and AgX color as Cycles, with direct shadows
that follow moving objects.
At startup, it traces rays through the static scene to make one panorama for
bounced light and reflections. Scenes with both indoor and outdoor areas can
look too dark outdoors in the shade, and bounced light does not follow moving objects.

Render one frame of a recording with [offline replay](replay.md).

```sh
eosworld run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

The pictures of robots and scenes on this site are Cycles renders. Make one yourself with `eosworld run scripts/render_gallery.py apartment out/gallery --device CUDA`.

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
