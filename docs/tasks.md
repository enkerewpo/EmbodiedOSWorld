# Tasks and BDDL scoring

A task states what must be true in the world. The evaluator uses [BDDL](https://pypi.org/project/bddl/3.6.0/) to compile the goal and reads [predicates](predicates.md) from MuJoCo ground truth. The client sees the instruction and sensor data.

## Evaluate a drawer

After [setup](setup.md#more-examples), bind the logical top drawer to the bottom drawer. The initial check passes and the goal prints `False`.

```python
from embodiedosworld.predicates import (
    Predicates, load_task,
)
from embodiedosworld.sdk import Simulation

with Simulation(
    "panda", kitchen=True, particles=8
) as sim:
    sim.step(400)
    state = Predicates(sim)
    goal = load_task(
        "tasks/open_drawer.bddl",
        {"drawer_top": "drawer_bottom"},
    )
    start = goal.checks(state, initial=True)
    assert all(start.values())
    print(goal.checks(state))
    print(goal(state))
```

The [problem](../tasks/open_drawer.bddl) uses the local `kitchen` domain. Declare each instance once in `:objects`. Types scope quantified variables. Names default to matching scene entities. Bindings change the entity while preserving the goal label.

`:init` checks the settled state without modifying it. Only `:goal` determines `goal(state)`. Reuse a compiled task serially after stepping or refreshing forward kinematics. Use a kitchen for support checks because tabletop objects can sleep.

## Score an episode

In [changes.json](../episodes/changes.json), `final` paths are relative to the episode. Each active revision must satisfy its entire goal for the last `hold_ticks` consecutive samples. A top-level conjunction reports individual results. An `or` such as [either stacking order](../tasks/showcase_stack.bddl) counts as one condition.

Strict success also requires timely [acknowledgments](events.md) and every temporal check.

| Rule | When it applies |
| --- | --- |
| `always` | Every sample, including the last |
| `forbid` | Reject a false-to-true transition after the source event, including the first step. A preexisting effect needs a separate cleanup rule. |
| `require` | Observe the condition at least once from the source boundary through the inclusive deadline, capped at episode end. |

The [verdict](recording.md) retains retired revisions, first violations, verification ticks and hold counts. Progress is the final fraction of true active conjuncts, or null without active goals.

## Kitchen problems

| Problem | Goal |
| --- | --- |
| [lift_cup](../tasks/lift_cup.bddl) | Hold the upright cup at least 6 cm clear of the table. |
| [move_mug](../tasks/move_mug.bddl) | Leave the mug upright and released on the table next to the bowl. Adapted from `setting_the_table`. |
| [open_drawer](../tasks/open_drawer.bddl) | Open the top drawer to at least 80% of its travel. |
| [open_fridge](../tasks/open_fridge.bddl) | Open the door to at least 80% of its travel. |
| [in_bowl](../tasks/in_bowl.bddl) | Release the upright cup on the bowl's interior floor. |
| [contain_block](../tasks/contain_block.bddl) | Release the block on the bowl floor with its entire geometry inside. |
| [stow_bottle](../tasks/stow_bottle.bddl) | Leave the released, upright bottle inside the fridge and close the door. Adapted from `putting_food_in_fridge`. |
| [pour_water](../tasks/pour_water.bddl) | Transfer at least 80% of the particles to the upright, released bowl on the table. Adapted from `pouring_water_in_a_glass`. |

The three named activities adapt relations from [BEHAVIOR definitions](https://pypi.org/project/bddl/3.6.0/#files). Layouts and thresholds are local. See [checker validation](known-answers.md) for reach and physical solutions.

::: details BDDL activity license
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
:::
