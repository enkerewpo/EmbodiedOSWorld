# Modeled kitchen

Use `Simulation("tiago", kitchen="modeled")` or set the episode's
`kitchen` field to `"modeled"`. The boolean and `"real"` scenes keep
their original geometry. The kitchen is generated locally. It needs the
same [robot and task object assets](kitchen-assets.md) and the oak table
texture from the real kitchen. No imported cabinet or appliance is used
in this layout.

Run `./quickstart --kitchen modeled` to switch the scored Panda episode.
The worker and checker accept the same flag. It retains the original
task vessels, beads, timing and success rules. Use
`python scripts/showcase.py --robot panda --task pick --kitchen modeled --hd --output out/pick`
for a textured-vessel take. See [showcase](showcase.md) for the other tasks.

## Build and inspect

Use the locked project environment and MuJoCo 4.1.0. Fetch dependencies
on a machine with unmetered access. The fixture-only export also works
without the robot or task assets.

```sh
uv sync --frozen
uv run python -m scripts.export_modeled out/r6/fixtures.xml
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run python -m scripts.export_modeled out/r6/fixtures.xml --robot tiago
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
surface at a grazing angle. The opening leads to a modeled garden with real depth returns. A
curved surface 5.1 m from the reveal carries the distant park panorama.
Its depth is the distance to the backdrop. Trees printed on that surface
do not have independent geometry. Pots, plants, the cedar screen and ground
have their own surfaces and show parallax as the camera translates. The
opening represents an open sash, without a glass sheet.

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
blocks retain their relative layout. With the liquid solver enabled, the modeled depth channel intersects the
same liquid surface mesh as RGB. Each pixel keeps the nearer of the
liquid and MuJoCo returns, even on transparent surfaces. For the legacy tasks, the scene switch sets
`legacy_objects: true` in the effective episode to keep the original
vessels and eight-bead test. That option is specific to this room.

| Mechanism | Travel from closed | Notes |
| --- | ---: | --- |
| Top and bottom work drawers | 390 mm | Tray and containment site follow the bar |
| Lower pairs, upper pairs, refrigerator loft | 90° | The upper leaf next to the tall cabinet stops at 79.6° |
| Refrigerator | 94.5° | Left pivot, independent freezer slide of 455 mm |
| Oven | 90° | Positive rotation about the lower X axis |
| Microwave | 94° | Left pivot |
| Tap | 75.6° | Sweep from its rest position |

The short bank left of the oven has fixed fronts. The set dressing is
fixed. The two textile meshes come from an offline position-based cloth
simulation with gravity, warp, weft, shear and bending constraints. It
resolves contacts with the countertop, cabinet and bar. Rebuild them with
`python scripts/simulate_cloth.py`. The static textiles, food models,
leaves, petioles and backdrop participate in depth but have no convex
contact proxy. They are unsuitable as manipulation targets. Robot detail
geoms also have zero mass and no contacts. The [robot finish code](../src/embodiedosworld/_robot_finish.py)
uses the original link frames, with visual estimates from the
[PAL handbook](https://docs.pal-robotics.com/tiago-single/handbook.html)
and [Franka illustrations](https://raw.githubusercontent.com/frankarobotics/docs/master/source/_static/overview.png).
The materials and projected lettering are approximations. The named bodies for the task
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
EOW_AUTO_BAKE=0 uv run python -m scripts.render_check out/r6/live --kitchen modeled --frames 40 --no-rates
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago --samples 96 \
  --cameras out/r6/live/tiago/cameras.json --output out/r6/raw
uv run python -m scripts.denoise_kitchen "$OIDN_LIBRARY" out/r6/raw out/r6/cycles
```

Set `OIDN_LIBRARY` to the path of the Open Image Denoise 2.3.0 shared
library. This separate CPU step uses the sRGB RT filter, retains 6% of
the original signal and applies one linear print balance across all views.
Raw AgX images remain available. Portrait is a fourth observer view.
The R3 published quartet consisted of room, robot, table and head camera.

The fixed-seed [surface generator](../src/embodiedosworld/_patina.py)
uses metric UVs for limestone and joints, vertically cut veneer with
offsets between leaves, and directional steel normals. The roughness
layers include dust flecks, pores, finger marks, mineral rings in the sink
and rubbed handle centres. Grout and trim have separate wear textures.
Three botanical forms use curved leaves with midribs and paired veins.
Cycles adds subsurface scattering. Filament uses opaque lit surfaces.
The [pantry](../src/embodiedosworld/render_assets/pantry) contains Poly Haven
[Croissant](https://polyhaven.com/a/croissant), [Lemon](https://polyhaven.com/a/lemon)
and [Food Apple 01](https://polyhaven.com/a/food_apple_01) under
[CC0](https://polyhaven.com/license). The original 1K glTF buffers hold
positions, normals, UVs and triangle indices. The importer changes axes
from Y-up to Z-up and uses geom normals from MuJoCo. Diffuse and normal
maps were reduced to 512 pixels per side and re-encoded as JPEG. The [CC0 assets](rendering.md#assets)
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

Both presets resolve the same cached lighting in the modeled scene.
Quality uses native resolution, 4× MSAA, FXAA, ambient occlusion, refraction,
a 2048-pixel sun shadow and two 512-pixel ceiling shadow maps. Fast keeps
FXAA and the 1024-pixel sun shadow. Texture edges are capped at 1024 or
512 pixels respectively. Small fittings use 16 or 12 radial segments where
the maximum radial error is at most 0.35 mm. Larger primitives keep 32.
Static stock is grouped by finish. Moving components with the same finish
share a mesh only within one rigid body. The first geom supplies its pose.

On a single-GPU NVIDIA host, after baking, use the UUID from
`nvidia-smi -L` with `python -m scripts.bench_modeled out/r6/bench --uuid "$GPU_UUID" --wait 1800`.
Use a new output directory. The script checks for two consecutive readings
below 30% before setup and each burst. Results record five warmups and
40 synchronous RGB draws per pose. Use `--burst 40` for one interval per
pose or the default of ten to check utilization between shorter bursts.
Upload, setup, baking, physics, depth and encoding are outside the interval. A shared GPU can become busy again
during a burst. These timings measure individual draws. For a full camera schedule, run
`python -m scripts.render_rates episodes/changes.json out/rates.json --kitchen modeled`
on an available rendering host.

## Validation

```sh
uv run python -m pytest -q tests
uv run python scripts/check_tasks.py --no-video --output out/r6/known
uv run python scripts/check_tasks.py --kitchen modeled --no-video --output out/r6/spark-modeled
uv run python -m scripts.check_modeled_depth out/r6/audit-quality
uv run python -m scripts.check_modeled_depth out/r6/audit-fast --fast
```

Both checker runs cover the full matrix. The drawer and refrigerator
demonstrations use dedicated reach-test layouts. Fridge setup moves the
fixture beside the table, shifts the remaining room for clearance and uses
a trajectory adapted to the freezer and shelf heights. TIAGo stow also
commands the torso position actuator directly. This scripted reference goes
beyond the public TCP interface. No score threshold is adjusted.

Depth checks start at the camera near plane, including on the head sensor
inside its housing. The script compares the public array to classic depth,
MuJoCo analytic rays and the tessellated fixture triangles at an 11-pixel
stride. It includes two lateral translations of the head viewpoint and a
second room pose with three open joints. The numerical first-hit comparison
covers modeled fixtures and dressing. Robot and movable tabletop pixels
are outside that sample. The 16-bit images encode millimetres and saturate
beyond 65.535 m. JSON errors use the floating-point arrays.
