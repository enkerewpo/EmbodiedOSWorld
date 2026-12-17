# Let a model build the test

A coding agent such as Codex or Claude Code can build a whole place here: a street, a building with several stories, its entrances, elevator and stairs, and what stands in the rooms. It writes a text file, the check says what is wrong in plain words, and the agent corrects it. You describe what you want in a sentence. Nobody opens a 3D editor.

```text
Read https://embodiedos.world/AGENTS.md.
Build a library on two stories beside a street, with steps and a ramp
at the entrance, an elevator and stairs. Write a task in which the
robot goes from the street to the kids' room upstairs.
Check the scene, solve the task once and show me the video.
```

<Plate photo="library" alt="A library of red brick on two stories beside a street, with steps and a ramp at the entrance and TIAGo in front of the door" caption="The library of the example. Walls, windows, steps, ramp and stairs follow from the list of rooms and doors" />

Any folder will do. The agent installs EmbodiedOSWorld with one command and keeps its files where you asked it. [AGENTS.md](../AGENTS.md) tells it everything it needs. This page explains the same steps for people.

## From a sentence to a place {#from-a-sentence}

| Step | What the agent does | Command | What comes back |
| --- | --- | --- | --- |
| Choose | Looks up what there is | `assets` | Rooms and [64 blocks](blocks.md), from a cup to a whole building, with sizes and options |
| Describe | Turns your sentence into rooms, doors and furniture in a JSON file | | |
| Check | Reads the problems, looks at the pictures and corrects the file | `check` | Problems in plain words, pictures, and a map of where robots can go on every story |
| Prove | Writes a task and a solution, and runs it | `try` | Whether the goal was reached, with a video |
| Use | Writes the test for your system | `episode` | A test file |

Every command prints JSON. Put `uv run eow` in front of it. The agent goes back and forth between the file and the check until nothing is left to correct.

## A building, story by story {#a-building}

The block `building` makes a building from text. You say which rooms each story has and which doors join them. This is a small clinic with a lobby and a pharmacy on the first floor and two exam rooms upstairs.

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "name": "street", "at": [0, 0]},
    {"block": "building", "name": "clinic", "at": [0, 13],
     "options": {
      "rise": 0.34,
      "floors": [
       {"rooms": {
         "lobby": {"x": [-4, 3], "y": [-4, 4.6],
                   "floor": "terrazzo", "windows": ["south"]},
         "pharmacy": {"x": [3, 8], "y": [-4, 4.6],
                      "floor": "tile", "windows": ["east"]}},
        "doors": [
         {"from": "outside", "to": "lobby",
          "kind": "automatic_door", "side": "south"},
         {"from": "lobby", "to": "pharmacy",
          "kind": "hinged_door", "at": -2}]},
       {"rooms": {
         "waiting_room": {"x": [-4, 3], "y": [-1, 4.6],
                          "windows": ["west"]},
         "exam_1": {"x": [-4, 0], "y": [-4, -1],
                    "windows": ["south"]},
         "exam_2": {"x": [0, 3], "y": [-4, -1],
                    "windows": ["south"]}},
        "doors": [
         {"from": "waiting_room", "to": "exam_1",
          "kind": "hinged_door"},
         {"from": "waiting_room", "to": "exam_2",
          "width": 1.2}]}
      ],
      "elevators": [{"at": [-2.7, 3.4]}],
      "stairs": [{"at": [1.6, 2.5]}]
    }},
    {"block": "counter", "name": "reception",
     "on": "clinic:lobby", "at": [-2.4, -1.2]},
    {"block": "desk", "name": "desk",
     "on": "clinic:exam_1", "at": [-1.1, 0], "turn": 90}
  ]
}
```

Walls, windows, floor slabs, roofs, lamps, the facade and its door frames are made from this. So are the holes in the floors for the elevator and the stairs, the guard rails around them, and the steps and the ramp at the entrance.

### Rooms {#rooms}

A room is a rectangle: `x` and `y` as `[low, high]` in meters. All rooms of a building share one zero, which `at` puts somewhere in the scene. Rooms that share an edge share a wall, so the lobby ends at `x` 3 and the pharmacy begins there.

- `floor` is `wood`, `tile`, `paving`, `terrazzo`, `concrete` or `carpet`.
- `windows` lists outside walls: `north` (+y), `south`, `east` (+x) and `west`.
- Stories can have different outlines. Where no room lies above, there is a roof.
- `rise` sets a room higher or lower than the rest of its story, in meters. An `open` door with a `width` leads into it, and gets steps and a ramp on its lower side.
- An L-shaped room is two rooms with an `open` door that has no `width`. Then there is no wall between them.

### Doors and entrances {#doors}

A door joins two rooms, or `outside` and a room. Without `at` it goes into the middle of the wall that both share. `at` is one number along that wall, `x` or `y`.

| `kind` | What it is |
| --- | --- |
| `open` | No wall at all, or a doorway with a frame if you give a `width`. This is the default |
| `hinged_door` | Opens by its handle and swings into the room named in `to`. `width` is 0.94 m unless you say otherwise |
| `sliding_door` | Glass. A hand pulls it aside |
| `automatic_door` | Glass. It opens when a robot or a thing comes near. With `"badge": true` it has a reader, and only a press on its green button opens the door from the side of `from`. People who leave need no badge |

Doors to the outside also need a `side` if the room has several outside walls. A building can have any number of entrances. `rise` lifts the ground floor above the street, 0.34 m in this example. Then every entrance gets a landing with steps and a ramp with a slope of 1:12. `"ramp": "west"` picks its direction, and `"ramp": "none"` leaves it out.

### Elevators, stairs and escalators {#elevators-and-stairs}

`elevators`, `stairs` and `escalators` belong to the whole building, because they join its stories. `at` is the middle and `turn` the side from which people get in: 0 for the south, 90 for the east. An elevator takes 2.1 × 2.1 m. Stairs with a landing halfway take 2.35 × 3.95 m at a story height of 3.4 m. An escalator takes 1.4 × 7.9 m at that height. Each must stand inside one room on every story that it passes, with at least 1 m of space in front.

By default an elevator and stairs reach every story. `stories` limits that: an elevator with `"stories": [1, 3]` passes the second story without a door. An escalator always joins two neighbors, such as `"stories": [1, 2]`. It moves up, or down with `"up": false`.

```json
{"elevators": [{"at": [-2, 4.5], "stories": [1, 3]}],
 "stairs": [{"at": [2, 3.5], "stories": [2, 3]}],
 "escalators": [{"at": [-5.4, 0], "stories": [1, 2]},
                {"at": [-7, 0], "stories": [1, 2], "up": false}]}
