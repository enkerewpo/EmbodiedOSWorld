# Apartment, patio and connected scenes

Three [layouts](../src/embodiedosworld/environments.py) share a worktable.
Run the same scored episode in any layout with classic CPU rendering and
Panda assets alone.

```sh
./quickstart --scene apartment
./quickstart --scene patio
./quickstart --scene connected
```

To test different tasks, fetch the robots and run the scripted references
and negative controls. The optional video command records delivery.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run python -m scripts.check_scenes --output out/scene-tasks
uv run python -m scripts.check_scenes --scene connected --video --camera observer --output out/delivery
```

| Episode | Required result | Negative control |
| --- | --- | --- |
| [Apartment](../episodes/scenes/apartment.json) · Panda | [Release the yellow cube in the upright bowl](../tasks/contain_block.bddl) | Put the red cube in instead |
| [Patio](../episodes/scenes/patio.json) · Panda | [Leave the upright mug on the table beside the bowl](../tasks/move_mug.bddl) | Put it in the bowl |
| [Connected](../episodes/scenes/connected.json) · TIAGo | [Deliver the yellow cube and return](../tasks/scenes/deliver_block.bddl) | Carry the red cube, omit the return, drop the cube on the paving or release too high over the table |

See [test coverage and timings](scene-measurements.md#lockstep)
or try the [modeled kitchen](modeled-kitchen.md).

## Connect a client

Run the Panda client against a patio worker.

```sh
uv run python -m embodiedosworld.server episodes/changes.json out/patio-trial --scene patio
# In a second terminal
uv run python examples/minimal_os/client.py localhost:50051
```

For a TIAGo client, use
`uv run python -m embodiedosworld.server episodes/scenes/connected.json out/trial --clock lockstep`.
For local camera access, select the layout in the SDK.

```python
from embodiedosworld.camera import Camera
from embodiedosworld.sdk import Simulation

with Simulation("tiago", scene="connected") as sim:
    sim.step(250)
    rgb = Camera(sim, "observer").render()
    depth = Camera(sim, "head_camera").render(depth=True)
```

## Apartment

![Living room and oak doorway](media/apartment-observer.jpg)

A 1.53 m hallway links the living room to a 1.18 m study entrance
offset by 1.08 m. Furniture has contacts. All three scenes include
two 370 mm drawers and two 90° cabinet doors.

| [Hall](media/apartment-hall.jpg) | [Study](media/apartment-study.jpg) |
| --- | --- |
| ![Looking along the hallway past both openings](media/apartment-hall.jpg) | ![Study desk, monitor and bookshelves](media/apartment-study.jpg) |

## Patio

![Workstation beside the garden path and outdoor table](media/patio-observer.jpg)

The garden path and indoor rug are visual layers on level ground with
uniform traction. Pots, posts and furniture collide. Foliage and canopy
fabric contribute only RGB and depth.

## Connected

![TIAGo at the open threshold carrying a yellow cube](media/connected-approach.jpg)

[Watch TIAGo deliver the cube and return](media/crossing.mp4).
The [planar base](robots.md#tiago-base) turns from +X toward +Y through a
1.80 × 2.26 m opening at y = 1.85 m. The floor stays at z = 0.
Velocity servos omit tire traction and suspension.

| [Doorway](media/connected-threshold.jpg) | [Garden](media/connected-garden.jpg) |
| --- | --- |
| ![Doorframe with cube in gripper](media/connected-threshold.jpg) | ![TIAGo outside the dining room](media/connected-garden.jpg) |

1. Both base and held cube must enter the doorway region (±60 mm)
   and reach the delivery area (|x| ≤ 1.30 m and 3.40 ≤ y ≤ 5.60 m).
2. At first full release, keep the cube upright and entirely over the
   640 mm tabletop. Its lowest corner must lie −2 to +30 mm from the surface.
3. Raise the tool centre ≥70 mm above the cube centre within 40 mm
   horizontally. Avoid further finger contact.
4. Return indoors. Hold the [goal](../tasks/scenes/deliver_block.bddl)
   for 200 ticks with upright support, upward contact, low relative
   velocity and neither finger touching the cube.

![TIAGo retracting after placing the yellow cube on the outdoor table](media/connected-delivery.jpg)

## Live cameras

TIAGo stills use Filament quality at 1920 × 1080. The SDK defaults to
640 × 480 with the same vertical angle. The 25 fps clip compresses 24 s
to 19.2 s and cuts at frame 170.

| Scene | Head | Wrist |
| --- | --- | --- |
| Apartment | ![Apartment window and sideboard](media/apartment-head_camera.jpg) | ![Apartment tabletop](media/apartment-wrist.jpg) |
| Patio | ![Patio fence and sky](media/patio-head_camera.jpg) | ![Patio tabletop](media/patio-wrist.jpg) |
| Connected | ![Window beside the indoor table](media/connected-head_camera.jpg) | ![Indoor grasp station](media/connected-wrist.jpg) |

Cycles and Filament share sunlight. Each 128-sample bake supplies a static
probe, indirect light and occlusion. Connected uses one indoor probe and
fixed exposure across the threshold. C++17 adds approximate parquet
reflections. Classic uses a sky gradient without direct shadows and
returns far-clip depth on misses. For Cycles, pass `--reference` to
`scripts.denoise_kitchen` to skip kitchen color correction.

For Linux Vulkan, follow [render setup](modeled-kitchen.md#render).
Set `GPU_UUID` to the single available NVIDIA GPU. Capture waits for two
utilization readings below 30% before setup and each burst.

```sh
uv run scripts/fetch_render.py
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for scene in apartment patio connected
do
    uv run python -m scripts.bake_kitchen --scene "$scene"
    uv run python -m scripts.render_scenes out/photos --scene "$scene" --uuid "$GPU_UUID"
