# Textured kitchen

Select `kitchen="real"` in `Simulation` or set `"kitchen": "real"` in an episode.
The original [compact kitchen](kitchen.md) remains available with `kitchen=True`.

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py  # optional lighting and finish maps
uv run python -m pytest tests/test_kitchen_real.py
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen="real") as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

Use the same `EMBODIEDOSWORLD_KITCHEN` path for the fetcher and simulator if
overriding `third_party/kitchen`. Scene construction is offline. The fetcher
verifies the [five base files](../scripts/fetch_kitchen.py) and
[82 additional files](../scripts/kitchen_assets.json). The latter need 13,700,072
bytes on disk and 6,773,256 bytes of HTTP range payload on a cold cache. The
manifest groups nearby ZIP members. Each row records the relative path, offset
of raw DEFLATE data, compressed length, uncompressed length and SHA-256. A
changed archive layout, ignored range request or mismatched digest fails the
fetch. Rerunning verifies existing files and replaces missing or damaged ones.

## Bodies and joints

The work table faces the rear wall at positive Y. Its station is the initial
`glass` axis on the table surface. All seven vessels have free joints and
bottom-centred body frames. All dimensions are metres. The table also holds
`block0` and `block1`.

| Body | Horizontal offset from station | Height | Interior site |
| --- | --- | --- | --- |
| `glass` | (0, 0) | .082 | `glass_inside` |
| `cup` | (−.12, 0) | .082 | `cup_inside` |
| `cup2` | (−.12, −.16) | .082 | `cup2_inside` |
| `mug` | (0, −.16), handle faces −Y | .075 | `mug_inside` |
| `bowl` | (.02, .235) | .055 | `bowl_inside` |
| `bottle` | On `counter` at world (.39, 1.24) | .185 | Sealed |
| `bottle2` | On `counter` at world (.51, 1.24) | .165 | Sealed |

The `counter` surface is .83 above the floor. The named joints below are
passive. Each moving body shares its joint's name. Positive travel opens the
doors and drawers. The spout turns either way. Angles use radians.

| Fixture | Joint | Range | Interior site |
| --- | --- | --- | --- |
| `cabinet` | `cabinet_left`, `cabinet_right` | 0 to 1.57 | `cabinet_inside` |
| `drawer_top`, `drawer_bottom` | Same as body | 0 to .39 | `drawer_top_inside`, `drawer_bottom_inside` |
| `fridge` | `fridge_door`, `freezer` | 0 to π/2, 0 to .45 | `fridge_inside` covers the first refrigerator shelf |
| `stove` | `stove_door` | 0 to π/2 | `stove_inside` covers the oven |
| `microwave` | `microwave_door` | 0 to π/2 | `microwave_inside` |
| `sink` | `sink_spout` | −π/4 to π/4 | `sink_inside` |

The upper cabinets, stove controls, internal trays, refrigerator crisper and
tap lever are fixed. Turning the spout does not start a water supply. The
layout does not model heating, cooling or powered appliance controls. The
compact kitchen's towel is absent from this scene. A fixed arm cannot reach
every fixture. The [physical checks](../tests/test_kitchen_real.py) sweep
joints individually, probe the open vessels and check free-body settling on
Panda and TIAGo. A joint sweep does not test robot manipulation.

## Attribution and modifications

The RoboCasa Team releases [RoboCasa365 assets under CC BY 4.0](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license).
Credit the RoboCasa Team, Lightwheel AI for the appliance and glass assets,
and the original Objaverse contributors for their objects. Retain the
[source registry](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/box_links/box_links_assets.json),
[license](https://creativecommons.org/licenses/by/4.0/) and notices of
these and subsequent changes when sharing the assets or derivatives.

The cache holds the original bytes. The [adapter](../src/embodiedosworld/_kitchen_assets.py)
and [layout](../src/embodiedosworld/kitchen.py) make these changes in memory.

* The [Lightwheel fixtures](https://utexas.box.com/s/idbncsadpnaz1jfl4i6m8qejawk7p9pi)
  are Refrigerator032, Stove069, Microwave040 and Sink002. We retain the
  textured meshes, part transforms and colliders, scale the stove to 91%,
  convert the sink panels to equivalent convex mesh hulls, remap joint names,
  reverse the microwave opening sign and select passive joints and regions.
  Damping, friction and density are local approximations.
* The [Lightwheel glass](https://utexas.box.com/s/vckqvvkh1z8t69k8qcpcmee6k66stii4)
  is GlassCup023. The [Objaverse models](https://utexas.box.com/s/03eionyo8fk3a9dsksq9jb8du5lqfw8h)
  are cup_5, mug_13, bowl_7, water_bottle_10 and water_bottle_1. We scale
  the visual meshes, rotate the mug, tint the glass and second cup, and
  set local masses and contact properties. Both bottles retain upstream
  convex decomposition. Each open vessel uses a flat 6 mm bottom and 16
  convex wall meshes fitted to its profile. The bowl's inner apothem increases
  from 58 to 75 mm, the glass narrows from 26.5 to 25.5 mm, and the cups and
  mug have straight walls. The mug handle uses three convex boxes. These
  approximations omit fine curvature. The cylindrical interior sites bound
  the usable height and widest apothem. Use the wall faces for tapered regions.
* The [finish textures](https://utexas.box.com/s/4i85ileasdvstmlln5sbvzptz7keuoy1)
  are wood_grain_1, wood_planks_wall and white_square_tiles. We tile them
  across the room, worktop and cabinet fronts. The [base asset credits](kitchen.md#attribution-and-modifications)
  cover the cabinet, drawer, panels, handles and marble. Lower drawer travel
  is shortened for clearance. Room boundaries, upper cabinetry, mounting
  surfaces and placement are local to EmbodiedOSWorld.


The [optional render assets](rendering.md#assets) include the RooiTou Park
panorama from [Poly Haven](https://polyhaven.com/license) and Metal 009
and Metal 027 from [ambientCG](https://docs.ambientcg.com/license/), all
under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
We remap the steel panels, scale and combine roughness and normal maps,
tint the oven glazing and bake indirect light, ambient occlusion and a
reflection panorama from the stationary room. The RoboCasa attribution
above applies when sharing the resulting kitchen renders or bakes.