```

<Plate photo="station" alt="A hall with two escalators, one carrying a robot dog, an elevator, a glass door with a reader, and steps and a ramp up to a raised room" caption="Escalators, an elevator, a door with a reader, and a room whose floor is higher" />

`story` sets the height from floor to floor. For an elevator, `start` is the story where it waits and `hold` the time in seconds that its doors stay open.

### From the street to every room {#routes}

Stand the building beside a `road`, with the entrance toward the sidewalk. `check` then looks for a way from the robot's start to every room, for a robot on wheels and for one on legs. Wheels need the ramp and the elevator. Legs can also take steps, stairs and escalators. Doors with a reader count as open, because a robot can press the button. A room that nobody can reach is a problem. A room that only legs can reach is a note, because you may want it that way.

<Plate photo="library-map" alt="Map of the second story of the library. Rooms are green where robots on wheels and on legs can go and yellow on the stairs, with walls, names and meters along the edge" caption="One of the maps that the check draws, the second story of the library" />

### Furniture {#furniture}

A room is a place with a name, such as `clinic:lobby`. With `"on": "clinic:lobby"`, `at` counts from the middle of that room. The same names work in tasks: `(in_region ?agent.n.01_1 ?clinic:exam_1)`.

<div class="catalog pair">

<Plate photo="library-1" alt="The library without its upper story: reading room, lobby, café, hall, stair hall and workshop, each with its name" caption="First story of the example" />

<Plate photo="library-2" alt="The upper story of the library: kids' room, landing, gallery, two studies and a meeting room, each with its name" caption="Second story" />

</div>

[`examples/town_library`](../examples/town_library) has the whole scene with street, trees and furniture, a task and its solution. `office` is a ready-made building with furniture, if you do not need your own rooms.

## A single room {#the-scene}

For work at a table, one room around the robot is enough. `room` takes the same keys as the rooms of a building.

```json
{
  "schema": "scene.v1",
  "room": {"x": [-2.6, 3.2], "y": [-2.6, 2.8],
           "floor": "wood", "windows": ["east"]},
  "blocks": [
    {"block": "sofa", "name": "sofa.n.01_1",
     "at": [1.5, -2.05], "turn": 180},
    {"block": "cube", "name": "block.n.01_1",
     "on": "table.n.02_1", "at": [0.06, -0.22],
     "options": {"color": "blue"}}
  ]
}
```

- The robot stands at `[0, 0]` and looks along `+x`, toward the east wall. Its worktable, `table.n.02_1`, is always there.
- Lengths are in meters and `turn` is in degrees. At 0 degrees a block faces south, along `-y`.
- With `on`, `at` counts from the center of that surface.
- Write `"base": "apartment"` in place of `room` to start from a room that comes with EmbodiedOSWorld. `patio`, `connected` and `kitchen` work too.

<div class="catalog pair">

<Plate clip="build" alt="A study is put together: walls, sofa, bookcases and objects appear one after another, an armchair that touches the wall turns red and moves" caption="The scene file of examples/studio, entry by entry. The armchair stood too close to the wall" />

<Plate clip="solve" alt="Panda puts a blue and a yellow block into a wooden box beside a red mug while a list of three goals fills up" caption="Its solution, 2.4 times faster, with the goals as they come true" />

</div>

## The check

`check` first reads the file and names all mistakes in it at once. Then it builds the scene, lets it settle for a second and looks again. Each message says where the mistake is and, if it can, what to write in its place.

```text
there is a gap of 0.20 m between lobby and pharmacy on story 1. Walls need
  no room of their own, so give both rooms the same coordinate there
