# Qualifying hardware RTX RGB-D

The `realtime-rt` profile is for model-facing observations. Test the backend that the policy actually reads, not a viewport or a screenshot. An NVIDIA device name in an environment variable or a successful CUDA probe alone is not proof that the sampled RGB-D used hardware ray tracing.

## Run the qualification

The default suite executes CPU-only dispatch and negative controls without installing the proprietary renderer:

```sh
uv run --locked pytest -q tests/test_rt_observations.py
```

For native qualification use a supported NVIDIA RTX device and driver, the compatible OVRTX and OVStage packages documented in [Rendering](rendering.md), and a non-sandboxed GPU host. See [NVIDIA's hardware requirements](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html) and [Python setup notes](https://nvidia-omniverse.github.io/ovrtx/0.7.0/python_api/getting_started.html). Opting into this test does **not** skip initialization or rendering failures:

```sh
NVIDIA_OMNIVERSE_PRODUCT_TELEMETRY_DISABLED=1 EOW_TEST_HARDWARE_RT=1 \
  uv run --locked pytest -q -s tests/test_rt_observations.py -k physical_rt
```

Keep the printed resolved provenance and the host driver release with the run. The reported CUDA driver API version is not the same as the NVIDIA display/compute driver release. The qualification checks the native API, effective RTX mode, actual device details and paired native RGB and axial depth on an opaque colored slab moving in front of a differently colored background at two simulation samples. Off-axis samples reject treating Euclidean range as axial distance. The test also checks calibrated world-space backprojection, stable intrinsics/extrinsics, a retained prior observation, and that capturing does not itself advance physics. The default fake-renderer tests cover no fallback, malformed output refusal, missing-depth normalization, and acquisition tick/calibration across MCP and gRPC serialization. They also check that real-time trial warmup never switches strict RTX to the Classic capture pipeline. CPU doubles do not provide native RTX evidence.

## Scene boundaries and throughput

Qualify your actual authored scene separately. Do not infer support for all stock scenes from an opaque primitive fixture. In particular, existing Filament scenes can contain generated/baked studio geometry, scene and material textures, transparent glass, flex cloth, and a dynamic liquid surface. These are separate scene-translation features with different acceptance tests. Unsupported features must be reported, not silently omitted in a benchmark run or replaced with Classic RGB or depth. Keep a simple opaque scene as an admission control and add held-out scenes for every feature you rely on.

For a matched device comparison, use [fixed-state RGB-D validation](rgbd-validation.md) with predeclared sensor tolerances. Record resolved device, API, driver and renderer versions, scene/state digests, resolution and camera profile. RTPT keeps temporal history per render product, so match the warmup and capture order as part of the protocol. A visual pass on one fixture does not prove accuracy against real sensors, byte equality with other devices, or score equivalence across rendering profiles. Treat different observation profiles as different experimental conditions.

Measure first-frame initialization separately. Report median/p95 latency and dropped frames after warmup for all policy-facing views at the intended cadence. Report GPU render, synchronization/readback and serialization separately where available; report model inference and end-to-end observation-to-action delay rather than inferring real-time operation from a single successful frame.
