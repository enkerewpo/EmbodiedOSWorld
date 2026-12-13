# Apartment, patio and indoor–outdoor delivery

[Watch TIAGo make the delivery and return](media/crossing.mp4) · [View the layout code](../src/embodiedosworld/environments.py) · [Modeled kitchen](modeled-kitchen.md)

The three scenes share a calibrated worktable and can run with the classic CPU renderer. For the same scored Panda episode in each environment, run one of these commands from the checkout.

```sh
./quickstart --scene apartment
./quickstart --scene patio
./quickstart --scene connected
```

The default and `--kitchen modeled` still select the original kitchens. The new quickstarts use the Panda assets alone. To run the individual scene tasks, fetch the robot files and run the checker. The references use simulator state and scripted SDK controls.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run python -m scripts.check_scenes --output out/scene-tasks
uv run python -m scripts.check_scenes --scene connected --video --camera observer --output out/delivery
```

For a lockstep client use `uv run python -m embodiedosworld.server episodes/scenes/connected.json out/trial --clock lockstep`. This episode expects a TIAGo client. For the Panda example client, start the worker with the changes episode.

```sh
uv run python -m embodiedosworld.server episodes/changes.json out/panda --scene patio
# In a second terminal
uv run python examples/minimal_os/client.py 127.0.0.1:50051
```

For local control, choose a layout when constructing the simulation.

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

A furnished living room opens into a 1.53 m clear hallway. The entrance to the study is offset by 1.08 m and has 1.18 m of clear width. The desk, chair, bookcases, sofa, coffee table and sideboard have collision geometry. Each scene has two 370 mm slide drawers and two 90° cabinet doors. The room passages stay open.

| [Hall](media/apartment-hall.jpg) | [Study](media/apartment-study.jpg) |
| --- | --- |
| ![Looking along the hallway past both openings](media/apartment-hall.jpg) | ![Study desk, monitor and bookshelves](media/apartment-study.jpg) |

## Patio

![Workstation beside the garden path and outdoor table](media/patio-observer.jpg)

A paved terrace faces a fenced garden, with a stepping-stone path across the lawn, painted benches, a soil bed, planters, a parasol and a second table. The base drives on one level plane. Each finish has the same traction. The 1 mm path finish and 4 mm indoor rug are visual layers. The pots, posts and furniture have contacts. Leaves, stems and canopy fabric contribute RGB and depth only.

## Connected

![TIAGo at the open threshold carrying a yellow cube](media/connected-approach.jpg)

A dining room with a cloth-covered table and herringbone floor opens onto a lawn, stepping stones and planting bed. The rendered facade has two framed windows, a plinth, a pitched clay roof and a gutter. The indoor worktable and the terrace share a single MuJoCo floor at z = 0 for TIAGo. The opening at y = 1.85 m is 1.80 m wide and 2.26 m high. The base starts facing +X, turns toward +Y after picking up the cube, drives outside and reverses indoors. The [planar base](robots.md#tiago-base) uses velocity servos. This exercise tests passage and object transport on flat ground. It does not simulate tire traction or suspension.

| [Doorway](media/connected-threshold.jpg) | [Garden](media/connected-garden.jpg) |
| --- | --- |
| ![Doorframe with cube in gripper](media/connected-threshold.jpg) | ![TIAGo outside the dining room](media/connected-garden.jpg) |

The checker samples both the held cube and the base in the doorway and again in the delivery area. The door site extends 60 mm either side of the threshold. The delivery site spans x = ±1.30 m and y = 3.40–5.60 m. At the first complete release after pickup, the cube must be upright with its entire footprint over the 640 mm high patio tabletop. Its lowest corner must be within 30 mm of the surface, allowing up to 2 mm of contact penetration. The tool centre must then rise at least 70 mm above the cube centre while staying within 40 mm horizontally. Renewed finger contact invalidates the delivery.

The final [BDDL goal](../tasks/scenes/deliver_block.bddl) must hold for 200 consecutive ticks. The cube must rest upright on `patio_table` with upward contact, low relative velocity and neither finger touching it, and the base must be back indoors. A cube on the paving fails even inside the delivery region.

![TIAGo retracting after placing the yellow cube on the outdoor table](media/connected-delivery.jpg)

## Known answers

| Episode | Required result | Negative control |
| --- | --- | --- |
| [Apartment](../episodes/scenes/apartment.json) · Panda | [Release the yellow cube in the upright bowl](../tasks/contain_block.bddl) | Put the red cube in instead |
| [Patio](../episodes/scenes/patio.json) · Panda | [Leave the upright mug on the table beside the bowl](../tasks/move_mug.bddl) | Put it in the bowl |
| [Connected](../episodes/scenes/connected.json) · TIAGo | [Deliver the yellow cube and return](../tasks/scenes/deliver_block.bddl) | Carry the red cube, omit the return, drop the cube on the paving or release too high over the table |

Each reference passed and each negative failed with its expected witness on macOS and Linux aarch64. These are scripted checks of one start per layout. The [tests](../tests/test_environments.py) also sweep the cabinet joints and robot passage separately.

## Live cameras

The stills use TIAGo in all three layouts. These are Filament quality renders at 1920 × 1080 with the named camera poses and vertical fields of view. The wider framing differs from the default 640 × 480 SDK arrays. The clip plays 24 simulation seconds in 19.2 seconds at 25 fps. One cut at frame 170 switches from the dining room to the garden.

| Scene | Head | Wrist |
| --- | --- | --- |
| Apartment | ![Apartment window and sideboard](media/apartment-head_camera.jpg) | ![Apartment tabletop](media/apartment-wrist.jpg) |
| Patio | ![Patio fence and sky](media/patio-head_camera.jpg) | ![Patio tabletop](media/patio-wrist.jpg) |
| Connected | ![Window beside the indoor table](media/connected-head_camera.jpg) | ![Indoor grasp station](media/connected-wrist.jpg) |

The daylight scenes share the sun direction between Cycles and Filament. The afternoon sun reaches the worktop through the picture window. The Cycles sky clamps the HDR solar disc to avoid duplicate shadows. Each 128-sample bake supplies a scene-specific reflection probe, indirect diffuse light and ambient occlusion. Indoors a separate direct pass with the sun disabled captures local sky and ceiling-light visibility. The live renderer uses cool fill at the openings and warm ceiling spots. Interior fixtures use a nominal 1,100 lm per light and 300 lm per radiant watt in Cycles.

Quality mode keeps a 2048-pixel dynamic sun shadow. The parquet uses the same linear roughness map in both engines, with median roughness 0.32 in the dining room and 0.38 in the apartment. A C++17 compiler enables an additional screen-space reflection pass on visible parquet. It projects the reflected ray onto the room envelope, filters the current frame and blends it with the baked probe near the frame edges. The room envelope approximates reflection depth. The hall and study use the native material. A single fixed ACES exposure covers the full passage, including the outdoor part of the connected scene, which still shares the indoor probe. Cycles reference views use AgX and can be denoised without the kitchen print adjustment by passing `--reference` to `scripts.denoise_kitchen`.

The distant sky has no collision geometry. The classic depth array returns the far clip distance where rays miss all surfaces. Classic uses a built-in sky gradient and simpler display colors, with direct shadow maps disabled for CPU throughput.

To reproduce the media on a Linux Vulkan host, use the [render setup](modeled-kitchen.md#render) with Blender 4.0.2 and the verified park HDR. Set `GPU_UUID` to the single available device. Capture and timing wait for two readings below 30% before setup and each burst.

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

## Performance

The [scored lockstep trials](../scripts/compare/results/scenes-lockstep.csv) use the same 2,600-tick changes episode with eight beads, five successful runs per cell and a robot-specific initial cup position. These are median ticks/s on a shared NVIDIA DGX Spark GB10, Linux aarch64, MuJoCo 4.1.0. The README's 906 figure uses the original kitchen and Panda. This comparison includes the modeled kitchen and both robots. It measures the cup task, not the longer delivery.

| Scene | Robot | Before | Current default | With video overlap |
| --- | --- | ---: | ---: | ---: |
| Apartment | Panda | 408 | 895 | 1,231 |
| Apartment | TIAGo | 437 | 944 | 1,315 |
| Patio | Panda | 504 | 845 | 1,136 |
| Patio | TIAGo | 535 | 872 | 1,231 |
| Connected | Panda | 382 | 737 | 976 |
| Connected | TIAGo | 405 | 764 | 1,026 |
| Modeled kitchen | Panda | 506 | 510 | 646 |
| Modeled kitchen | TIAGo | 510 | 517 | 667 |

Separate profiles of the six original room and robot combinations attributed 77–84% of elapsed time to rendering and about 2% to collision detection. The connected TIAGo layout went from 535 to 298 primitive colliders. Its 19 mesh colliders belong to the robot. Mean contacts stayed at 35.3. The new rooms use simpler classic tessellation and omit the 2,048-pixel classic shadow pass. The modeled kitchen retains its settings.

The [CPU method](comparison.md#spark-cpu-measurements) includes the gRPC client, device exchange, classic RGB-D, physics, checker and observer video writes. Setup and final encoder flush are outside the interval. Each OSMesa context uses one worker thread. Optional `--pipeline-video` on Linux lets a second context render one pending observer frame while simulation and sensing continue. The last frame drains before the verdict. Sensor hashes, commands, state traces and encoded videos matched the serial runs. Up to three independent trials ran concurrently on the shared host. The connected TIAGo range with overlap was 994–1,047 ticks/s. A median above 1,000 does not guarantee every deadline.

### Filament frame time

| Scene | Mean, ms | p95, ms |
| --- | ---: | ---: |
| Apartment | 6.74 | 9.44 |
| Patio | 6.18 | 8.41 |
| Connected | 6.99 | 9.83 |

The [individual draws](../scripts/compare/results/scenes.csv) follow the [kitchen frame method](modeled-kitchen.md#frame-time-and-image-quality). TIAGo is at tick 250 with a baked fast-preset observer, 1280 × 720 RGB including synchronous readback. Each of three runs discards five warmups and times 40 draws in bursts of ten. Mean and p95 pool 120 draws per scene. Setup, baking, stepping, depth and encoding are excluded.

After baking, run the following for each scene. The CPU command uses Linux with OSMesa installed. Each Filament run requires a fresh output directory.

```sh
scene=connected
uv run python -m scripts.compare.measure lockstep "out/$scene.json" --scene "$scene" --robot tiago
uv run python -m scripts.compare.measure lockstep "out/$scene-overlap.json" --scene "$scene" --robot tiago --pipeline-video
uv run python -m scripts.compare.measure lockstep out/modeled.json --kitchen modeled --robot tiago
for run in 1 2 3
do
    uv run python -m scripts.bench_modeled "out/$scene-$run" --scene "$scene" \
        --room-only --presets fast --uuid "$GPU_UUID"
