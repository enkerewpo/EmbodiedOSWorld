# Rendering profiles and hardware ray tracing

Use the [ordinary quick start](setup.md) first. It does not install an RTX runtime and does not require an NVIDIA GPU. If you do not set `EOW_RENDER_PROFILE`, the old renderer and quality settings keep their existing meanings.

| `EOW_RENDER_PROFILE` | RGB | Depth | Use it for |
| --- | --- | --- | --- |
| `nogpu` | MuJoCo Classic, software OpenGL | MuJoCo Classic | A fixed CPU-rendered baseline. On Linux install OSMesa. Windows needs working Mesa software OpenGL; on macOS the software context must be available. |
| `gpu-fast` | Filament, fast raster profile | MuJoCo Classic | More throughput with lighter graphics settings. |
| `gpu-pbr` | Filament, realistic PBR raster profile | MuJoCo Classic | Higher-quality raster RGB without mandatory RTX hardware. |
| `realtime-rt` | NVIDIA OVRTX real-time path tracing | OVRTX axial depth | Optional hardware-ray-traced observations on a supported NVIDIA Linux host. |

An explicit profile takes precedence over `EOW_RENDERER` and `EOW_RENDER_QUALITY`. It does not silently substitute another renderer. The two Filament profiles specify an algorithm, not a throughput guarantee: check the recorded device before claiming GPU acceleration. Set profile variables **before** starting Python or the worker. For PowerShell use `$env:EOW_RENDER_PROFILE = "nogpu"`.

All four profiles must be treated as different observations for research. To compare systems, use the same profile, resolution, scene, camera timing and clock mode. Record the actual renderer and driver. Qualification on one GPU does not establish RGB equality on another GPU or with a software renderer. The name `realtime-rt` describes the rendering mode; only a measured run can establish whether it meets a real-time deadline.

## Optional RTX setup (Linux)

Check [NVIDIA's hardware and driver requirements for OVRTX 0.7](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html). Our first integration is for Linux only. We do not currently provide an AMD, Intel, Metal or direct OptiX RT backend. Ordinary macOS and Windows users can still use the existing Classic or Filament paths where available.

From your checkout, install the optional SDK only on the RTX machine and run the draw probe:

```sh
uv sync --locked
uv pip install ovrtx==0.7.0.1794596436 ovstage==0.4.0.1794520352
uv run --locked eow render-capabilities --require raytrace
```

A bare `render-capabilities` reports a JSON result even if RT is unavailable. With `--require raytrace` it exits with status 2 if no backend passed. A successful report means the backend completed a small RGB-D draw, not just that Python imported it. `EOW_RT_BACKEND=auto` selects only an eligible backend; `--backend ovrtx` probes that backend explicitly. The first draw can spend several minutes compiling the shaders. Running `uv sync` again can remove the manually installed optional packages; reinstall them if the probe then reports that they are missing.

The initial renderer translates rigid meshes and standard PBR materials. It uses a retained HDR environment, not the Filament light rigs or baked lightmaps. Dynamic liquid and flex geometry are rejected; glass and other sensor-specific optics need their own qualification. See [the hardware RGB-D acceptance checks](rt-validation.md) before studying rendering equivalence or latency.

Run the scored first episode with that profile:

```sh
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx ./quickstart
```

For a targeted experiment, use the same variables with [the worker command](connect.md). To measure the sensor path without drawing or encoding an unrelated observer camera, add `--no-observer-video` to `eow serve`. This leaves agent-visible sensor frames unchanged. Missing packages, a failed draw, or an unsupported scene must produce an explicit failure, not a rasterized score labeled RT. Check `result.json` and the worker logs before treating a run as comparable.
