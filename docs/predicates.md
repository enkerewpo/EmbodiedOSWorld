# Task predicates

The [checker](../src/embodiedosworld/predicates.py) evaluates these 18 atoms at one physics boundary. Use [episode rules](tasks.md#score-an-episode) for conditions that must persist.

```python
from embodiedosworld.predicates import Predicates
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)
    print(Predicates(sim).test("closed", "drawer_top"))  # True
```

## Contact and containment

| Atom | Condition |
| --- | --- |
| `touching a b` | Active rigid contact within 1 mm on named geoms or direct body geoms. Excludes flex. |
| `ontop a b` | Contact normal from b to a has z ≥ 0.8. Relative speeds ≤ 3 cm/s and 0.3 rad/s. On tables and other fixed surfaces, a's center of mass projects inside the footprint. |
| `in a b` | Stable support on the interior floor. The cylinder or box base fits the 16-sided opening within 1 mm. The top may protrude. |
| `inside a b` | Every geom bounding-box corner fits the moving `<b>_inside` site or vessel interior from floor to rim within 1 mm. Conservative for curves. No shelf collision test. |
| `grasped a`, `released a` | Both fingers touch, or neither touches. One finger satisfies neither. |

## Pose and motion

| Atom | Condition |
| --- | --- |
| `in_region a site` | Body origin lies in the oriented box site. |
| `grasped_in_region a site` | Both `in_region` and `grasped` at this tick. |
| `nextto a b` | Distinct bodies with origins ≤ 15 cm apart horizontally and ≤ 5 cm vertically. |
| `open j`, `closed j` | Bounded joint travel ≥ 80% or ≤ 5% from the lower limit. |
| `upright a` | Local z within 15° of world z. |
| `lifted a table` | Lowest bounding-box corner clears the table by ≥ 6 cm. Grasp is separate. |

## Blocks

| Atom | Condition |
| --- | --- |
| `state block property value` | A [block](blocks.md) reports this value, for example `(state ?office:elevator floor 3)` or `(state ?line running false)`. Each block's `block.json` lists its properties. For a list, such as the open doors of a locker, the value has to be in it. |

## Contents

| Atom | Condition |
| --- | --- |
| `filled a water` | At least 80% of all particles in a. |
| `no_spill a` | All particles in a. |
| `spilled water` | Positive [PBF](liquid.md) spill volume, excluding airborne water. |
| `volume_at_least a threshold` | PBF volume in a reaches a finite nonnegative threshold in mL. |

Bind a declared threshold object to a number in BDDL. Episode rules accept `["volume_at_least", "bowl", 64]` directly. Read `Predicates.volume_ml` for current amounts.

[Rigid beads](../src/embodiedosworld/scenes/compose.py) count once, preferring the narrowest containing vessel. Centers must be inside the walls, ≥ 6 mm above the outer bottom and below the rim. Escaped beads stay in the denominator. Without beads or liquid, both retention checks fail.
