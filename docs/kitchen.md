# Compact kitchen

<Plate photo="compact" alt="Panda in the compact kitchen" caption="Panda in the compact kitchen" />

A small kitchen with a refrigerator, a cabinet, two drawers, a sink, a sealed bottle and a cloth towel. [Your first episode](first-episode.md) uses it.

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

For appliances that open, see the [modeled](modeled-kitchen.md) and [textured](kitchen-assets.md) kitchens.

## Geometry and controls

The counter faces −Y at 0.83 m. The bottle starts 170 mm along X and 75 mm
along Y from the cup. The uncalibrated 60 g towel uses a 4 × 3 flex grid.
All joints start closed at zero and open with positive travel.

| Fixture | Joint | Upper limit | Interior site |
| --- | --- | --- | --- |
| Refrigerator | `fridge_door` | 1.65 rad | `fridge_inside` |
| Cabinet | `cabinet_left`, `cabinet_right` | 1.57 rad each | `cabinet_inside` |
| Top drawer | `drawer_top` | 0.42 m | `drawer_top_inside` |
| Bottom drawer | `drawer_bottom` | 0.42 m | `drawer_bottom_inside` |
| Sink | Fixed | — | `sink_inside` |

Drawer sites move with their trays. `fridge_inside` spans all shelves,
so check contact separately. The faucet has no supply. Fixed arms have limited
reach. See [joint tests](../tests/test_kitchen.py) and [measurements](scene-measurements.md#compact-kitchen).

## Attribution and modifications

The [fetcher](../scripts/fetch_kitchen.py) verifies lengths and SHA-256 at revision
`8471065f52d088a0070d310c0d6ed599d099089e`. Set `EMBODIEDOSWORLD_KITCHEN`
for both commands and simulation to override `third_party/kitchen`.
Cached files stay unchanged and support offline use.

The RoboCasa Team publishes [RoboCasa365 assets under CC BY 4.0](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license)
and [code under MIT](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/LICENSE).
When redistributing, retain the team credit, sources, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
and these and subsequent change notices. See [terms](https://creativecommons.org/licenses/by/4.0/legalcode.en).

| Original asset | Bytes | Use and changes |
| --- | ---: | --- |
| [Cabinet](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_hinge.xml) | 2,397 | Retain the case geometry, offset the pivots and reverse the left hinge axis for positive opening. |
| [Drawer](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/drawer.xml) | 2,689 | Rescale the case and tray for clearance. Reverse the slide axis, limit travel and add a front panel. |
| [Shaker panel](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_panels/shaker.xml) | 1,514 | Reorient the leaf and trims, resize and mirror them across the cabinet. |
| [Bar handle](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/handles/bar_handle.xml) | 851 | Scale the cylinders to 75% and rotate the drawer pulls. |
| [Marble](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/counters/counter_with_opening/visuals/marble.png) | 68,301 | Tile the unmodified image on the counter. |
| **Total** | **75,752** | File payload, excluding network overhead and robot models. |

EmbodiedOSWorld supplies materials, contacts, names, sites, layout and remaining models.
Only assets come from the upstream framework.

Soroush Nasiriany, Sepehr Nasiriany, Abhiram Maddukuri and Yuke Zhu describe
the upstream framework in [RoboCasa365](https://arxiv.org/abs/2603.04356), ICLR 2026.
