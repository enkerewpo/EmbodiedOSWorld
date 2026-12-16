# Build with blocks

A block is a thing together with the way it works. A cup can be lifted, a drawer slides, and an elevator has doors, buttons that light up and the program that moves them. Everything in a scene is a block, from a book to an office building.

Put blocks into a scene file and you have a street, an office with three stories or a breakfast table. Nobody opens a 3D editor, and there is no large asset pack to download.

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "name": "street", "at": [0, 0]},
    {"block": "crosswalk", "name": "crossing", "at": [0, 0]},
    {"block": "traffic_light", "at": [2.4, -3.9]},
    {"block": "office", "name": "office", "at": [0, 16],
     "options": {"floors": [["lobby"], ["office", "meeting"]]}},
    {"block": "desk", "name": "desk",
     "on": "office:meeting", "at": [0, 1]},
    {"block": "mug", "on": "desk", "at": [0.2, 0]}
  ]
}
```

<Plate photo="blocks-home" :tall="2250" alt="Furniture and objects, each on its own plinth: sofa, armchair, tables, chairs, bookcases, fridge, oven, plants, cups, mug, glass, bottles, bowl, plate, book, basket and parcel" caption="Furniture and objects, each scaled to its plinth" />

<Plate photo="blocks" :tall="1700" alt="Buildings, streets, doors, elevators, devices and street furniture, each on its own plinth, and one empty plinth for yours" caption="Buildings, streets, devices and machines, each scaled to its plinth" />

`at` is in meters and `turn` in degrees. With `on`, a block stands on another one, and `at` counts from the middle of that surface. Blocks face south, along `-y`, until you turn them. `options` change a block, for example its size, its stories or its color.

`office` is a finished building with furniture. To design your own, use `building` and [describe it story by story](author.md#a-building): rooms, doors, entrances, elevators and stairs.

## The blocks that come with it

64 blocks are ready to use.

| Kind | Blocks |
| --- | --- |
| Furniture | `sofa` · `armchair` · `dining_table` · `dining_chair` · `desk` · `coffee_table` · `side_table` · `counter` · `sideboard` · `bookcase` · `open_shelf` · `fridge` · `oven` · `microwave` · `rug` · `plant` · `small_plant` · `planter_box` · `garden_table` · `garden_bench` |
| Objects | `cup` · `mug` · `glass` · `bottle` · `small_bottle` · `bowl` · `plate` · `book` · `basket` · `cube` · `parcel` |
| Buildings | `building` from a description of its [rooms and doors](author.md#a-building) · `office` with furniture, stairs and elevator · `apartments` in sandstone, red or white · `cafe` · `automatic_door` · `sliding_door` · `hinged_door` · `stairs` · `ramp` · `elevator` · `escalator` |
| Street | `intersection` · `road` · `crosswalk` · `traffic_light` · `street_lamp` · `parked_car` · `tree` · `hedge` · `bench` · `trash_can` · `bollard` · `hydrant` · `bike_rack` · `power_box` |
| Devices | `coffee_machine` · `washing_machine` · `vending_machine` · `parcel_locker` · `access_gate` · `workstation` |
| Industry | `conveyor` · `pallet_rack` |

`uv run eow assets` prints every block with its options, its size, its state and what its buttons do.

## Write a block

A block is a folder with two small files. [How a block works](inside-a-block.md) explains what happens with them, step by step. This is a whole one, [`examples/blocks/wall_lamp`](../examples/blocks/wall_lamp).

`block.py` says what it looks like and how it behaves.

```python
from embodiedosworld.blocks import Block


class WallLamp(Block):
    """A lamp with a push button that turns itself off."""
    size = (.2, .12, 1.8)
    seconds = 30.  # how long the lamp stays on

    def build(self, a):
        a.box("iron", (0, 0, .9), (.2, .08, 1.8))
        self.lamp = a.light("lamp", (0, -.05, 1.6), (.16, .24))
        self.button = a.button("push", (0, -.05, 1.1))
        self.off_at = 0.

    def step(self):
        if self.button.pressed:
            self.off_at = self.time + self.seconds
        on = self.time < self.off_at
        self.lamp.on = self.button.light.on = on
        self.state = dict(lamp="on" if on else "off")
