# How a block works

A block is one Python class with two methods. `build` puts the thing together, once. `step` runs every simulated millisecond and decides what happens. This page follows one block, the vending machine, from its files to a can in the tray.

## One thing, three sides

<Inside />

All three come from the same lines of `build`. Each line says what a part is, where it is and how large it is. The simulator then knows how it looks, what collides with it and what can move.

| A line in `build` | You see | A robot touches | It moves |
| --- | --- | --- | --- |
| `a.box` | A painted panel | The same panel | No |
| `a.picture` | A printed label | Nothing | No |
| `a.button` | A cap with a lit ring and a number | The cap | 5 mm in, on a spring |
| `a.joint` | Whatever you put into it | The same | When a hand pulls it, like a drawer or a door |
| `a.motor` | Whatever you put into it | The same | To a target, with a top speed and a top force |
| `a.display` | Digits | Nothing | The right digit lights up |
| `a.scan` | A 3D model with its textures | Nothing, until you add `a.collide` | With the part it is in |

The last line is how a large model gets in. A scan has too many triangles to collide with, so you put a few invisible boxes where it is solid. Put a scan into a motor and it moves. [Use your own model and textures](models.md) does this step by step.

## Where things are

Everything is in meters. The zero is on the floor, in the middle of the block. Seen from the front, `x` goes right, `y` goes back and `z` goes up, so the front faces `-y`.

```python
#                x     y     z     middle of the button
a.button("key_1", (.305, -.39, 1.28), label=1)
```

You never convert coordinates. Parts inside a door or a drawer are written where they are when it is closed, in the same meters. The scene then moves the whole block.

```json
{"block": "vending_machine", "name": "drinks",
 "at": [4, 2], "turn": 90},
{"block": "bottle", "on": "office:lobby", "at": [0.2, 0]}
```

`at` and `turn` put it on the ground. With `on`, `at` counts from the middle of a place that another block offers, such as a tabletop or a room. A block can hold others: the building contains the elevator, and the elevator contains its doors and buttons. [Coordinates and units](coordinates.md) covers the rest.

## Colors, materials and textures

The first word of every shape is a finish, such as `enamel`, `steel`, `oak` or `pane`. More than 50 come with the code, and a block can define its own.

```python
brick = a.finish("brick", color=self.files["Diffuse.jpg"],
                 roughness=self.files["Rough.jpg"],
                 normal=self.files["nor_gl.jpg"], tile=1.2)
a.wall(brick, x=(0, 6), y=(0, .3), z=(0, 3))
```

`tile` says how many meters one photograph covers. A brick therefore has the same size on a low wall and on a tall one, and nobody has to unwrap a surface. Scans keep the textures that came with them.

All three renderers read the same list. [Classic](rendering.md) uses the plain color. Filament and Cycles use the photographs for color, relief and roughness.

`self.files` holds every file beside `block.py`, and every file that `block.json` lists with an address. Listed files are downloaded when a scene first needs them. [Where the files are](models.md#where-the-files-are) has a table.

## From a press to a can {#function}

<Loop />

This is the `step` of the vending machine, shortened.

```python
def step(self):
    for n, key in self.keys.items():
        if key.pressed and self.chosen is None:
            self.chosen, self.since = n, self.time    # remember the choice
    if self.chosen and self.time > self.since + 6:
        self.chosen = None                            # refill after 6 s
    for n, fall in self.falls.items():
        fall.target = self.drop[n] if n == self.chosen else 0
    self.shown.show(self.chosen or "--")
    down = self.chosen and self.falls[self.chosen].arrived
    self.state = dict(tray="full" if down else "empty")
```

To give a thing a function, you need three parts: something to read, something to remember and something to set.

| Read | Remember | Set |
| --- | --- | --- |
| `button.pressed`, `button.down` | Your own attributes, such as `self.chosen` | `motor.target` |
| `sensor.occupied` | `self.time`, in seconds | `light.on` |
| `motor.position`, `motor.blocked` | | `display.show(…)` |
| | | `belt.speed` |

`self.state` tells everybody else what is going on. A task can ask for it, as in `(state ?drinks tray full)`.

**Why motors and not positions?** You could simply set a door to “open”. Then it would jump, and pass through a robot that stands in the way. A motor pushes with a limited force, so an elevator door that meets a robot stops and opens again.

## How we know that it works

`block.json` promises what each button does, for example that `key_1` fills the tray within 4 seconds. The check builds the block, presses every button with 4 N and waits for that promise.

```sh
uv run eow block vending_machine --output out/vending
```

## Where this is in the code

| File | What it does |
| --- | --- |
| [`blocks/library/`](https://github.com/enkerewpo/EmbodiedOSWorld/tree/main/src/embodiedosworld/blocks/library) | The blocks, one folder each. Start with [`vending_machine`](../src/embodiedosworld/blocks/library/devices/vending_machine/block.py) |
| [`blocks/block.py`](../src/embodiedosworld/blocks/block.py) | What every block has: size, options, places, state |
| [`blocks/builder.py`](../src/embodiedosworld/blocks/builder.py) | The `a` in `build`: shapes, finishes, pictures, scans, motors, buttons |
| [`blocks/devices.py`](../src/embodiedosworld/blocks/devices.py) | What `step` reads and sets |
| [`blocks/running.py`](../src/embodiedosworld/blocks/running.py) | The loop above, in 30 lines |
| [`blocks/store.py`](../src/embodiedosworld/blocks/store.py) | Finds blocks by name and downloads their files |
| [`scenes/files.py`](../src/embodiedosworld/scenes/files.py) | Reads a scene file and puts every block in its place |
| [`author/block.py`](../src/embodiedosworld/author/block.py) | The check that presses the buttons |

Next, [write one yourself](blocks.md#write-a-block). The [wall lamp](../examples/blocks/wall_lamp) has 20 lines.

## Lamps

`a.light("lamp", (0, -.05, 1.6), (.16, .24), lumens=800, kelvin=3000)`
makes a warm lamp. `lumens` is its light output. The default is zero, which
only glows, as an indicator does. `kelvin` is its color temperature, 4000 by
default. Set the returned device's `on` to switch it. With scene `light`,
the lamp lights its surroundings from its glass and follows its moving body.
Buttons, LEDs and screens keep their indicator behavior.
