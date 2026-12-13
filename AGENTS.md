# Building scenes and tasks

This file is for coding agents. It covers how to create a new scene and task in EmbodiedOSWorld and prove that they work. People can read [the same guide with more explanation](docs/author.md).

## Setup

```sh
uv sync
uv run scripts/fetch_assets.py
```

All commands below start with `uv run python -m embodiedosworld.author`. They print JSON and exit with 0 when the result is good, 1 when it is not.

## Work in this order

1. `assets` lists every room, piece of furniture, object, colour, surface and part. Use only what it lists.
2. Write `scene.json`.
3. `check scene.json --output out/my-scene` reports problems and saves `observer.png`, `external.png` and `plan.png`. Fix every problem. **Then look at all three pictures.** The check finds collisions. Only the pictures show whether the room looks right.
4. Write `task.bddl` and run `check scene.json --task task.bddl`.
5. Write `solve.py` and run `try scene.json task.bddl solve.py --output out/my-scene`. Watch `attempt.mp4`.
6. Also try a solution that does nothing and one that does the wrong thing. Both must fail.
7. `episode scene.json task.bddl episode.json --text "What the user says."` writes the test file.

Copy from `examples/studio`, which has all four files. Add `--robot tiago` to steps 3 to 7 for a mobile robot.

## scene.json

| Key | Value |
| --- | --- |
| `schema` | `"scene.v1"` |
| `room` | `x` and `y` as `[low, high]`, `floor`, `windows` and `door`. Walls are `east` (+x), `west`, `north` (+y) and `south`. |
| `base` | A built-in room, in place of `room`. Built-in furniture is grey in `plan.png`. |
| `furniture` | `asset` and `at`, optionally `turn`, `on`, `name` and `parts` |
| `objects` | `asset`, `name`, `on` and `at`, optionally `turn` and `color` |
| `locations` | `name`, `at` and `size` of an area on the floor, for `in_region` |
| `camera` | `eye` and `target` as `[x, y, z]` above the floor, optionally `fov` |

- Metres and degrees. The robot is at `[0, 0]` and faces +x. The worktable `table.n.02_1` is in front of it and always present. Its surface is 0.40 m in x by 0.62 m in y.
- Furniture faces -y at `turn` 0. Positive turns are counter-clockwise seen from above. In `plan.png` a black dot marks the front.
- `at` is the centre. With `on` it counts from the centre of that surface.
- Names look like `cup.n.01_1`: a WordNet word, its sense and a number. Only named things can appear in a task.
- `parts` names doors, drawers and shelves: `"parts": {"drawer_top": "cabinet.n.01_1"}`.
- A fixed arm reaches about 0.75 m, the circle in `plan.png`. Put what it must handle on the worktable.
- Leave 0.6 m in front of doors and drawers, and 0.9 m where TIAGo has to pass.

## task.bddl

Declare every object you use, with its type. Put conditions that hold at the start in `:init`. In `:goal`, write `?` before each name. Combine conditions with `and`, `or`, `not`, `forall` and `exists`.

Useful conditions are `ontop`, `inside`, `nextto`, `touching`, `upright`, `open`, `close`, `grasped` and `in_region`. [The predicate list](docs/predicates.md) gives the exact thresholds. `(not (touching ?agent.n.01_1 ?x))` means that the robot has let go.

State the result, not the motion. Include what must not change, such as a mug that stays on the table.

## solve.py

```python
def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]       # the gripper points down at the start
    block = where("block.n.01_1")          # position in metres
    sim.arm.move_tcp(block + [0, 0, .15], down)
    sim.arm.move_tcp(block, down)
    sim.gripper.close()
```

`sim.arm.move_tcp(position, quaternion)`, `sim.gripper.open()` and `close()`, `sim.step(milliseconds)`. TIAGo also has `sim.base`. [Script a robot](docs/motion.md) has the rest. End with the gripper open and away from the object.

Never weaken a goal to make a solution pass. If a correct solution fails, find out why first.
