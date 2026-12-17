# Rendering profiles and hardware ray tracing

## Setup {#setup}

| Your computer | Choose | Ray tracing (in development) |
| --- | --- | --- |
| No GPU | `nogpu` | Not available |
| Mac with M1 or M2 | `gpu-pbr` | Not available |
| Mac with M3 or later | `gpu-pbr` | `metal-rt` |
| Linux with a Vulkan GPU | `gpu-pbr` | `vulkan-rt`, or `ovrtx` on NVIDIA RTX |
| Windows with a GPU | `gpu-pbr` | `vulkan-rt` |
| WSL2 | `nogpu`, or `gpu-pbr` if WSLg reaches the GPU | `vulkan-rt` if the probe passes |

`gpu-pbr` draws with Filament on the GPU. `nogpu` draws with Filament on the CPU on Linux and WSL2, and with Classic on macOS and Windows. Follow the [base setup](setup.md) first. Then set the profile and start the program in the same shell.

On macOS, Linux and WSL2:

```sh
export EOW_RENDER_PROFILE=gpu-pbr
eosworld quickstart
```

On Windows, in PowerShell:

```powershell
$env:EOW_RENDER_PROFILE = "gpu-pbr"
eosworld quickstart
```

For ray tracing, build or install the [backend](#backend-details) once and name it:

```sh
export EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt
eosworld quickstart
```

On WSL2 with `gpu-pbr`, also set `EOW_FILAMENT_API=opengl`.

On Ubuntu and WSL2, `nogpu` needs two packages:

```sh
sudo apt-get install -y mesa-vulkan-drivers libosmesa6
```

The first one contains lavapipe, a Vulkan driver that runs on the CPU. Without it, `nogpu` draws with Classic. The second one draws the depth images. `nogpu` never uses a GPU. If you set `VK_DRIVER_FILES` or `VK_ICD_FILENAMES` yourself, it keeps your setting. On Windows, `nogpu` needs Mesa software OpenGL.

## Choose a level {#levels}

![The same kitchen drawn by fast, quality and Cycles](https://embodiedos.world/media/render-levels.jpg)

| Level | Use it for | Avoid it when |
| --- | --- | --- |
| `fast` | Live control, many parallel runs, and first experiments with a vision model | Soft shadows or small contact details matter |
| `quality` | Training and evaluation of vision models, and demonstrations | The frame rate below is too low for your task |
| `classic` | Tests, debugging, and Macs or Windows computers without a GPU | A vision model has to recognize materials or light |
| Ray tracing | Still pictures | You need live pictures or glass |
| Cycles | Pictures and videos for publication | The robot needs the picture during the test |

`classic` is the simple renderer that comes with MuJoCo. It draws mostly plain colors and has its own simple lamps. It also produces the depth images for every level. Without a GPU, the profile `nogpu` draws `fast` on the CPU on Linux, and `classic` on macOS and Windows.

Keep one level for a whole experiment. Pictures from two levels are different inputs for a model. Physics and depth are the same at all three live levels.

```sh
EOW_RENDERER=filament EOW_RENDER_QUALITY=fast eosworld quickstart        # or quality
```

The profile `gpu-fast` selects `fast`, and `gpu-pbr` selects `quality`. The setting `realistic` also draws the same pictures as `quality`, but it stops with an error where `quality` would switch to `classic`.

### What each level draws

| Setting | `fast` | `quality` | `classic` |
| --- | --- | --- | --- |
| Textures and metal | Yes | Yes | Mostly plain colors |
| Light in the room | Sun, lamps, sky and bounced light | Same as `fast` | Simple lamps |
| Anti-aliasing | FXAA | 4× MSAA and FXAA | No |
| Sun shadows | Hard, 1024 pixels | Soft, 2048 pixels, or 1024 in rooms with ceiling lamps | No |
| Lamp shadows | No | Yes | No |
| Ambient occlusion | No | Within 0.14 m | No |
| Glass that bends light | No | In the kitchen | No |

### How fast it is

The tables on this page and in [How fast it runs](rendering.md#speed) come from these computers:

| Computer | Processor | Graphics | Memory | System |
| --- | --- | --- | --- | --- |
| Apple M3 | MacBook Air, 8 cores | Built in, 10 cores, Metal | 16 GB, shared | macOS 27 |
| GeForce RTX 2060 | AMD Ryzen 5 7600X, 6 cores | 6 GB, Vulkan, driver 580.95.05 | 32 GB | Debian 13 |
| DGX Spark | GB10, 20 cores | Built in, Vulkan, driver 580.196.07 | 128 GB, shared | Ubuntu 24.04 |

Franka Panda is the robot in the tabletop, kitchen and apartment, TIAGo in the library and on the street.

One set is color and depth from both cameras of the robot at 640 × 480. The table shows measured sets per second. All computers used their GPU, also for `classic`.

| Computer | Level | Tabletop | Modeled kitchen | Apartment | Library | Street and office |
| --- | --- | --- | --- | --- | --- | --- |
| Apple M3 | `fast` | 61 | 41 | 53 | 29 | 16 |
| Apple M3 | `quality` | 45 | 30 | 39 | 25 | 17 |
| Apple M3 | `classic` | 93 | 30 | 83 | 14 | 3 |
| GeForce RTX 2060 | `fast` | 127 | 98 | 114 | 93 | 46 |
| GeForce RTX 2060 | `quality` | 116 | 63 | 79 | 82 | 42 |
| GeForce RTX 2060 | `classic` | 554 | 360 | 468 | 250 | 109 |
| DGX Spark (GB10) | `fast` | 62 | 48 | 75 | 64 | 36 |
| DGX Spark (GB10) | `quality` | 61 | 45 | 52 | 57 | 30 |
| DGX Spark (GB10) | `classic` | 640 | 422 | 569 | 283 | 91 |

A robot camera usually needs 10 to 30 sets per second. The result depends on the scene, the driver and other programs, and can differ by a factor of two on the same computer. Measure your own computer:

```sh
EOW_RENDERER=filament EOW_RENDER_QUALITY=fast eosworld run -m scripts.measure_speed --rgbd
```

The first picture takes longer, because the program builds the shapes, calculates the light in the room and moves the textures to the GPU. With Filament at `quality`, the street takes about 20 s on the Apple M3 and on the computer with the GeForce RTX 2060, and the library 7 s on the Apple M3. On a Mac, choose `fast` rather than `classic` for large scenes.

## Check what ran

```sh
eosworld render-capabilities
```

This probes hardware RT, not the renderer used by a running camera. To require a particular backend, use `eosworld render-capabilities --backend metal-rt --require raytrace` (or `vulkan-rt` or `ovrtx`). An unavailable backend exits with status 2 when `--require raytrace` is set. For the offline profile, add `--profile pathtrace-reference`.

After a camera capture, inspect its actual renderer:

```python
sim.camera.capture()
print(sim.camera.render_profile())
```

Check `rgb`, `depth`, `profile`, `filament_device` and `classic_device`. Filament prints the name of the GPU when it starts, for example `[Apple M3]`. RT reports `backend`. A successful probe covers its small fixture, not every scene. An explicit profile overrides `EOW_RENDERER` and `EOW_RENDER_QUALITY`; an explicit RT backend fails rather than switching renderers.

## What works today

| Backend | Tested on | Result |
| --- | --- | --- |
| Metal RT | Apple M3 | Draws RGB-D with textures, soft shadows, reflections and up to four bounces. It traces 64 samples per pixel and denoises them. A 640 × 480 picture takes about 0.4 s on the tabletop and 2.3 s in the apartment, so it is for still pictures, not for live views. Glass and glowing textures are not supported yet, so the modeled kitchen, the library and the street are refused. |
| Vulkan RT | Not tested on a GPU | Uses the same method as Metal RT, but the shader has not been compiled or run yet. |
| OVRTX | GeForce RTX 2060, Linux | Draws the tabletop, the apartment and the modeled kitchen, with textures and glass. In its real-time mode, a 640 × 480 picture takes about 0.1 s. In path tracing mode it takes 5 to 9 s. |

![The tabletop and the apartment in Cycles, Metal RT and OVRTX](https://embodiedos.world/media/ray-tracing.jpg)

From left to right: Cycles as the reference, Metal RT, and OVRTX in path tracing mode. All three read the same UsdLux lights and use the same camera and scene state.

Use Filament for training and evaluation images. Use Cycles for pictures and videos.
See [Filament lighting and its limits](rendering.md#lighting).

## Backend details

Filament, Cycles, the portable ray tracers, and OVRTX share one USD stage for geometry, materials, and lights. Classic uses MuJoCo’s own renderer for depth and as the last RGB fallback. It reads the MuJoCo model rather than the USD stage.

`gpu-fast` selects Filament fast RGB; `gpu-pbr` selects Filament PBR RGB. Both use Classic depth. `nogpu` uses CPU Filament fast RGB with Classic depth on Linux when lavapipe is available. Otherwise, it uses software Classic RGB-D. `realtime-rt` uses the selected RT backend for RGB-D. `pathtrace-reference` uses OVRTX PathTracing at 32 samples per pixel in lockstep.

Automatic RT discovery tries Metal RT on Apple Silicon, OVRTX then Vulkan RT on native Linux, and Vulkan RT on Windows or WSL. OVRTX is not supported under WSL.

### Metal RT (macOS)

This backend requires Apple Silicon with [Apple GPU family 9 hardware ray tracing](https://developer.apple.com/videos/play/tech-talks/111375/) (M3 class or later), macOS 14 or later, and Xcode command-line tools. Build the optional framework integration:

```sh
eosworld run -m embodiedosworld.rendering.metal_rt_backend --build
eosworld render-capabilities --backend metal-rt --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt eosworld quickstart
```

Apple's earlier GPU families still have the ordinary raster/software paths where those drivers work; they are not accepted as hardware Metal RT.

### Vulkan RT (Linux, Windows, and eligible WSL)

Install a vendor driver and a Vulkan SDK with CMake, a C++ toolchain and shader compiler. The runtime needs [Vulkan acceleration structures and ray queries](https://docs.vulkan.org/guide/latest/extensions/ray_tracing.html) on a hardware device. Build and probe the optional backend:

```sh
cmake -S src/embodiedosworld/rendering/vulkan_rt -B build/vulkan-rt
cmake --build build/vulkan-rt --config Release
eosworld render-capabilities --backend vulkan-rt --require raytrace
```

On Linux run `EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=vulkan-rt eosworld quickstart`. On Windows, set `$env:EOW_RENDER_PROFILE = "realtime-rt"` and `$env:EOW_RT_BACKEND = "vulkan-rt"` before `eosworld quickstart`. For an out-of-tree build, set `EOW_VULKAN_RT_LIBRARY` and `EOW_VULKAN_RT_SHADER` to the native library and compiled shader respectively.

WSL2 CPU mode uses `EOW_RENDER_PROFILE=nogpu` and the two packages above. For GPU rasterization in WSL, install a host driver that supports [WSLg virtual GPU OpenGL](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps); Filament defaults to OpenGL in WSL, or set `EOW_FILAMENT_API=opengl` explicitly. Check that the renderer is the actual virtual GPU rather than Mesa software rendering. GPU OpenGL or CUDA in WSL does **not** establish Vulkan RT support. Only use `vulkan-rt` if the Vulkan probe succeeds. If it does not, use a raster profile or run Vulkan RT on the Windows or native Linux host.

### NVIDIA OVRTX (native Linux only)

Check [NVIDIA's hardware and driver requirements for OVRTX 0.7](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html). Only install the SDK on the machine where you intend to use it:

```sh
uv tool install --reinstall --with ovrtx==0.7.0.1794596436 --with ovstage==0.4.0.1794520352 \
  https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
eosworld render-capabilities --backend ovrtx --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx eosworld quickstart
```

A first draw can spend minutes compiling shaders. Installing again without the two `--with` removes these packages. For offline reference captures, select `EOW_RENDER_PROFILE=pathtrace-reference EOW_RT_BACKEND=ovrtx` and use the lockstep worker or Python camera API. This reference uses OVRTX PathTracing, not the real-time denoised rendering mode.

## Compare experiments

Fix the **profile and actual backend**, scene, camera timing, resolution, and clock mode. Keep device, driver and render settings with the result. The backends read the same UsdLux lights but use different shading and sampling; matching the `realtime-rt` profile across two backends does not make their images interchangeable. Neither passing a probe nor selecting `realtime-rt` guarantees a deadline.

For controlled throughput measurements use [`eosworld serve`](connect.md) with `--no-observer-video` to exclude drawing and encoding the observer view without changing agent-visible frames. Run the same episode and compare observation lag, throughput and image/depth parity separately. Missing support or an unsupported scene must fail explicitly. A rendered probe applies to its small fixture, not to every scene or camera stack.