done
uv run python -m scripts.render_scenes out/photos --scene connected --clip --uuid "$GPU_UUID"
uv run python -m scripts.check_flicker out/photos/crossing.mp4 out/inspection --cuts 170
```

## Assets and licenses

All models, scans, HDRs and texture sets in the following table are [Poly Haven CC0 assets](https://polyhaven.com/license). Links identify the originals.

| Use | Sources |
| --- | --- |
| Seating and cushions | [Sofa 02](https://polyhaven.com/a/sofa_02), [Throw Pillows 01](https://polyhaven.com/a/throw_pillows_01), [Modern Arm Chair 01](https://polyhaven.com/a/modern_arm_chair_01), [Dining Chair 02](https://polyhaven.com/a/dining_chair_02), [Painted Wooden Bench](https://polyhaven.com/a/painted_wooden_bench) |
| Tables and storage | [Dining Table](https://polyhaven.com/a/dining_table), [Modern Coffee Table 01](https://polyhaven.com/a/modern_coffee_table_01), [Wooden Bookshelf Worn](https://polyhaven.com/a/wooden_bookshelf_worn), [Outdoor Table Chair Set 01](https://polyhaven.com/a/outdoor_table_chair_set_01) |
| Planting | [Potted Plant 01](https://polyhaven.com/a/potted_plant_01), [Potted Plant 02](https://polyhaven.com/a/potted_plant_02), [Planter Box 01](https://polyhaven.com/a/planter_box_01) |
| Food scans on the serving board | [Croissant](https://polyhaven.com/a/croissant), [Lemon](https://polyhaven.com/a/lemon), [Food Apple 01](https://polyhaven.com/a/food_apple_01) |
| Walls and roof | [White Plaster 02](https://polyhaven.com/a/white_plaster_02), [Grey Plaster 02](https://polyhaven.com/a/grey_plaster_02), [Clay Roof Tiles 02](https://polyhaven.com/a/clay_roof_tiles_02) |
| Wood and paving | [Wood Floor](https://polyhaven.com/a/wood_floor), [Herringbone Parquet](https://polyhaven.com/a/herringbone_parquet), [Floor Tiles 06](https://polyhaven.com/a/floor_tiles_06), [Precast Stone Paving](https://polyhaven.com/a/precast_stone_paving), [Wood Table 001](https://polyhaven.com/a/wood_table_001) |
| Lawn and soil | [Grass Ground](https://polyhaven.com/a/grass_ground), [Farm Soil](https://polyhaven.com/a/farm_soil) |
| Daylight HDR and fallback studio HDR | [Rooitou Park](https://polyhaven.com/a/rooitou_park), [Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) |

[Scene exports](../src/embodiedosworld/render_assets/scenes) simplify and
recenter meshes, split materials and reuse selected objects and foliage.
They retain UVs and normals with tinted 1K JPEG finishes and 2K park HDR.
See [render assets](rendering.md#assets) and [pantry](modeled-kitchen.md).

[Project](../LICENSE) architecture, fittings, colliders and task geometry
use Apache-2.0. Simple primitives handle contacts for static furniture and pots.

Retain Google DeepMind's MuJoCo Menagerie Apache-2.0 licenses for
[Franka Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/526cc497b73413ecd990200b926be9357c6e6b26/franka_emika_panda)
and [PAL TIAGo](https://github.com/google-deepmind/mujoco_menagerie/tree/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago).
The [adapter](robots.md) adds controllers, sensors and visual details and
changes base motion and finger contacts.
