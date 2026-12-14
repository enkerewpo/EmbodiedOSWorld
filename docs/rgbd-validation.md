# Fixed-state RGB-D comparability check

Use this check to measure whether two render paths agree at **the same physical state and camera calibration**. A pass applies to the supplied image pair, not all scenes, other cameras, dynamic rollouts, renderer equivalence, or score comparability for pixel-driven agents.

## 1. Declare tolerances before capturing

Save a limits file with all six fields. This is an illustrative strict starting point, **not an endorsed benchmark threshold**:

```json
{
  "rgb_absolute": 2,
  "max_bad_rgb_fraction": 0.0,
  "depth_absolute_m": 0.005,
  "max_bad_depth_fraction": 0.0,
  "max_depth_mask_mismatch_fraction": 0.0,
  "min_joint_depth_fraction": 0.9
}
```

Set limits from what changes the scientific conclusion. For example, choose the acceptable depth error for the smallest manipulated object, and calibrate RGB limits against a held-out set of frames and the intended visual policy. Record these limits and sample IDs before evaluating a candidate device. Do not tune limits until the candidate passes.

## 2. Export paired observations

On each system, select the same scene and assets, deterministic initial condition and control tick, physical state, and camera. Use the same explicit observation profile on both systems rather than allowing automatic fallback. For a Classic reference on one system and a Classic candidate on another:

```sh
# Reference machine
EOW_RENDERER=classic uv run --locked python scripts/capture_rgbd.py out/reference --ticks 0 200 400

# Candidate machine
EOW_RENDERER=classic uv run --locked python scripts/capture_rgbd.py out/candidate --ticks 0 200 400
```

Transfer both output folders to the comparison machine. The command defaults to the Panda tabletop scene; use `--scene modeled-kitchen` or a scene JSON path to check a different fixture. `--ticks 0` captures only the initialized scene without taking a simulation step. RGB and depth at each tick are captured without stepping between them. `index.json` maps capture filenames to ticks and cameras.

The script hashes the compiled MuJoCo model and the integration-state vector, not the scene path. A compiler or dependency build may produce a different model digest from equivalent source files. Treat it as a blocked comparison rather than overriding its provenance. Use matching builds and inputs if the protocol requires exact identity. An MJB digest does not fingerprint external renderer-only resources such as baked lighting; pin and record those separately when they are used.

For custom fixtures, use the same capture rules and export through the library API:

```python
from embodiedosworld.validation.rgbd import save_observation

save_observation(
    "reference.npz",
    rgb=rgb,                         # H×W×3 uint8, RGB channel order
    depth_m=depth_m,                 # H×W float32/64, optical-axis depth in meters
    intrinsics=K,                    # 3×3 K for these exact output pixels
    world_from_camera=T_world_cam,   # 4×4, optical camera (+X right, +Y down, +Z forward)
    scene_id=scene_id,
    camera_id=camera_id,
    scene_sha256=scene_sha256,
    state_sha256=state_sha256,
    provenance={
        "renderer": renderer,
        "render_profile": render_profile,
        "mujoco_version": mujoco_version,
        "revision": revision,
    },
)
```

Keep depth in the declared unit and convention; do not substitute raw depth-buffer values or Euclidean range. Use zero or NaN for invalid samples. Use the same documented hash recipe on both systems: the scene digest must cover the effective scene description and referenced assets, and the state digest must cover the canonical physical state at capture (including mutable scene inputs and simulation time). Do not hash filenames alone or copy metadata from one system to the other. Record actual graphics backend, device, graphics driver and settings in provenance when known. Files are versioned, pickle-free NPZ with sorted JSON provenance; saving does not overwrite an existing capture.

## 3. Compare and retain the JSON result

```sh
uv run --locked python -m embodiedosworld.validation.rgbd \
  out/reference/00000200-external.npz out/candidate/00000200-external.npz \
  --tolerances limits.json
```

- **Exact match required:** scene ID and digest, state digest, camera ID, image dimensions, intrinsic matrix, camera pose and observation profile. Any mismatch blocks pixel comparison. No resize, realignment, or recalibration is performed.
- **RGB error:** a pixel is bad if any channel differs by more than `rgb_absolute` intensity codes on the 0–255 scale. The denominator is all pixels.
- **Depth error:** a pixel is bad if its absolute depth difference exceeds `depth_absolute_m`; the denominator is pixels where both captures have valid depth. The validity-mask mismatch fraction and minimum jointly valid fraction use all pixels. Two missing depth values do not establish agreement.
- **Exit 0:** this sample passes. **Exit 1:** this sample exceeds tolerance. **Exit 2:** invalid/missing input, incompatible capture, or insufficient depth coverage. The report distinguishes these reasons.

For a hardware claim, pair a predeclared suite with actual CPU and GPU runs, including occlusion boundaries, shadowed/moving objects, and every camera and mode used by the policy. Retain mismatches and insufficient-evidence cases in the audit. Compare benchmark success and scheduling metrics in separate fixed-protocol rollouts; timing from a renderer or fixed-pose pixel agreement is not evidence for those metrics. Viewer-only adaptive quality should not alter benchmark observations.
