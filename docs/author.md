# Let a model build the test

A coding agent such as Codex or Claude Code can build a new room here, put furniture and objects in it, write the task in BDDL and run it. You describe the test you want in a sentence. Nobody opens a 3D editor.

```text
Read AGENTS.md. Build a small study with a window, and a task in which
the robot tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate clip="build" alt="A study is put together: walls, sofa, bookcases and objects appear one after another, an armchair that touches the wall turns red and moves" caption="The scene file of the example, entry by entry. The armchair stood too close to the wall" />

<Plate clip="solve" alt="Panda puts a blue and a yellow block into a wooden box beside a red mug while a list of three goals fills up" caption="The solution of the example, 2.4 times faster, with the goals as they come true" />

</div>

[AGENTS.md](../AGENTS.md) tells the agent everything it needs. This page explains the same steps for people.

## What the agent works with

| Step | Command | What comes back |
| --- | --- | --- |
| Choose | `assets` | Rooms, 20 pieces of furniture and 10 kinds of objects, with sizes and surfaces |
| Build | `check` | Problems in plain words, two pictures and a floor plan |
| Prove | `try` | Whether a solution reaches the goal, with a video |
| Use | `episode` | A test file for the system you want to evaluate |

Every command prints JSON. Put `uv run python -m embodiedosworld.author` in front of it.

## The scene

A scene file names a room, its furniture and the objects in it. This is enough for a room with a window, a sofa and a blue block.

```json
{
  "schema": "scene.v1",
  "room": {"x": [-2.6, 3.2], "y": [-2.6, 2.8],
           "floor": "wood", "windows": ["east"]},
  "furniture": [
    {"asset": "sofa", "name": "sofa.n.01_1",
     "at": [1.5, -2.05], "turn": 180}
  ],
  "objects": [
    {"asset": "block", "name": "block.n.01_1", "color": "blue",
     "on": "table.n.02_1", "at": [0.06, -0.22]}
  ]
}
```

- The robot stands at `[0, 0]` and looks along `+x`, toward the east wall. Its worktable, `table.n.02_1`, is always there.
- Lengths are in meters and `turn` is in degrees. At 0 degrees furniture faces south, along `-y`.
- With `on`, `at` counts from the center of that surface.
- Write `"base": "apartment"` in place of `room` to start from a room that comes with EmbodiedOSWorld. `patio`, `connected` and `kitchen` work too.

## The check

`check` builds the scene, lets it settle for a second and looks for mistakes. These are real messages from writing the example below.

```text
bookcase_3 overlaps a wall by 18 cm. Move it.
armchair_7 overlaps a wall by 2 cm. Move it.
```

It also reports objects that start inside each other or fall over, doors that cannot open, names that do not exist, starting conditions that are false and goals that are already met. For a fixed arm it says which objects the hand can reach from above.

## The task

The goal is written in [BDDL](tasks.md#how-a-task-is-written) and uses the names from the scene file.

```lisp
(:goal (and
    (forall (?block.n.01 - block.n.01)
        (inside ?block.n.01 ?basket.n.01_1))
    (ontop ?mug.n.04_1 ?table.n.02_1)
))
```

## The proof

A task that nobody can solve is useless as a test. The agent therefore writes a solution and runs it.

```python
def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]
    block = where("block.n.01_1")
    sim.arm.move_tcp(block + [0, 0, .15], down)
    sim.arm.move_tcp(block, down)
    sim.gripper.close()
```

`try` passes only if the goal stays true for 200 ms after `solve` returns. The solution may read true positions. The system you test later cannot.

## How it looks

New rooms use the same materials and renderers as the built-in ones. On a Linux machine with a GPU and Blender, the first camera picture computes the light in the room and stores it. That took a minute and a half for this study. Without Blender, ceilings stay dark and the light is flatter. [Rendering](rendering.md) explains the options.

## A complete example {#example}

[examples/studio](../examples/studio) holds a scene, a task, a solution and an episode. These two commands check and solve it.

```sh
uv run python -m embodiedosworld.author check \
  examples/studio/scene.json \
  --task examples/studio/tidy.bddl --output out/studio
uv run python -m embodiedosworld.author try \
  examples/studio/scene.json examples/studio/tidy.bddl \
  examples/studio/solve.py --output out/studio
```

Then [run the episode](connect.md#run-a-pair) against your own system. The recording keeps a copy of the scene, so it can be replayed on another machine.
