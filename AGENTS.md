# Building scenes and tasks

This file is for coding agents. It covers how to create a new scene and task in EmbodiedOSWorld and prove that they work. People can read [the same guide with more explanation](docs/author.md).

## Setup

In a checkout of the repository, run `uv sync` and put `uv run eow` in front of all commands below. In any other folder, install the command once and write `eow`.

```sh
uv tool install https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
```

Without `uv`, get it first from <https://docs.astral.sh/uv/>. Python programs that import the library then start with `uv run --with https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz`.

On Linux without a screen or a GPU, run `sudo apt-get install -y libosmesa6` and set `MUJOCO_GL=osmesa`.

Robots, models and textures are downloaded when a command first needs them. The commands print JSON and exit with 0 when the result is good, 1 when it is not.

## Work in this order

1. `assets` lists every room and block, from a cup to a whole building, with its options, colors, surfaces and parts. Use only what it lists.
2. Write `scene.json`.
3. `check scene.json --output out/my-scene` reports problems and saves `observer.png`, `external.png`, `plan.png` and, for buildings, one `story_N.png` per story. `observer.png` is taken by the `camera` of the scene file, `external.png` by the robot's outside camera. `plan.png` shows the ground floor with all furniture, and `story_N.png` where robots can go. Fix every problem and read the notes. **Then look at all pictures.** The check finds collisions. Only the pictures show whether the room looks right.
4. Write `task.bddl` and run `check scene.json --task task.bddl`.
5. Write `solve.py` and run `try scene.json task.bddl solve.py --output out/my-scene`. Watch `attempt.mp4`.
6. Also try a solution that does nothing and one that does the wrong thing. Both must fail.
7. `episode scene.json task.bddl episode.json --text "What the user says."` writes the test file.

Copy from `examples/studio` for a room with a worktable, or from `examples/town_library` for a street with a building. Add `--robot tiago` to steps 3 to 7 for a mobile robot.

[Coordinates and units](docs/coordinates.md) says where zero is and which way everything faces.

## scene.json

| Key | Value |
| --- | --- |
| `schema` | `"scene.v1"` |
| `room` | `x` and `y` as `[low, high]`, `floor`, `windows` and `door`. Walls are `east` (+x), `west`, `north` (+y) and `south`. |
| `base` | A built-in room, in place of `room`. Built-in furniture is gray in `plan.png`. |
| `blocks` | `block` and `at`, optionally `name`, `turn`, `on`, `options` and `parts`. One list for furniture, objects, devices and buildings |
| `locations` | `name`, `at` and `size` of an area on the floor, for `in_region` |
| `camera` | `eye` and `target` as `[x, y, z]` above the floor, optionally `fov` |

- Meters and degrees. The robot is at `[0, 0]` and faces +x. The worktable `table.n.02_1` is in front of it and always present. Its surface is 0.40 m in x by 0.62 m in y.
- A block faces -y at `turn` 0. Positive turns are counter-clockwise seen from above. In `plan.png` a black dot marks the front.
- `at` is the center. With `on` it counts from the center of that surface: the name of a block with a top, or a place such as `office:lobby`.
- `options` change a block: `{"block": "cube", "name": "block.n.01_1", "on": "table.n.02_1", "at": [0, 0], "options": {"color": "blue"}}`.
- What a task mentions needs a name such as `cup.n.01_1`: a WordNet word, its sense and a number. Any other name will do for the rest.
- `parts` names doors, drawers and shelves: `"parts": {"drawer_top": "cabinet.n.01_1"}`.
- A fixed arm reaches about 0.75 m, the circle in `plan.png`. Put what it must handle on the worktable.
- Leave 0.6 m in front of doors and drawers, and 0.9 m where TIAGo has to pass.

## Buildings

