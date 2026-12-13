# Modeled kitchen

<Plate photo="modeled" alt="TIAGo at the island of the modeled kitchen" caption="TIAGo at the island" />

A full kitchen built for this project. Every door, drawer and appliance moves, and the window opens onto a garden. Run the first episode in it.

```sh
./quickstart --kitchen modeled
```

In an episode file, set `"kitchen": "modeled"`. From Python, use `Simulation("tiago", kitchen="modeled")`. Both need the [larger downloads](setup.md#more-examples).

::: details Keep the simple cups and the old scoring
Episodes written for the compact kitchen keep their own cups when you pass `--kitchen modeled`. To get the same table from Python, run `uv run scripts/fetch_kitchen.py --oak-only` and use `Simulation("panda", kitchen="modeled", legacy_objects=True, particles=8)`.
:::

## Build and inspect

With MuJoCo 4.1.0, export fixtures alone before fetching assets.
The final command also writes `tiago.mjb` with the robot and task objects.

```sh
uv sync --frozen
uv run python -m scripts.export_modeled out/modeled/fixtures.xml
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run python -m scripts.export_modeled out/modeled/fixtures.xml \
  --robot tiago
```

Open `fixtures.xml` in MuJoCo. Use the SDK for initial posture, controls
and cameras. The [textured kitchen](kitchen-assets.md) supplies the task
objects and oak texture. Fixtures are local.

## Geometry

The [dimensions](../src/embodiedosworld/scenes/joinery.py) drive collision, depth,
Studio and [Blender](../src/embodiedosworld/rendering/blender_joinery.py). Studio
shades box edges while Blender rounds them, so grazing views can differ.
The 5.60 × 5.90 × 2.70 m room has a 2.20 × 1.58 m opening.
Garden plants have geometry. Distant trees share the panorama surface
5.1 m beyond the reveal.

| Mechanism | Travel from closed | Notes |
| --- | ---: | --- |
| Top and bottom work drawers | 390 mm | Tray and containment site follow the bar |
| Lower pairs, upper pairs, refrigerator loft | 90° | The upper leaf next to the tall cabinet stops at 79.6° |
| Refrigerator | 94.5° | Left pivot, independent freezer slide of 455 mm |
| Oven | 90° | Positive rotation about the lower X axis |
| Microwave | 94° | Left pivot |
| Faucet | 75.6° | Sweep from its rest position |

The physical `table` stands 550 mm high for TIAGo and 830 mm for fixed arms.
Island panels and the cutting board are decorative.
[Layer cakes](../src/embodiedosworld/scenes/pastry.py) retain the 48 mm block colliders.
Static food, plants, backdrop and textiles contribute depth without contact.
`python scripts/simulate_cloth.py` regenerates the cloth asset.
[Robot details](../src/embodiedosworld/robots/finishes.py) approximate the
[PAL handbook](https://docs.pal-robotics.com/tiago-single/handbook.html)
and [Franka illustrations](https://raw.githubusercontent.com/frankarobotics/docs/master/source/_static/overview.png)
without adding mass or contact.

## Render

Use Linux Vulkan/EGL, Blender **4.0.2** on `PATH` with Cycles and AgX, and
set `OIDN_LIBRARY` to the Open Image Denoise 2.3.0 shared library.
Baking and reference photography default to CPU.

```sh
unset DISPLAY WAYLAND_DISPLAY EOW_BLENDER_PYTHON
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago
EOW_AUTO_BAKE=0 uv run python -m scripts.render_check out/modeled/live \
  --kitchen modeled --frames 40 --no-rates
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago \
  --samples 96 \
  --cameras out/modeled/live/tiago/cameras.json --output out/modeled/raw
uv run python -m scripts.denoise_kitchen "$OIDN_LIBRARY" out/modeled/raw \
  out/modeled/cycles
```

Check `baked` in the saved timings. Both presets reuse static diffuse light,
ambient occlusion and a reflection probe. Doors cast moving shadows but
leave the probe unchanged. Quality uses native resolution, 4× MSAA, FXAA,
refraction and a 2048-pixel sun shadow. Fast retains FXAA and a 1024-pixel
sun shadow with smaller textures. Cycles uses AgX and a 24 mm vertical gate.
SDK cameras keep their pinhole calibration.

[Surface maps](../src/embodiedosworld/rendering/patina.py) use a fixed seed.
The [pantry](../src/embodiedosworld/render_assets/pantry) adapts Poly Haven
[Croissant](https://polyhaven.com/a/croissant), [Lemon](https://polyhaven.com/a/lemon)
and [Food Apple 01](https://polyhaven.com/a/food_apple_01)
([CC0](https://polyhaven.com/license)) to Z-up with MuJoCo normals and
512-pixel JPEG maps. See [wood and sky](rendering.md#assets) and
[RoboCasa credits](kitchen-assets.md).

Record an [HD demonstration](showcase.md) with
`python scripts/showcase.py --robot panda --task pick --kitchen modeled --hd --output out/pick`.
See [timings and image quality](scene-measurements.md#modeled-kitchen).

## Validation

```sh
uv run pytest
uv run python scripts/check_tasks.py --no-video --output out/modeled/known
uv run python scripts/check_tasks.py --kitchen modeled --no-video \
  --output out/modeled/known-modeled
uv run python -m scripts.check_modeled_depth out/modeled/audit-quality
uv run python -m scripts.check_modeled_depth out/modeled/audit-fast --fast
```

Both task matrices use the same thresholds. Drawer and refrigerator tests
reposition fixtures for reach. TIAGo stow also controls the torso directly.

Depth checks compare public arrays with classic depth, rays and triangles
every 11 pixels from the near plane. They cover translated head views and
open joints, excluding robot and movable tabletop pixels. Use JSON float
errors for analysis. Millimeter PNGs saturate at 65.535 m.
