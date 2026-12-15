# Rendering profiles and hardware ray tracing

Start with the [ordinary quick start](setup.md). It does not install an RTX runtime, build native ray-tracing components, or require an NVIDIA GPU. If you leave `EOW_RENDER_PROFILE` unset, the old renderer and quality settings keep their existing behavior.

| `EOW_RENDER_PROFILE` | RGB and depth | Intended use |
| --- | --- | --- |
| `nogpu` | Classic RGB-D with software OpenGL | A fixed CPU-rendered baseline. Linux and WSL use OSMesa; macOS requires a software context and Windows requires Mesa software OpenGL. |
| `gpu-fast` | Filament fast raster RGB and Classic depth | A lower-cost raster profile. |
| `gpu-pbr` | Filament realistic PBR raster RGB and Classic depth | Higher-quality raster observations, not hardware ray tracing. |
| `realtime-rt` | A hardware ray-traced RGB-D backend | Interactive experiments on a supported driver and GPU. |
| `pathtrace-reference` | OVRTX offline PathTracing RGB-D | A fixed 32-samples-per-pixel reference. Use lockstep, not `--clock realtime`. |

An explicit profile takes precedence over `EOW_RENDERER` and `EOW_RENDER_QUALITY`. It does not silently change algorithms. The names of the two Filament profiles do not prove acceleration: inspect the renderer's actual device. Set the variables **before** starting Python or the worker. In PowerShell, use syntax like `$env:EOW_RENDER_PROFILE = "nogpu"`.

On Linux and Windows, explicit `nogpu` leaves a CPU available for simulation where possible and caps the default llvmpipe worker count at eight. Set `LP_NUM_THREADS` before launch to override that count.

## Find a ray-tracing backend

From the repository root, install the desired backend below, then run:

```sh
uv run --locked eow render-capabilities --require raytrace
```

This reports accepted backends, attempted probes and the selected backend as JSON. Without `--require raytrace`, the command still reports an unavailable result; with it, that result exits with status 2. Each probe must complete a small native RGB-D draw. A Python import, a graphics loader, a GPU's marketing name and an advertised driver extension alone are insufficient. For the offline profile, add `--profile pathtrace-reference`.

For `EOW_RT_BACKEND=auto`, discovery tries **Metal RT** on Apple Silicon, **OVRTX then Vulkan RT** on native Linux, and **Vulkan RT** on Windows or WSL. On WSL, OVRTX is not a supported deployment of this integration. Specify an exact backend for research (or `--backend` for the probe); a failed explicit request will not try a different renderer.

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
