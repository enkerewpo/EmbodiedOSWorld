# Apartment, patio and indoor–outdoor delivery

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
