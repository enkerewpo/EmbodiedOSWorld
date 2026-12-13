# Private kitchen tasks

The episode checker uses [standalone BDDL 3.6.0](https://pypi.org/project/bddl/3.6.0/)
to parse problems, compile logical expressions and expand typed variables. The
[MuJoCo backend](../src/embodiedosworld/predicates.py) evaluates atoms against the
current simulation. Keep problem files, bindings and per-condition results on
the evaluator side. A client only needs the current instruction and sensor data.

## Evaluate a task

Run this example from the repository root after fetching the robot and kitchen
assets. The five basic tasks use the same kitchen. The pouring task also needs a
nonempty initial batch of particles in the cup.

```python
from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True, particles=8) as sim:
    sim.step(400)
    state = Predicates(sim)
    goal = load_task("tasks/open_drawer.bddl", {"drawer_top": "drawer_bottom"})
    assert all(goal.checks(state, initial=True).values())
    print(goal.checks(state))  # {'(open drawer_top)': False}
    print(goal(state))         # False
```

To run the same example in the [modeled kitchen](modeled-kitchen.md),
use `Simulation("panda", kitchen="modeled", legacy_objects=True, particles=8)`.
This configuration uses the original primitive vessels, bottle and rigid
beads. Its only extra kitchen asset is the oak tabletop texture, available
with `uv run scripts/fetch_kitchen.py --oak-only`.

In a private episode set `"kitchen": "modeled"` and `"legacy_objects": true`
for the legacy tabletop. Omit `legacy_objects` for the textured vessel set
and the glass-based liquid demonstration. The [worker](connect.md) and
[known-answer runner](known-answers.md) accept `--kitchen modeled` to
preserve the original object set automatically.

`load_task` uses the local `kitchen` domain. Declare every instance once in
`:objects` and group names of each type on the same line. Instance names
default to their matching scene names. The optional map above rebinds the
logical drawer to a different slide while retaining the original expression in
the output. Types define the scope for variables such as
`(forall (?c - cup.n.01) (upright ?c))`. The backend relies on explicit
bindings and performs no taxonomy search or automatic object sampling.

The checker validates `:init` at the settled start. Only `:goal` contributes to
`goal(state)`. Each top-level conjunct has a separate Boolean result. Use one
compiled task per serial evaluator and reuse its state reader across steps.
Call `sim.step()` or refresh derived quantities with `mj_forward` before reading.
Use the kitchen scene for contact grading. The lightweight tabletop scene can
put stationary objects to sleep when particles are enabled and its fixed bowl
has no dynamic contact with the table.

## Examples and provenance

The [known-answer suite](known-answers.md) exercises each problem with both
robots. These are local exercises with independently constructed geometry. The named
BEHAVIOR references identify goal patterns in `bddl/activity_definitions/<name>/problem0.bddl`
in the [3.6.0 source distribution](https://pypi.org/project/bddl/3.6.0/#files).
Only the represented relations carry over. Scene layouts, object counts and
success thresholds are local choices. No BEHAVIOR scene assets are used.

| Problem | Success condition | Origin |
| --- | --- | --- |
| [lift_cup](../tasks/lift_cup.bddl) | Hold the upright cup at least 6 cm clear of the table. | Local grasp and lift test. |
| [move_mug](../tasks/move_mug.bddl) | Leave the mug upright and released on the table next to the bowl. | Adapts the table placement and adjacency relations from `setting_the_table`. |
| [open_drawer](../tasks/open_drawer.bddl) | Open the top drawer to at least 80% of its travel. | Local articulated fixture test. |
| [open_fridge](../tasks/open_fridge.bddl) | Open the door to at least 80% of its travel. | Local hinge test. |
| [in_bowl](../tasks/in_bowl.bddl) | Release the upright cup on the bowl's interior floor. | Local open-vessel test. |
| [contain_block](../tasks/contain_block.bddl) | Release the block on the bowl floor with its entire geometry inside. | Local support and containment test. |
| [stow_bottle](../tasks/stow_bottle.bddl) | Leave the released, upright bottle inside the fridge and close the door. | Reduces `putting_food_in_fridge` to a single bottle and an explicit door joint. |
| [pour_water](../tasks/pour_water.bddl) | Transfer at least 80% of the particles to the upright, released bowl on the table. | Adapts the supported, filled vessel from `pouring_water_in_a_glass`. |

In the [showcase stack](../tasks/showcase_stack.bddl) task, “stack the two cups”
allows either cup on top. BDDL's `or` groups two complete support chains.
Either `cup` rests on `cup2` and `cup2` rests on the table, or `cup2` rests on
`cup` and `cup` rests on the table. Both cups must be upright and released in
either case. The checker reports the disjunction as one condition and requires
the full goal to hold for the episode's configured number of consecutive ticks.

The checks describe states. For instance, moving the bowl can also satisfy the
adjacency relation. A task that requires a particular sequence must add
history checks. [The example episode](../episodes/changes.json) separately
requires a sustained lift and checks for spills throughout the episode.
The [predicate tests](../tests/test_predicates.py) exercise a physical cup
lift and controlled state changes for the other examples. Those changes test
the checker alone. They do not establish that a given robot can reach every
fixture or solve every task.

## Predicate definitions

| Atom | Test at a single sample |
| --- | --- |
| `touching a b` | Active rigid contact between geoms directly on the named bodies or the exact named geom. Contact distance must be at most 1 mm. Flex contacts are excluded. |
| `ontop a b` | Such a contact has a normal from b to a with world z component at least 0.8. For the tabletop, the centre of mass of a must project within its footprint. Relative body linear speed is at most 3 cm/s and relative angular speed at most 0.3 rad/s. Release is checked separately. |
| `in a b` | For open vessels, a must be stably supported as for `ontop` with active upward contact on b's interior floor. The supporting cylinder or box's entire base footprint, projected in b's frame, must fit all 16 sides of the opening within 1 mm. The top may protrude. Rim support, hovering and a centre alone do not qualify. Check upright and release separately. |
| `inside a b` | Every corner of each geom's local bounding box on a fits inside b's moving box site `<b>_inside` or the vessel's 16-sided interior from floor to rim, with 1 mm tolerance. This conservative test can reject a close fit for curved objects. It does not check interior shelf collisions. |
| `in_region a site` | The origin of body a lies within the named MuJoCo box site, in the site frame. [Delivery](scenes.md#connected) uses this for the base and cube. |
| `grasped_in_region a site` | Both fingers touch a at the same sample at which its origin lies in the region. |
| `nextto a b` | Distinct body origins are within 15 cm horizontally and 5 cm vertically. |
| `open j`, `closed j` | The bounded joint is at or above 80% or at or below 5% of travel, respectively. In between both tests are false. The lower limit is closed. |
| `grasped a`, `released a` | Both finger bodies touch a, or neither does, respectively. A single finger satisfies neither. This contact test alone cannot establish a stable hold. |
| `upright a` | Local positive z is within 15 degrees of world positive z. |
| `lifted a table` | The lowest transformed bounding-box corner on a clears the highest point of the tabletop by at least 6 cm. |
| `filled a water` | At least 80% of all simulated drop centres are in a. The only particle group is `water`. |
| `no_spill a` | All simulated drop centres are in a. A zero-particle scene fails both particle predicates. |

[Particle counting](../src/embodiedosworld/scene.py) uses the cup, mug or
bowl's moving local polygon. Centres must lie strictly inside its walls, at
least 6 mm above its outer bottom and strictly below its rim. Each bead
belongs to at most one vessel. The narrowest opening takes priority, so a
full cup placed in a bowl keeps its contents. The denominator
is the initial number of simulated drops, including any that have escaped.
These spheres approximate granular transfer. The test measures retained
particles, independent of vessel capacity or tilt.

## Upstream notice

BDDL activity definitions are distributed under the
[MIT license](https://github.com/StanfordVL/bddl/blob/master/LICENSE).

MIT License

Copyright (c) 2021 Stanford Vision and Learning Lab

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


## Liquid predicates

On a [PBF scene](liquid.md), `filled vessel water` and `no_spill vessel`
use current particle membership. They require at least 80% and exactly 100%
of the initial sample count in that vessel, respectively. `spilled water`
tests whether any particles currently rest outside the vessels on a support.
It excludes the airborne fraction. A final-state test alone cannot detect a spill that later reenters a vessel.
`Predicates.volume_ml("bowl")` returns a continuous amount in mL.
An episode rule can use `["volume_at_least", "bowl", 64]`. Within BDDL
bind a declared threshold object to a number in mL via the task bindings.
The [three new problems](showcase.md) use final 200 ms holds.