done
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

The [scene assets](../src/embodiedosworld/render_assets/scenes) contain Blender exports of the glTF models. The importer recentred the meshes, reduced triangle counts, retained UVs and normals and split surfaces by material. The outdoor set contributes its table, the pillow set contributes one cushion, and the garden reuses the plant foliage without the pots. The three 1K JPEG channels per finish are colour, OpenGL normal and roughness. Some roughness maps use the green channel from a packed map. The renderer tints plaster, upholstery, paving and wood. The park panorama is 2K. See [shared render assets](rendering.md#assets) and the [kitchen pantry](modeled-kitchen.md).

The architecture, workstations, cabinetry, trestle table, parasol, picture frames, simulated cloth, rug, books, colliders and task geometry come from the [project](../LICENSE) under Apache-2.0. The 3D models contribute RGB and depth. Simple boxes and cylinders handle furniture and pot contacts. Static decorations do not move independently.

* The [Franka Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/526cc497b73413ecd990200b926be9357c6e6b26/franka_emika_panda) and [PAL TIAGo](https://github.com/google-deepmind/mujoco_menagerie/tree/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago) come from Google DeepMind's MuJoCo Menagerie. Both model directories contain the Apache-2.0 license. Retain their license files when redistributing. The [robot adapter](robots.md) adds controllers, sensors and appearance details and adapts the mobile base and finger contacts.
