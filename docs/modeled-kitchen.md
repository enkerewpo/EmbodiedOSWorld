# Modeled kitchen

Use `Simulation("tiago", kitchen="modeled")` or set the episode's
`kitchen` field to `"modeled"`. The boolean and `"real"` scenes keep
their original geometry. The kitchen is generated locally. It needs the
same [robot and task object assets](kitchen-assets.md) and the oak table
texture from the real kitchen. No imported cabinet or appliance is used
in this layout. The only outdoor image is the garden panorama.

## Build and inspect

Use the locked project environment and MuJoCo 4.1.0. Fetch dependencies
on a machine with unmetered access. The fixture-only export also works
without the robot or task assets.

```sh
uv sync --frozen
uv run python -m scripts.export_modeled out/r5/fixtures.xml
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run python -m scripts.export_modeled out/r5/fixtures.xml --robot tiago
```

Open `fixtures.xml` directly in MuJoCo. The optional binary holds the
compiled robot, station and task objects for the same MuJoCo version.
Use the SDK for the initialized robot posture, task controller and live
camera. These files contain the mechanism and basic display colors.
Blender and Studio build the final materials separately.

The [fabrication schedule](../src/embodiedosworld/_joinery.py) gives
full dimensions and closed coordinates in metres. Each solid belongs
to one MuJoCo body. The same coordinates drive collision, rendered depth,
the Studio mesh buffers and the [Blender model](../src/embodiedosworld/_blender_joinery.py).
Blender welds stock corners, dissolves triangulation and machines four-segment
roundovers with BMesh. Studio uses the curved normal field on the original box
outlines so RGB silhouettes agree with classic depth. Curved primitives
are tessellated by each renderer. Offline bevels can expose a more distant
surface at a grazing angle. No color-only wall covers the aperture. Open window rays
with no indoor hit return far depth. The HDR garden has no simulated range.

The 5.60 × 5.90 m room has a 2.70 m ceiling, a 210 mm reveal and a
2.20 × 1.58 m window opening. The working counter is 900 mm above the
finished floor with a 32 mm slab. A through-cut surrounds a 468 × 500 mm
basin. The wall units start at 1.47 m, with 570 mm of clear wall above
the counter. The extractor clears the induction top by 762 mm. The
refrigerator sits between side panels with 5 mm clearance per side, an
upper vent and a 42 mm space to the back wall. These are modeling
dimensions, without manufacturer installation certification.

The robot table stays at its calibrated station, including the 550 mm
TIAGo table. The fixed-arm floor sits 830 mm below the task plane. The
two bottles follow the new counter height. The five table vessels and
blocks retain their relative layout. The modeled scene uses the liquid
solver when requested. The eight-bead legacy tasks keep their original
scene.

| Mechanism | Travel from closed | Notes |
| --- | ---: | --- |
| Top and bottom work drawers | 390 mm | Tray and containment site follow the bar |
| Lower pairs, upper pairs, refrigerator loft | 90° | The upper leaf next to the tall cabinet stops at 79.6° |
| Refrigerator | 94.5° | Left pivot, independent freezer slide of 455 mm |
| Oven | 90° | Positive rotation about the lower X axis |
| Microwave | 94° | Left pivot |
| Tap | 75.6° | Sweep from its rest position |

The short bank left of the oven has fixed fronts. The folded towel, jars,
boards, casserole, utensils and plants are set dressing with physical
surfaces. They are fixed to the room. The named bodies for the task
vessels and blocks remain free. Joint masses, damping, friction and surface
wear are estimates.

## Render

Use **Blender 4.0.2** on PATH, including Cycles and AgX. The modeled
worker checks the exact version. Unset `EOW_BLENDER_PYTHON` when using
the executable. Baking and photography default to CPU. The commands below
use a Linux Vulkan/EGL host and the quality preset.

```sh
unset DISPLAY WAYLAND_DISPLAY EOW_BLENDER_PYTHON
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago
EOW_AUTO_BAKE=0 uv run python -m scripts.render_check out/r5/live --kitchen modeled --frames 40 --no-rates
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago --samples 128 \
  --cameras out/r5/live/tiago/cameras.json --output out/r5/raw
uv run python -m scripts.denoise_kitchen "$OIDN_LIBRARY" out/r5/raw out/r5/cycles
```

Set `OIDN_LIBRARY` to the path of the Open Image Denoise 2.3.0 shared
library. This separate CPU step uses the sRGB RT filter, retains 6% of
the original signal and applies one linear print balance across all views.
Raw AgX images remain available. Portrait is a fourth observer view.
The R3 published quartet consisted of room, robot, table and head camera.

The fixed-seed [surface generator](../src/embodiedosworld/_patina.py)
uses metric UVs for limestone and joints, vertically cut veneer with
offsets between leaves, and directional steel normals. The roughness
layers include dust flecks, pores and thumb marks. The [CC0 assets](rendering.md#assets)
are Poly Haven Wood Table 001 for the veneer and table maps and RooiTou
Park 2K for the sky. The latter is verified by the fetch script. The original
RoboCasa tabletop and task objects retain the [source credits and modification
terms](kitchen-assets.md). The generated IES distribution is an original
rotationally symmetric design. It has no measured fixture counterpart.

The sun direction comes from the brightest texel of the pinned HDR. The
Blender sun strength approximates the integrated solar peak in the map's
relative units. The high radiances are capped in the sky to limit duplicate
energy. Warm recessed IES sources, local strip lights and a broad fill
complete the exposure. The camera uses a vertical 24 mm gate, the given
vertical angle, per-view focal distance, f/7.1 for the room and f/5.6
for the remaining views. AgX Medium High Contrast at +0.55 EV, white
balance and mild falloff apply to the photographs. The SDK streams keep
their original pinhole calibration. Studio uses the same sun direction,
four approximating spots, a baked probe and a static diffuse/AO atlas.
Direct shadowing remains dynamic. Opening a door does not refresh the probe.
Check `baked` in the saved timings before reporting a baked render.

## Validation

```sh
uv run python -m pytest -q tests
uv run python scripts/check_tasks.py --no-video --output out/r5/known
uv run python scripts/check_tasks.py --modeled --no-video --output out/r5/combined
uv run python -m scripts.check_modeled_depth out/r5/depth
```

The second checker pass selects the real-kitchen object cases and the
drawer station. It preserves goals, controls, seed and deadlines. The
drawer setup places the new bar at the original grasp position. The
separate legacy fridge operator assumes different shelves, bottle and
reach geometry and is only run in its original scene. The modeled
fridge is tested by joint sweeps and camera rays. Depth checks start at
the camera near plane, including on the head sensor inside its housing.
The saved 16-bit images use millimetres and saturate beyond 65.535 m.
The JSON errors use the original floating-point arrays.