elevator takes 2.10 by 2.10 m around [2.6, 3] on every story and must stand
  inside one room. On story 1 it cuts the walls of lobby and pharmacy.
  Try "at": [1.88, 3.00]
no robot can get from its start to clinic:pharmacy. The way ends near
  [3.0, 13.4]. Look for a missing door or for something that stands in the way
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

New rooms use the same materials and renderers as the built-in ones. On a Linux machine with a GPU and Blender, the first camera picture computes the light in the room and stores it. Without Blender, ceilings stay dark and the light is flatter. [Rendering](rendering.md) explains the options.

## A complete example {#example}

[examples/studio](../examples/studio) holds a scene, a task, a solution and an episode. These two commands check and solve it.

```sh
uv run eow check \
  examples/studio/scene.json \
  --task examples/studio/tidy.bddl --output out/studio
uv run eow try \
  examples/studio/scene.json examples/studio/tidy.bddl \
  examples/studio/solve.py --output out/studio
```

Then [run the episode](connect.md#run-a-pair) against your own system. The recording keeps a copy of the scene, so it can be replayed on another machine.

## Day and night {#day-and-night}

<Plate clip="day-night" alt="The street from morning until night: the sun moves on, the windows and signs light up, a robot crosses" caption="The street from 9:00 to 21:12, path traced with Cycles" />

Add `light` to a scene with `room`, `ground`, or `base`. Every field is optional.
Omitting `light` preserves the original lighting until a program or event changes it.

```json
"light": {"time": "21:30", "date": "2026-06-21", "speed": 0,
          "sky": "clear", "lamps": true, "exposure": 0}
```

| Field | Meaning and default |
| --- | --- |
| `time` | Local solar time, `HH:MM` or hours from 0 inclusive to 24 exclusive; default noon. |
| `date` | Calendar date in `YYYY-MM-DD`; default `2026-06-21`. |
| `speed` | Solar seconds per simulated second; a nonnegative number, default 0 (hold time). For example, 60 advances one solar minute per simulated second. |
| `sky` | `clear` (default), `cloudy`, or `overcast`. |
| `lamps` | `true` or `false` for room, building, and street lamps. When omitted, each lamp turns on below its own solar elevation threshold between 5° and 7°, determined by its name. This gives a small, repeatable stagger. Devices with their own switches retain control. |
| `exposure` | Finite exposure compensation in stops after camera metering; default 0. |

`gnss.latitude` sets latitude, default 40° north. `gnss.north` rotates north
counterclockwise from +y in degrees, default 0. Longitude does not change local
solar time. Time advances with simulation steps, including date changes at
midnight; pausing the simulation pauses the solar clock. The sun stops providing
direct light below the horizon, while the sky changes through twilight into night.

World programs can change any of these fields. Unspecified fields keep their
current values. These calls change the world; they are not robot tools.

```python
sim.light.set(time="18:00", speed=60)
sim.step(1000)
state = sim.light.state
sim.light.set(speed=0, lamps=True)
```

`state` includes the current settings, `sun_height` in degrees, `phase`
(`day` at or above 6°, `twilight` from −6° to below 6°, otherwise `night`),
and `lamps_on`, a list of illuminated fixture names. Before lighting is enabled,
`state` is `None`. Direct sun follows time continuously; the sky and bounced
light update at fixed five-minute solar-time intervals.

An [episode event](events.md#light-changes) applies the same fields at its
scheduled tick, without sending a task instruction or requiring acknowledgment:

```json
{"seq": 7, "tick": 2000, "op": "light",
 "light": {"time": "21:30", "speed": 0, "lamps": true}}
```

Preview an override or several times without editing the scene file:

```sh
uv run eow check examples/night_room.json --light '{"time":"12:00"}' --output out/noon
uv run eow check examples/night_room.json --times 06:00,12:00,18:00,23:00 --output out/day-night
```

`--times` holds each requested time for capture. It writes pictures into folders
such as `out/day-night/06-00` and includes each time, light state, and picture paths
in the JSON report. `--light` overrides the file first; `--times` then replaces its
time and holds the clock. `uv run eow assets` lists all light fields and defaults.

Classic follows the direction of the sun and the brightness of day. Other
renderers read lights and sky from the USD stage. In Filament, the eight lamps
nearest the camera cast shadows. A device switch updates direct light; its
bounced light stays cached until an environment change. See [lamps](blocks.md#lamps)
for light output, color temperature, and switches.

The camera meters exposure automatically; `exposure` adds the requested offset.