```

`build` runs once. `step` runs every millisecond of simulated time. Class attributes such as `seconds` become options in a scene file.

`block.json` says the same thing to people, agents and the checker.

```json
{
  "schema": "block.v1",
  "description": "wall lamp with a push button and a timer",
  "author": "Yulong Han",
  "license": "Apache-2.0",
  "properties": {"lamp": {"enum": ["on", "off"]}},
  "actions": {
    "push": {"description": "turns the lamp on for a while",
             "result": {"lamp": "on"}, "within": 1}
  }
}
```

`properties` and `actions` mean what they mean in the W3C's [Thing Description](https://www.w3.org/TR/wot-thing-description/). An action has the name of its button, the state that it leads to and the time it may take in seconds.

### What you can put in it

| Call | Makes |
| --- | --- |
| `box`, `disc`, `rod`, `oval`, `wall` | Solid shapes in one of the finishes. `wall` leaves openings for doors and windows |
| `finish` | A material of your own, from a color or from photographs for color, relief and roughness |
| `picture` | An image on a surface: a label, a menu or a lit screen |
| `scan` | A model from a glTF file with its textures, or one object of it |
| `joint` | A part that a hand moves, such as a drawer, a door or a lid |
| `motor` | A part that slides or turns to a target, with a top speed and a top force |
| `belt` | A surface that carries what lies on it |
| `button` | A button on a spring that a finger has to push |
| `light`, `display` | Lamps, and screens that switch between pictures |
| `sensor` | A field that notices the robot, as in front of an automatic door |
| `block` | Another block inside this one, as the building holds the elevator |

The [phone](../examples/blocks/phone) is a longer example with pictures on its screen, incoming calls and five buttons.

### From a button to an effect {#functions}

This is the heart of a block. A button, a few lines of logic, and something in the world changes. In the vending machine it is this.

```python
if key.pressed:
    self.chosen = n             # which drink
fall.target = self.drop[n]      # its can goes down into the tray
self.shown.show(self.chosen)    # the screen shows the number
```

[Follow the press to the can](inside-a-block.md#function)

<Functions />

The robot presses the real button with its finger. Nothing happens if it misses, and the sheet tells your test what should have happened.

### Check it

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

The check builds the block, compares its size and state with the sheet, makes sure that no button is hidden, presses every button with 4 N and waits for the promised result. It saves pictures from three sides.

```text
floor_3: sends the car to floor 3 (16.4 s)
```

Ask a coding agent to do all of this. [AGENTS.md](../AGENTS.md#blocks) tells it how.

## Use somebody else's block

```sh
uv run eow add github.com/someone/their-blocks/revolving_door@v1.0
```

Then write `"block": "revolving_door"` in a scene. A block contains Python that runs on your computer, so read it first. A scene file never installs a block by itself.

A block that is still in progress needs no installation. Give its folder, counted from the scene file: `"block": "./blocks/revolving_door"`.

## Where models and textures live {#large-files}

While you work, put them beside `block.py`. [Use your own model and textures](models.md) goes through it step by step.

In git there is only text. A block that you share lists its models and textures by address, checksum and license. They can be in a GitHub release, on Hugging Face or in a library such as Poly Haven. Each is downloaded once, when a scene first needs it, and refused if the checksum differs.

```json
"files": [
  {"path": "red_brick_03/Diffuse.jpg",
   "url": "https://dl.polyhaven.org/file/…/red_brick_03_diff_1k.jpg",
   "sha256": "9c58254c…", "license": "CC0-1.0", "author": "Poly Haven"}
]
```

So cloning the repository stays quick, and a scene fetches only what it shows. [The specification](block-spec.md#assets) has the rules.

## Share it

[Contribute](contribute.md) takes you through it step by step. Send the folder as a pull request, or keep it in your own repository and add a line to the table below. The [roadmap](roadmap.md) lists blocks that we would like to have.

### Blocks from the community {#community}

| Block | What it is | Install |
| --- | --- | --- |
| *Yours?* | | |

## Lamps {#lamps}

`a.light("lamp", (0, -.05, 1.6), (.16, .24), lumens=800, kelvin=3000)`
makes a warm lamp. `lumens` is its light output. The default is zero, which
only glows, as an indicator does. `kelvin` is its color temperature, 4000 by
default. Set the returned device's `on` to switch it. With scene `light`,
the lamp lights its surroundings from its glass and follows its moving body.
Buttons, LEDs and screens keep their indicator behavior.

[Day and night](author.md#day-and-night) describes scene lighting, the solar clock, runtime changes, and previews.
