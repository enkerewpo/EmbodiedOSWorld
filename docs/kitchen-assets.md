# Textured kitchen

<Plate photo="textured" alt="Panda in the textured kitchen" caption="Panda in the textured kitchen" />

A kitchen with RoboCasa appliances and seven cups, bowls and bottles that the robot can pick up. The download is about 7 MB.

```sh
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run python -m embodiedosworld.downloads.fetch_render  # optional, better surfaces
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen="real") as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

In an episode file, set `"kitchen": "real"`. The fetcher checks [every file](../src/embodiedosworld/downloads/kitchen_assets.json) by SHA-256. If a download was interrupted, run it again.

## Bodies and joints

Offsets in meters start at the initial `glass` axis. Frames sit at vessel
bottom centers. The table also carries `block0` and `block1`.

| Body | Horizontal offset from station | Height | Interior site |
| --- | --- | --- | --- |
| `glass` | (0, 0) | .082 | `glass_inside` |
| `cup` | (−.12, 0) | .082 | `cup_inside` |
| `cup2` | (−.12, −.16) | .082 | `cup2_inside` |
| `mug` | (0, −.16), handle faces −Y | .075 | `mug_inside` |
| `bowl` | (.02, .235) | .055 | `bowl_inside` |
| `bottle` | On `counter` at world (.39, 1.24) | .185 | Sealed |
| `bottle2` | On `counter` at world (.51, 1.24) | .165 | Sealed |

The counter stands 0.83 m high. Passive joints open positively from zero.
Slides use meters and hinges use radians.

| Fixture | Joint | Range | Interior site |
| --- | --- | --- | --- |
| `cabinet` | `cabinet_left`, `cabinet_right` | 0 to 1.57 | `cabinet_inside` |
| `drawer_top`, `drawer_bottom` | Same as body | 0 to .39 | `drawer_top_inside`, `drawer_bottom_inside` |
| `fridge` | `fridge_door`, `freezer` | 0 to π/2, 0 to .45 | `fridge_inside` covers the first refrigerator shelf |
| `stove` | `stove_door` | 0 to π/2 | `stove_inside` covers the oven |
| `microwave` | `microwave_door` | 0 to π/2 | `microwave_inside` |
| `sink` | `sink_spout` | −π/4 to π/4 | `sink_inside` |

Upper cabinets, trays, crisper and controls stay fixed. Water, heating, cooling
and towel dynamics are absent. [Tests](../tests/test_kitchen_real.py) cover
joint clearance, vessels and settling. Reach depends on the robot.

## Attribution and modifications

The RoboCasa Team releases [RoboCasa365 assets under CC BY 4.0](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license).
Credit the RoboCasa Team, Lightwheel AI for the appliance and glass assets,
and the original Objaverse contributors for their objects. Retain the
[source registry](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/box_links/box_links_assets.json),
[license](https://creativecommons.org/licenses/by/4.0/) and notices of
these and subsequent changes when sharing the assets or derivatives.

The [adapter](../src/embodiedosworld/scenes/kitchen_assets.py) and [layout](../src/embodiedosworld/scenes/kitchen.py)
modify assets in memory.

- [Lightwheel](https://utexas.box.com/s/idbncsadpnaz1jfl4i6m8qejawk7p9pi)
  Refrigerator032, Stove069 (91% scale), Microwave040 (reversed hinge) and
  Sink002 (convex panels) use local joints, regions and dynamics.
- [GlassCup023](https://utexas.box.com/s/vckqvvkh1z8t69k8qcpcmee6k66stii4)
  and [Objaverse](https://utexas.box.com/s/03eionyo8fk3a9dsksq9jb8du5lqfw8h)
  cup_5, mug_13, bowl_7, water_bottle_10 and water_bottle_1 use local scale,
  mass and contacts. We rotated the mug and tinted the glass and second cup.
  Bottles retain upstream hulls. Open vessels have 6 mm bases and 16 panels.
  The handle uses three boxes. Use wall faces for taper since sites bound
  the widest interior.
- [Textures](https://utexas.box.com/s/4i85ileasdvstmlln5sbvzptz7keuoy1)
  wood_grain_1, wood_planks_wall and white_square_tiles tile local surfaces.
  We shortened [base drawer](kitchen.md#attribution-and-modifications) travel.
- [Optional lighting and finishes](rendering.md#assets) use
  [Poly Haven](https://polyhaven.com/license) and [ambientCG](https://docs.ambientcg.com/license/)
  [CC0](https://creativecommons.org/publicdomain/zero/1.0/) maps. We remap steel,
  combine normal and roughness maps, tint glazing and bake light, occlusion
  and reflections. Retain kitchen credits on renders and bakes.
