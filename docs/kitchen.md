# Kitchen scene

The [modeled kitchen](modeled-kitchen.md) adds a 900 mm counter, articulated
appliances and a shared physical window to the optional `kitchen="modeled"` scene.

The kitchen adds a working cabinet, two drawers, a refrigerator, a counter with a
recessed sink, a sealed bottle and a flexible towel to the robot's work table.
Run these commands from a checkout after installing the project dependencies.

```sh
python scripts/fetch_assets.py
python scripts/fetch_kitchen.py
python -m pytest tests/test_kitchen.py
```

The kitchen fetcher reads five files from one RoboCasa365 revision. It checks
the byte length and SHA-256 of every file and skips valid cached files. Set
`EMBODIEDOSWORLD_KITCHEN` for both the fetcher and the simulator to change the
default cache at `third_party/kitchen`. Scene construction works offline after
the kitchen and robot assets have been fetched.

```python
from embodiedosworld.camera import Camera
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(500)
    rgb = Camera(sim, "kitchen").render()
    closeup = sim.camera.render()
```

## Geometry and controls

Lengths use metres and angles use radians. The kitchen faces negative Y.
The counter is 0.83 m above the floor. The bottle starts upright on the table,
0.17 m along X and 0.075 m along Y from the initial cup axis. The bottle frame
is at its bottom centre. The towel starts above the counter.

The following passive joints share their names with the moving bodies. All
start closed at zero and open in the positive direction. Each storage volume
is a transparent box site. Drawer sites follow their drawers.

| Fixture | Joint | Upper limit | Interior site |
| --- | --- | --- | --- |
| Refrigerator | `fridge_door` | 1.65 rad | `fridge_inside` |
| Cabinet | `cabinet_left`, `cabinet_right` | 1.57 rad each | `cabinet_inside` |
| Top drawer | `drawer_top` | 0.42 m | `drawer_top_inside` |
| Bottom drawer | `drawer_bottom` | 0.42 m | `drawer_bottom_inside` |
| Sink | Fixed | — | `sink_inside` |

The refrigerator site spans all shelves. Containment alone cannot establish
shelf contact. The sink has a static faucet with no water source. The towel uses
a 4 × 3 MuJoCo flex grid with edge constraints and a mass of 60 g. Its material
response has no calibration against physical fabric. The table position depends
on the robot. Some fixtures lie beyond the reach of fixed-base arms.

## Attribution and modifications

The RoboCasa Team publishes [RoboCasa365 assets under CC BY 4.0](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license)
and [code under MIT](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/LICENSE).
The scene uses their assets. It imports no RoboCasa Python modules. When sharing
the scene or derived assets, retain the credit, source links, [CC BY 4.0 license
link](https://creativecommons.org/licenses/by/4.0/) and change notices, including
any further changes. See the [license terms](https://creativecommons.org/licenses/by/4.0/legalcode.en).

The [fetch manifest](../scripts/fetch_kitchen.py) pins all five SHA-256 digests
at revision `8471065f52d088a0070d310c0d6ed599d099089e`. The cache preserves
the original files. The simulator makes the adaptations below in memory.

| Original asset | Bytes | Use and changes |
| --- | ---: | --- |
| [Cabinet](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_hinge.xml) | 2,397 | Retain the case geometry, offset the pivots and reverse the left hinge axis for positive opening. |
| [Drawer](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/drawer.xml) | 2,689 | Rescale the case and tray for clearance. Reverse the slide axis, limit travel and add a front panel. |
| [Shaker panel](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_panels/shaker.xml) | 1,514 | Reorient the leaf and trims, resize and mirror them across the cabinet. |
| [Bar handle](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/handles/bar_handle.xml) | 851 | Scale the cylinders to 75% and rotate the drawer pulls. |
| [Marble](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/counters/counter_with_opening/visuals/marble.png) | 68,301 | Tile the unmodified image on the counter. |
| **Total** | **75,752** | File payload, excluding network overhead and robot models. |

The fixture parser selects geometry and joint parameters. It supplies local
materials, contact properties, names and sites. The counter geometry, sink,
refrigerator shell and shelves, room, bottle and towel are local models. This
layout is specific to EmbodiedOSWorld. The upstream task suite and separate
asset archives are outside the scope of this scene.

Soroush Nasiriany, Sepehr Nasiriany, Abhiram Maddukuri and Yuke Zhu describe
the upstream framework in [RoboCasa365](https://arxiv.org/abs/2603.04356), ICLR 2026.

## Validation

The [scene tests](../tests/test_kitchen.py) sample each joint at 21 positions,
including both limits, while the other four joints remain closed. They check
for unintended contact, verify that the drawer sites move and check that the
bottle and towel settle under gravity. A separate dynamics test drops a free
block into the top drawer. Applying 9 N directly to the slide for 0.4 s moved
the block and drawer about 88 mm together in the local run.

A local smoke test with Python 3.12.13 and MuJoCo 4.1.0 built one kitchen for
each of Panda, UR5e, Gen3, xArm7, PiPER and TIAGo in one process. Each scene
advanced 500 steps of 1 ms with the arm at home, no liquid particles and no
rendering. All six reached 0.5 s with zero MuJoCo warnings. Scene construction
took 0.235–1.590 s and the 500 steps took 0.193–0.482 s per scene on a shared
arm64 host. These single measurements include variable host load.

In a separate check, each robot moved to the cup, closed its gripper at a
14 N command, lifted by 0.10 m and held for 200 steps. The cup rose
99.78–99.91 mm across the six trials. Reaching the handles, opening a door
with the gripper and completing a storage task remain untested.