Describe a building with the block `building`. [A building, story by story](docs/author.md#a-building) has a complete example.

```json
{"block": "building", "name": "shop", "at": [0, 12], "options": {
  "rise": 0.34,
  "floors": [
    {"rooms": {"sales": {"x": [-5, 5], "y": [-4, 4], "floor": "tile", "windows": ["south"]}},
     "doors": [{"from": "outside", "to": "sales", "kind": "automatic_door", "side": "south"}]},
    {"rooms": {"office": {"x": [-5, 5], "y": [-4, 4], "windows": ["north"]}}}],
  "elevators": [{"at": [-3.5, 2.5]}],
  "stairs": [{"at": [2, 1.5]}]}}
```

- `floors` lists the stories, the ground floor first. `x` and `y` of a room are `[low, high]` in meters, counted from the building's `at`. Rooms that touch share the same coordinate. Leave no gap for the wall.
- `floor` of a room is `wood`, `tile`, `paving`, `terrazzo`, `concrete` or `carpet`. A single `room` without a building has the first three.
- Every room name occurs once in a building. Upstairs use names such as `hall_2`.
- `rise` on a room sets its floor higher or lower than its story. Lead into it with an `open` door that has a `width`. It gets steps and a ramp of 12 times the height beside the wall, in the lower room. `"ramp"` is a direction or `"none"`.
- `doors` joins two rooms of one story, or `outside` and a room. `kind` is `open` (no wall, or a doorway if you give `width`), `hinged_door`, `sliding_door` (2.1 m wide) or `automatic_door` (3.2 m wide, with `"badge": true` it opens from the side of `from` only after a press on `<building>:<room in to>_door:badge`). `at` is the coordinate of its middle along the wall.
- An elevator takes 2.1 × 2.1 m and stairs about 2.35 × 4 m. `at` is their middle, and at `turn` 0 people get in from the south. Each stands inside one room on every story, 0.07 m or more from its edges, with 1 m free in front.
- `escalators` takes `{"at": [x, y], "stories": [1, 2], "up": true}`. Each joins two neighboring stories and takes 1.4 × 7.9 m at a story height of 3.4 m. Only robots on legs can ride it.
- `"stories": [1, 3]` limits an elevator to these stories, `[2, 3]` limits stairs. Without it they reach all.
- `rise` of the building puts steps and a ramp at every entrance. Wheels need the ramp and an elevator.
- Turn the entrance toward the street. A `road` has a sidewalk on both sides and is 12.4 m wide in all.
- Furnish with `"on": "shop:sales"`. `at` then counts from the middle of the room. Keep doorways and 0.9 m of passage free.

## Drive a robot

Import the library for anything longer than a few steps.

```python
from embodiedosworld import Robot

robot = Robot("panda")  # Robot() for the one that already runs
position = robot.camera.capture().point(350, 341)
robot.arm.move_tcp(position + [0, 0, .10])
```

To look and move step by step from a shell, keep one robot running in the background. It prints `Ready` when it can be used, and the world stands still between calls.

```sh
eow robot panda                             # leave it running, stop it with Ctrl+C or kill
eow tools                                   # every tool with its arguments
eow call capture '{"camera": "external"}'   # prints where it saved the pictures. Open them
eow call state
```

`call` prints JSON and exits with 0 when the robot accepts, 1 when it refuses and 2 when the command is wrong. After a motion, `call wait` says whether it arrived. `Robot()` in a program uses the same robot. `--scene scene.json` puts it in your scene, and `--window` shows it.

[`examples/stack_blocks.py`](examples/stack_blocks.py) is a complete program, and [the guide](docs/agents.md#write-a-program) lists the calls. [The code map](docs/code.md) says what every file is for.

## Blocks

Everything in a scene is a block. Many also work: doors, elevators, traffic lights, machines, whole buildings. `assets` lists their state and buttons. [Build with blocks](docs/blocks.md) is the full guide, and [How a block works](docs/inside-a-block.md) explains coordinates, materials and functions.

- `"blocks": [{"block": "elevator", "name": "elevator", "at": [2, 3], "turn": 90, "options": {"floors": 4}}]` places one. Use `"on"` with a place such as `office:lobby` to stand something in a room of a building.
- `"ground": "paving"` in place of `room` gives an open site. Use `tiago`, `go2` or `go2_piper` there, as there is no worktable. Other grounds are `asphalt`, `concrete` and `grass`.
- `"gnss": {"latitude": 51.4779, "longitude": 0}` gives the robot satellite positioning.
- TIAGo has wheels. It takes ramps and elevators, never steps or curbs. Leave it 0.9 m.
- `go2`, a robot dog, takes curbs, steps and stairs. [`go2_stairs.py`](examples/street/go2_stairs.py) shows how.
- `go2_piper` is the same dog with an arm. It opens hinged doors, presses buttons and carries small parcels. [`go2_delivery.py`](examples/street/go2_delivery.py) shows how.
- Every robot has the [same methods](docs/hardware.md). `robot.arm` or `robot.base` is `None` if it has no such device.

To write a new block, make a folder with `block.py` and `block.json`. Start from [`examples/blocks/wall_lamp`](examples/blocks/wall_lamp), or from [`examples/blocks/drawer_cabinet`](examples/blocks/drawer_cabinet) if you have a 3D model ([guide](docs/models.md)), and read the methods of `Builder` in [`blocks/builder.py`](src/embodiedosworld/blocks/builder.py).

1. The front faces -y and the origin is on the floor in the middle. All lengths are in meters.
2. Every part that moves is a `motor`, `switch`, `button` or `belt`. Never set positions directly.
3. `step` runs a thousand times per simulated second. Keep it to a few comparisons.
4. `block <folder> --output out/<name>` must print `"ok": true`. **Then look at the three pictures.** Compare them with a photograph of the real thing, name the three worst differences and fix them.
5. `examples/street` has a robot that presses buttons, as a test that a finger can reach yours.

## task.bddl

Declare every object you use, with its type. Put conditions that hold at the start in `:init`. In `:goal`, write `?` before each name. Combine conditions with `and`, `or`, `not`, `forall` and `exists`.

Useful conditions are `ontop`, `inside`, `nextto`, `touching`, `upright`, `open`, `close`, `grasped`, `in_region` and, for blocks, `state`: `(state ?office:elevator floor 3)`. [The predicate list](docs/predicates.md) gives the exact thresholds. `(not (touching ?agent.n.01_1 ?x))` means that the robot has let go.

State the result, not the motion. Include what must not change, such as a mug that stays on the table.

## solve.py

```python
def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]       # the gripper points down at the start
    block = where("block.n.01_1")          # position in meters
    sim.arm.move_tcp(block + [0, 0, .15], down)
    sim.arm.move_tcp(block, down)
    sim.gripper.close()
```

`sim.arm.move_tcp(position, quaternion)`, `sim.gripper.open()` and `close()`, `sim.step(milliseconds)`. TIAGo also has `sim.base`. [Script a robot](docs/motion.md) has the rest. End with the gripper open and away from the object.

Never weaken a goal to make a solution pass. If a correct solution fails, find out why first.

## Light

The complete interface is in [Day and night](docs/author.md#day-and-night).
`speed` sets solar seconds per simulated second; its default, 0, holds time.

`light` works with `room`, `ground` and `base`. Every key is optional.

```json
"light": {"time": "21:30", "date": "2026-06-21", "sky": "clear",
          "lamps": true, "exposure": 0}
```

`time` is local solar time, from `00:00` to `23:59`. The defaults are noon,
June 21, 2026, and latitude 40° north. `gnss.latitude` and `gnss.north` place
and orient the sun. Longitude does not change local solar time. `sky` is
`clear`, `cloudy` or `overcast`. The sun stops lighting below the horizon.
Room windows still admit daylight.

`lamps` controls room, building and street lamps. When omitted, they turn on
below a name-derived solar elevation threshold between 5° and 7°, giving a
small, repeatable stagger. A block that controls its own lamp keeps control.
`exposure` adds stops to the exposure calculated from the scene light.
Without `light`, the scene keeps its original lighting.

Compare light without editing the file:

```sh
uv run eow check examples/night_room.json --light '{"time":"12:00"}'
```

World programs can read `sim.light.state` and call
`sim.light.set(time="21:30")`. This is world state, not a robot tool.
Classic follows only the direction of the sun and the brightness of day.
Other renderers read the lights and sky from the USD stage. In Filament, the eight lamps
nearest the camera cast shadows. A device switch updates direct light;
its bounced light stays cached until an environment change.
