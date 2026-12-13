<script setup>
import { withBase } from 'vitepress'
</script>

# Scenes

Seven places to test in. Every scene comes with a worktable, cups, a bowl and blocks. Cabinet doors and drawers open, and walls and furniture are solid.

| Scene | Start it with | Good for |
| --- | --- | --- |
| [Modeled kitchen](#modeled-kitchen) | `--kitchen modeled` | Appliances, cupboards and counter work |
| [Apartment](#apartment) | `--scene apartment` | Driving between rooms |
| [Patio](#patio) | `--scene patio` | Sunlight and outdoor clutter |
| [Indoors to outdoors](#indoors-to-outdoors) | `--scene connected` | Carrying things through a door |
| [Textured kitchen](#textured-kitchen) | `"kitchen": "real"` in an episode | RoboCasa appliances and vessels |
| [Compact kitchen](#compact-kitchen) | `./quickstart` | First tests, cloth |
| [Tabletop](#tabletop) | `Simulation("panda")` | Grasping alone |

The first four options work with `./quickstart`, for example

```sh
./quickstart --scene apartment
```

## Modeled kitchen

<Plate photo="modeled" alt="TIAGo at the island of a kitchen with green cabinets and an open window" caption="The kitchen with TIAGo at the island" />

A 5.6 × 5.9 m kitchen built for this project. The refrigerator, freezer, oven, microwave, drawers and cupboards all open, and the window looks onto a garden. [Modeled kitchen](modeled-kitchen.md) lists every joint and how far it travels.

## Apartment

<Plate photo="apartment" alt="TIAGo in a living room with a green sofa and a wide window" caption="Living room" />

A 1.53 m wide hallway joins the living room to the study. The study door is 1.18 m wide and offset, so a mobile robot has to turn in the hallway.

<div class="catalog pair">

<Plate photo="apartment-hall" alt="View along the hallway past two doorways" caption="Hallway" />

<Plate photo="apartment-study" alt="Desk, monitor and bookshelves in the study" caption="Study" />

</div>

## Patio

<Plate photo="patio" alt="TIAGo on stone paving beside a worktable and an umbrella" caption="Patio with the worktable" />

Pots, posts and furniture are solid. Leaves and the umbrella show up in camera images and depth, but the robot passes through them. The ground is level and has the same grip everywhere.

## Indoors to outdoors

<Plate photo="connected" alt="Dining room with a doorway that opens onto a patio" caption="Dining room with the way out" />

A dining room opens onto a patio through a doorway 1.80 m wide and 2.26 m high. There is no step. In the [delivery task](../tasks/scenes/deliver_block.bddl), TIAGo carries a yellow cube to the outdoor table and comes back inside.

<div class="catalog pair">

<Plate photo="connected-garden" alt="House wall, doorway and wooden table seen from the garden" caption="Seen from the garden" />

<figure class="plate">
<video controls playsinline preload="none" width="1280" height="720" poster="./media/connected-delivery.jpg" :src="withBase('/media/crossing.mp4')" aria-label="TIAGo carries a cube through the doorway, sets it on the outdoor table and returns"></video>
<figcaption>A scripted delivery, slightly faster than real time</figcaption>
</figure>

</div>

::: details When does the delivery count?
1. The base and the held cube both pass through the doorway and reach the delivery area.
2. The gripper lets go while the cube stands upright over the table, at most 30 mm above it.
3. The gripper moves at least 70 mm up and does not touch the cube again.
4. The robot is back indoors and the cube rests on the table for the last 200 ms.

The test also checks that wrong runs fail. These carry the red cube, stay outside, drop the cube on the paving or release it too high.
:::

## Textured kitchen

<Plate photo="textured" alt="Panda in a kitchen with wood floor, refrigerator and range" caption="Kitchen with RoboCasa appliances" />

Appliances, cups, bottles and bowls adapted from RoboCasa and Objaverse. The [object list](kitchen-assets.md) gives sizes, names and credits.

## Compact kitchen

<Plate photo="compact" alt="Panda with a cabinet, sink and drawers behind it" caption="Compact kitchen" />

The kitchen used in [your first episode](first-episode.md). It has a cabinet, two drawers, a refrigerator, a sink and a cloth towel, and it needs the smallest download. [Compact kitchen](kitchen.md) lists its joints.

## Tabletop

<Plate photo="tabletop" alt="Panda beside a low table with two blocks and three vessels" caption="One table and nothing else" />

Use it for grasping tests from the [Python API](motion.md).

## Build your own room

A scene can also be a short JSON file with a room, furniture and objects. [Let a model build the test](author.md) explains the format.

## Use a scene in your own test

In an episode file, set `"scene": "apartment"` or `"kitchen": "modeled"`. From Python, pass the same name to `Simulation`.

```python
from embodiedosworld.camera import Camera
from embodiedosworld.sdk import Simulation

with Simulation("tiago", scene="apartment") as sim:
    sim.step(250)
    image = Camera(sim, "observer").render()
```

Each of the three larger scenes has a scripted reference run and several runs that must fail. This checks all of them.

```sh
uv run scripts/fetch_assets.py
uv run python -m scripts.check_scenes --output out/scene-tasks
```

[Rendering speed](scene-measurements.md#lockstep) reports how fast they run.

## Assets and licenses

The apartment, patio and indoor–outdoor scenes use models, scans and textures from [Poly Haven](https://polyhaven.com/license), released under CC0. The kitchens credit their sources on their own pages: [modeled](modeled-kitchen.md), [textured](kitchen-assets.md#attribution-and-modifications) and [compact](kitchen.md#attribution-and-modifications).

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

Our [exports](../src/embodiedosworld/render_assets/scenes) simplify the meshes and resize the textures. Architecture, colliders and task geometry are part of this project and use [Apache-2.0](../LICENSE). Robot models keep their [own licenses](robots.md#model-licenses).
