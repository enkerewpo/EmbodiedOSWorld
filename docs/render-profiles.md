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

`nogpu` is the Classic renderer and `gpu-pbr` is Filament. Follow the [base setup](setup.md) first. Then set the profile and start the program in the same shell.

On macOS, Linux and WSL2:

```sh
export EOW_RENDER_PROFILE=gpu-pbr
./quickstart
```

On Windows, in PowerShell:

```powershell
$env:EOW_RENDER_PROFILE = "gpu-pbr"
./quickstart.cmd
```

For ray tracing, build or install the [backend](#backend-details) once and name it:

```sh
export EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt
./quickstart
```

On WSL2 with `gpu-pbr`, also set `EOW_FILAMENT_API=opengl`. `nogpu` needs OSMesa on Linux and WSL2, a software context on macOS, or Mesa software OpenGL on Windows.

## Check what ran

```sh
uv run --locked eow render-capabilities
```

This probes hardware RT, not the renderer used by a running camera. To require a particular backend, use `eow render-capabilities --backend metal-rt --require raytrace` (or `vulkan-rt` or `ovrtx`). An unavailable backend exits with status 2 when `--require raytrace` is set. For the offline profile, add `--profile pathtrace-reference`.

After a camera capture, inspect its actual renderer:

```python
sim.camera.capture()
print(sim.camera.render_profile())
```

Check `rgb`, `depth`, `profile` and `classic_device`. Filament prints the name of the GPU when it starts, for example `[Apple M3]`. RT reports `backend`. A successful probe covers its small fixture, not every scene. An explicit profile overrides `EOW_RENDERER` and `EOW_RENDER_QUALITY`; an explicit RT backend fails rather than switching renderers.

## What works today

| Backend | Tested on | Result |
| --- | --- | --- |
| Metal RT | Apple M3 | Draws RGB-D with textures, soft shadows, reflections and up to four bounces. It traces 64 samples per pixel and denoises them. A 640 × 480 picture takes about 0.4 s on the tabletop and 2.3 s in the apartment, so it is for still pictures, not for live views. Glass and glowing textures are not supported yet, so the modeled kitchen, the library and the street are refused. |
| Vulkan RT | Not tested on a GPU | Uses the same method as Metal RT, but the shader has not been compiled or run yet. |
| OVRTX | GeForce RTX 2060, Linux | Draws the tabletop, the apartment and the modeled kitchen, with textures and glass. In its real-time mode, a 640 × 480 picture takes about 0.1 s. In path tracing mode it takes 5 to 9 s. |

![The tabletop and the apartment in Cycles, Metal RT and OVRTX](media/ray-tracing.jpg)

From left to right: Cycles as the reference, Metal RT, and OVRTX in path tracing mode. All three use the same lights, camera and scene state.

Use Filament for training and evaluation images. Use Cycles for pictures and videos.
See [Filament lighting and its limits](rendering.md#lighting).

## Backend details

`gpu-fast` selects Filament fast RGB; `gpu-pbr` selects Filament PBR RGB. Both use Classic depth. `nogpu` uses software Classic RGB-D. `realtime-rt` uses the selected RT backend for RGB-D. `pathtrace-reference` uses OVRTX PathTracing at 32 samples per pixel in lockstep.

Automatic RT discovery tries Metal RT on Apple Silicon, OVRTX then Vulkan RT on native Linux, and Vulkan RT on Windows or WSL. OVRTX is not supported under WSL.

### Metal RT (macOS)

This backend requires Apple Silicon with [Apple GPU family 9 hardware ray tracing](https://developer.apple.com/videos/play/tech-talks/111375/) (M3 class or later), macOS 14 or later, and Xcode command-line tools. Build the optional framework integration:

```sh
uv run --locked python -m embodiedosworld.rendering.metal_rt_backend --build
uv run --locked eow render-capabilities --backend metal-rt --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt ./quickstart
```

Apple's earlier GPU families still have the ordinary raster/software paths where those drivers work; they are not accepted as hardware Metal RT.

### Vulkan RT (Linux, Windows, and eligible WSL)

Install a vendor driver and a Vulkan SDK with CMake, a C++ toolchain and shader compiler. The runtime needs [Vulkan acceleration structures and ray queries](https://docs.vulkan.org/guide/latest/extensions/ray_tracing.html) on a hardware device. Build and probe the optional backend:

```sh
cmake -S src/embodiedosworld/rendering/vulkan_rt -B build/vulkan-rt
cmake --build build/vulkan-rt --config Release
uv run --locked eow render-capabilities --backend vulkan-rt --require raytrace
```

On Linux run `EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=vulkan-rt ./quickstart`. On Windows, set `$env:EOW_RENDER_PROFILE = "realtime-rt"` and `$env:EOW_RT_BACKEND = "vulkan-rt"` before `./quickstart.cmd`. For an out-of-tree build, set `EOW_VULKAN_RT_LIBRARY` and `EOW_VULKAN_RT_SHADER` to the native library and compiled shader respectively.

WSL2 CPU mode uses `EOW_RENDER_PROFILE=nogpu` and Linux `libosmesa6`. For GPU rasterization in WSL, install a host driver that supports [WSLg virtual GPU OpenGL](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps); Filament defaults to OpenGL in WSL, or set `EOW_FILAMENT_API=opengl` explicitly. Check that the renderer is the actual virtual GPU rather than Mesa software rendering. GPU OpenGL or CUDA in WSL does **not** establish Vulkan RT support. Only use `vulkan-rt` if the Vulkan probe succeeds. If it does not, use a raster profile or run Vulkan RT on the Windows or native Linux host.

### NVIDIA OVRTX (native Linux only)

Check [NVIDIA's hardware and driver requirements for OVRTX 0.7](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html). Only install the SDK on the machine where you intend to use it:

```sh
uv sync --locked
uv pip install ovrtx==0.7.0.1794596436 ovstage==0.4.0.1794520352
uv run --locked eow render-capabilities --backend ovrtx --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx ./quickstart
```

A first draw can spend minutes compiling shaders. Running `uv sync` again may remove manually installed optional packages. For offline reference captures, select `EOW_RENDER_PROFILE=pathtrace-reference EOW_RT_BACKEND=ovrtx` and use the lockstep worker or Python camera API. This reference uses OVRTX PathTracing, not the real-time denoised rendering mode.

## Compare experiments

Fix the **profile and actual backend**, scene, camera timing, resolution, and clock mode. Keep device, driver and render settings with the result. The backends can use different lighting, shading and sampling; matching the `realtime-rt` profile across two backends does not make their images interchangeable. Neither passing a probe nor selecting `realtime-rt` guarantees a deadline.

For controlled throughput measurements use [`eow serve`](connect.md) with `--no-observer-video` to exclude drawing and encoding the observer view without changing agent-visible frames. Run the same episode and compare observation lag, throughput and image/depth parity separately. Missing support or an unsupported scene must fail explicitly. A rendered probe applies to its small fixture, not to every scene or camera stack.
