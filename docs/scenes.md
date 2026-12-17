# Scenes

**Indoors and outdoors are one world.** The street, the entrance, the elevator and the offices upstairs stand in one physical scene, so a robot can go from the crosswalk to a desk on the third floor in a single run. Nothing is loaded on the way.

**You design the scene.** [Combine blocks](blocks.md) as your test needs them: a street, a building with several stories, a café, a factory floor, or something nobody has built yet. A short text file is enough, and a [coding agent can write it](author.md). The scenes below are examples. Use them as they are, change them or start from nothing.

| Scene | Start it with | Good for |
| --- | --- | --- |
| [Street and office](#street-and-office) | `examples/street/visit.py` | Going from outdoors to an upper floor |
| [Library](#library) | `examples/town_library/visit.py` | Finding a room in a building made from text |
| [Apartment](#apartment) | `--scene apartment` | Driving between rooms |
| [Patio](#patio) | `--scene patio` | Sunlight and outdoor clutter |
| [Indoors to outdoors](#indoors-to-outdoors) | `--scene connected` | Carrying things through a door |
| [Modeled kitchen](#modeled-kitchen) | `--kitchen modeled` | Appliances, cabinets and counter work |
| [Textured kitchen](#textured-kitchen) | `"kitchen": "real"` in an episode | RoboCasa appliances and vessels |
| [Compact kitchen](#compact-kitchen) | `eosworld quickstart` | First tests, cloth |
| [Tabletop](#tabletop) | `Simulation("panda")` | Grasping alone |

The options that start with `--` work with `eosworld quickstart`, for example

```sh
eosworld quickstart --scene apartment
```

## Street and office

<Plate photo="street" alt="An intersection with an office cut open to show its floors, a café, traffic lights, trees and a robot on the crosswalk" caption="The street corner with the front of the office left out" />

One continuous world. TIAGo starts on the crosswalk, takes the ramp, passes the automatic door, calls the elevator with its finger and gets out on the third floor. Nothing is loaded on the way and the robot never jumps.

```sh
eosworld run examples/street/visit.py
```

```text
On the third floor, 7.14 m above the street, after 175 simulated seconds
```

[`scene.json`](../examples/street/scene.json) lists the blocks of the corner. Change it to make a street of your own. The office downloads its textures the first time.

| On the way | What the robot has to handle |
| --- | --- |
| Crossing | Traffic lights for cars and people, with a button |
| Curb and steps | Wheels need the ramp. The robot dog takes the steps |
| Entrance | An automatic glass door that notices the robot |
| Lobby | Furniture, plants and a reception desk |
| Elevator or stairs | Buttons that a finger has to push, or stairs with steps of up to 17 cm |
| Third floor | Corridor, meeting room and offices |

### The robot dog takes the stairs

<Plate clip="stairs" alt="A Go2 climbs the stairs of the office" caption="Unitree Go2 in the stairwell of the same office" />

The [Unitree Go2](robots.md#unitree-go2) starts on the same street. It climbs the entrance steps, walks through the automatic door and takes the stairs to the second floor, then comes back down.

```sh
eosworld run examples/street/go2_stairs.py
```

With an arm on its back, it also [opens a door, fetches a parcel and rides the elevator](robots.md#with-an-arm).

### Satellite positioning

Outdoors the robot has satellite positioning with RTK. It gets worse beside the buildings and ends at the door, so the system has to change to another way of knowing where it is. [Outdoor positioning](positioning.md) shows a recorded drive and how to switch it on in your own scene.

## Library

<Plate photo="library" alt="A library of red brick on two stories beside a street, with steps and a ramp at the entrance and TIAGo in front of the door" caption="The library, seen from the street" />

Two stories with twelve rooms, two entrances, an elevator and stairs. The whole building comes from the list of rooms and doors in [`scene.json`](../examples/town_library/scene.json), and no code was written for it. In the [task](../examples/town_library/kids_room.bddl), TIAGo starts on the street, takes the ramp, crosses the lobby and rides the elevator to the kids' room upstairs.

<Plate clip="library" alt="The library without its roof: TIAGo drives up the ramp, through the glass door and the lobby to the elevator" caption="First part of the way, 8.5 times faster. The roof is hidden for the picture" />

```sh
eosworld try examples/town_library/scene.json \
  examples/town_library/kids_room.bddl \
  examples/town_library/visit.py --output out/library
```

[A building, story by story](author.md#a-building) explains how to describe one like it.

## Apartment

<Plate clip="room" alt="Panda moves a block on a table in the living room" caption="Living room" />

A 1.53 m wide hallway joins the living room to the study. The study door is 1.18 m wide and offset, so a mobile robot has to turn in the hallway.

<div class="catalog pair">

<Plate photo="apartment-hall" alt="View along the hallway past two doorways" caption="Hallway" />

<Plate photo="apartment-study" alt="Desk, monitor and bookshelves in the study" caption="Study" />

</div>

## Patio

<Plate clip="patio" alt="Panda moves a cup on the worktable of the patio" caption="Patio with the worktable" />

Pots, posts and furniture are solid. Leaves and the umbrella show up in camera images and depth, but the robot passes through them. The ground is level and has the same grip everywhere.

## Indoors to outdoors

<Plate clip="leave" alt="TIAGo drives through the open doorway with a block in its gripper" caption="From the dining room out to the patio" />

A dining room opens onto a patio through a doorway 1.80 m wide and 2.26 m high. There is no step. In the [delivery task](../tasks/scenes/deliver_block.bddl), TIAGo carries a yellow cube to the outdoor table and comes back inside.

<div class="catalog pair">

<Plate photo="connected-garden" alt="House wall, doorway and wooden table seen from the garden" caption="Seen from the garden" />

<figure class="plate">
<Movie name="crossing" picture="connected-delivery" label="TIAGo carries a cube through the doorway, sets it on the outdoor table and returns" />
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

## Modeled kitchen

<Plate photo="modeled" alt="TIAGo at the island of a kitchen with green cabinets and an open window" caption="The kitchen with TIAGo at the island" />

A 5.6 × 5.9 m kitchen built for this project. The refrigerator, freezer, oven, microwave, drawers and cabinets all open, and the window looks onto a garden. [Modeled kitchen](modeled-kitchen.md) lists every joint and how far it travels.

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

A scene can also be a short JSON file with [a room](author.md#the-scene) or [a building on several stories](author.md#a-building), and the blocks in it.

## Use a scene in your own test

In an episode file, set `"scene": "apartment"` or `"kitchen": "modeled"`. From Python, pass the same name to `Simulation`.

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="apartment") as sim:
    sim.step(250)
    image = Camera(sim, "observer").render()
```

Each of the three larger scenes has a scripted reference run and several runs that must fail. This checks all of them.

```sh
eosworld run -m embodiedosworld.downloads.fetch_assets
eosworld run -m scripts.check_scenes --output out/scene-tasks
```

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

Our [exports](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2) simplify the meshes and resize the textures. Architecture, colliders and task geometry are part of this project and use [Apache-2.0](../LICENSE). Robot models keep their [own licenses](robots.md#model-licenses).

[Day and night](author.md#day-and-night) describes scene lighting, the solar clock, runtime changes, and previews.
