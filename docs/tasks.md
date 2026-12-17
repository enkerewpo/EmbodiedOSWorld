# Tasks and scoring

A task says what should be true at the end. For example, the bottle stands upright in the refrigerator and the door is closed. Your system receives the instruction as plain text. The worker checks the result against the true positions in the simulator, which your system never sees.

**You write the tasks.** Any scene, any robot, any combination of conditions. The ones below are examples that come with a working solution, so you can see that they are possible.

## Example tasks {#the-tasks}

<div class="catalog">

<Plate title="Go up to the third floor" clip="exit" alt="The elevator doors open and TIAGo drives out" caption="From the street. On wheels, only the elevator gets you there" />

<Plate title="Open locker 7" clip="locker" alt="TIAGo presses a key and door 7 of the parcel locker springs open" caption="Wait for the green light, cross, press the right key" />

<Plate title="Stop the line in time" clip="stop" alt="TIAGo presses the stop button of a conveyor" caption="Before anything falls off the belt" />

<Plate title="Stack two cups" clip="stack" alt="UR5e sets one cup on top of another" caption="Both upright and released, one on the other" />

<Plate title="Pour water" clip="pour" alt="Panda tilts an orange mug and water runs into a blue bowl" caption="At least 80% of the water in the bowl" />

<Plate title="Stow a bottle" clip="fridge" alt="Panda puts a bottle into the open refrigerator" caption="Upright in the refrigerator, door closed" />

</div>

| Task file | The robot has to |
| --- | --- |
| [lift_cup](../tasks/lift_cup.bddl) | Hold the cup upright, at least 6 cm above the table. |
| [move_mug](../tasks/move_mug.bddl) | Leave the mug upright on the table beside the bowl. |
| [open_drawer](../tasks/open_drawer.bddl) | Pull the top drawer out to at least 80% of its travel. |
| [open_fridge](../tasks/open_fridge.bddl) | Open the refrigerator door to at least 80% of its travel. |
| [in_bowl](../tasks/in_bowl.bddl) | Put the cup in the bowl, upright and released. |
| [contain_block](../tasks/contain_block.bddl) | Put a block in the bowl so that no part sticks out. |
| [stow_bottle](../tasks/stow_bottle.bddl) | Put the bottle upright in the refrigerator and close the door. |
| [pour_water](../tasks/pour_water.bddl) | Pour at least 80% of the water into the bowl and leave the bowl on the table. |
| [showcase_stack](../tasks/showcase_stack.bddl) | Stack two cups in either order. |
| [deliver_block](../tasks/scenes/deliver_block.bddl) | Carry a cube to the outdoor table and come back inside. |
| [third_floor](../examples/street/third_floor.bddl) | Go from the street to the third floor. |
| [parcel](../examples/street/parcel.bddl) | Cross at the green light and open door 7 of the parcel locker. |
| [stop_line](../examples/factory/stop_line.bddl) | Stop the conveyor before one of three blocks falls off. |

## How a task is written

Goals use [BDDL](https://pypi.org/project/bddl/3.6.0/), the language of the BEHAVIOR benchmark. This is the goal of `open_drawer`.

```lisp
(:goal (and
    (open ?cabinet.n.01_1)
))
```

`cabinet.n.01_1` is the name of one drawer. Names follow WordNet, as in BEHAVIOR, and end with a number.

Things that work report their state, so a task can ask for that too. This is the goal of `stop_line`.

```lisp
(:goal (and
    (state ?line running false)
    (ontop ?block.n.01_1 ?line:belt)
    (ontop ?block.n.01_2 ?line:belt)
    (ontop ?block.n.01_3 ?line:belt)
))
```

Try it with its solution:

```sh
eosworld try examples/factory/scene.json examples/factory/stop_line.bddl examples/factory/stop_line.py
```

Conditions combine with `and`, `or`, `not` and quantifiers. The [predicate list](predicates.md) explains what `open`, `ontop` or `upright` measure in millimeters and degrees.

You can check a goal from Python. The drawer starts closed, so this prints `False`. It needs the [compact kitchen](setup.md#more-examples).

```python
from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True, particles=8) as sim:
    sim.step(400)
    goal = load_task("tasks/open_drawer.bddl")
    print(goal(Predicates(sim)))
```

To write your own, [let a model build the test](author.md).

## How an episode is scored {#score-an-episode}

The episode file links each instruction to a goal and can add rules that must hold along the way. An episode passes when all of these are true.

1. Every task that is still active at the end meets its goal. The goal has to hold for a set time, usually 200 ms, so a cup that is falling over does not count.
2. No rule was broken at any simulation step.
3. Every instruction was acknowledged in time.

| Rule | Meaning | Example |
| --- | --- | --- |
| `always` | Must be true at every step | Do not spill the cup. |
| `forbid` | Must not become true after an event | Do not open the drawer after it was canceled. |
| `require` | Must be true at least once by the deadline, inclusive | Close the drawer within 200 ms. |

Add `"maintain": true` to a `require` rule to keep checking it after the first success, through the last tick. For example, the [first episode](../episodes/changes.json) requires the drawer to close within 200 ms of cancellation and stay closed. If it is already closed at cancellation, even a brief half-opening fails: the drawer is no longer `closed` even though it has not reached the `open` threshold. Without `maintain`, meeting the deadline once is enough.

Saying that a task is finished earns nothing. Only the state of the room counts. [Recordings](recording.md) shows where to find the reason for a failure.

The scoring itself is tested with scripted robots that do a task right, and others that make one deliberate mistake, such as spilling briefly. Run them with `eosworld run scripts/check_tasks.py`.

::: details Credits and BDDL license
`move_mug`, `stow_bottle` and `pour_water` adapt relations from the BEHAVIOR activities `setting_the_table`, `putting_food_in_fridge` and `pouring_water_in_a_glass`. The layouts and thresholds are ours.

BDDL activity definitions are distributed under the [MIT license](https://github.com/StanfordVL/bddl/blob/master/LICENSE).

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
