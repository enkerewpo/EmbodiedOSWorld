# Use your own model and textures

You have a 3D model from Blender, a scanner or a library, and you want it to do something. This page turns such a model into a working block: a cabinet whose drawers a robot pulls open.

<Plate clip="drawers" alt="TIAGo takes the handle of the top drawer, backs away and the drawer slides out" caption="The finished block. The cabinet is a model from Poly Haven. The handles and everything that works are 43 lines of Python." />

## Where the files are

| What | Where it is |
| --- | --- |
| Your own models and textures | In the folder of your block, beside `block.py` |
| Files that a block lists in `block.json` | At their web address. A copy is in `~/.cache/embodiedosworld/files` after the first use |
| Blocks you installed with `eosworld add` | `~/.cache/embodiedosworld/blocks` |
| Robots | `third_party/menagerie` |
| Kitchen models and textures | `third_party/kitchen` |
| Pictures and scans for the built-in rooms | `~/.cache/embodiedosworld/packs`, from the [release](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2) |

Set `EMBODIEDOSWORLD_CACHE`, `EMBODIEDOSWORLD_ASSETS` or `EMBODIEDOSWORLD_KITCHEN` to keep the cache, the robots or the kitchen files in another folder.

## 1. Put the model into a folder

```text
drawer_cabinet/
    block.json
    block.py
    drawer_cabinet.gltf
    drawer_cabinet.bin
    textures/
        drawer_cabinet_diff_1k.jpg
        ...
```

The model is glTF 2.0: one `.glb` file, or a `.gltf` with the files it names. Blender exports both. `self.files` finds everything in the folder by its path, for example `self.files["textures/drawer_cabinet_diff_1k.jpg"]`.

**The textures come with the model.** A glTF file says which picture gives the color, the roughness, the metal and the relief, and the block uses them as they are. You do not assign anything by hand.

What should move has to be an object of its own in the model, with a name. Here there are five: `drawer_cabinet` and `drawer_cabinet_drawer_01` to `_04`. In Blender, select the faces, press P to separate them, and name the new object.

## 2. Show it

```python
from embodiedosworld.blocks import Block

MODEL = "drawer_cabinet.gltf"


class DrawerCabinet(Block):
    size = (1.15, .50, 1.89)      # width, depth, height in meters

    def build(self, a):
        a.scan(self.files, MODEL, only="drawer_cabinet")
        a.collide((0, 0, 1.122), (1.08, .46, .018))   # one shelf
```

`a.scan` is what you see. `only` takes a single object of the file. `a.collide` is what a robot can touch: an invisible box with its middle and its size. A few boxes are enough, and they are much faster than thousands of triangles.

## 3. Make the drawer slide

```python
        drawer, self.top = a.joint(
            "drawer_1", (0, 0, 1.028), axis=(0, -1, 0),
            limit=.32, slide=True)
        drawer.scan(self.files, MODEL, only="drawer_cabinet_drawer_01")
        drawer.collide((0, -.225, 1.028), (1.03, .03, .148))
        drawer.handle(0, -.24, 1.028, length=.2, finish="steel")
```

`a.joint` is for everything that a hand moves: drawers, doors, lids. It gives you two things. `drawer` is the part, and whatever you put into it moves with it. `self.top` tells your code how far it is open. This one slides up to 32 cm toward the front, because the front is `-y`. Without `slide=True` it turns like a door, and `limit` is in radians.

Nothing drives it. The robot has to take the handle and pull, against friction and the weight of the drawer. The model has no handle that a gripper could hold, so the last line adds one.

You give all positions as if the drawer were closed, in the [coordinates of the block](coordinates.md#blocks).

## 4. Report what happened

```python
    def step(self):
        is_open = self.top.position > .25
        self.state = {"drawer_1": "open" if is_open else "closed"}
```

`step` runs once per simulated millisecond. Here it only reads how far the drawer is out. A washing machine does more in the same place: it keeps `self.door.locked = True` while the drum turns.

In `block.json`, name the parts and the states, so that agents and tasks can refer to them.

```json
"parts": {"drawer_1": "top drawer"},
"properties": {"drawer_1": {"enum": ["open", "closed"]}}
```

## 5. Check it, then let a robot try

```sh
eosworld block examples/blocks/drawer_cabinet --output out/cabinet
```

This pulls every joint with the force of one hand and saves three pictures. It answers `drawer_1: a hand opens it`.

```sh
eosworld try examples/drawers/scene.json examples/drawers/open.bddl \
  examples/drawers/pull.py --robot tiago --output out/drawers
```

This is the film above. [`pull.py`](../examples/drawers/pull.py) takes the handle, closes the gripper and drives backward. [`open.bddl`](../examples/drawers/open.bddl) says that the drawer has to be open at the end. [The block](../examples/blocks/drawer_cabinet) has all four drawers.

## When something has a button or a motor

Some things do move by themselves, such as an elevator or an automatic door. They use `a.button` and `a.motor` instead, and `step` connects them.

```python
    def build(self, a):
        leaf, self.motor = a.motor("leaf", (0, 0, 0), axis=(1, 0, 0),
                                   limits=(0, .9), speed=.5)
        leaf.scan(self.files, "door.glb", only="leaf")
        self.button = a.button("open", (.7, -.02, 1.1))

    def step(self):
        if self.button.pressed:
            self.motor.target = .9
```

A finger presses the button, `step` notices it, and the motor moves the model. [How a block works](inside-a-block.md#function) follows this through a vending machine. Describe each button under `actions` in `block.json`, and `eosworld block` presses it and checks the result.

## Only a texture, no model

For simple shapes, make a material from photographs and use its name like any other.

```python
brick = a.finish("brick", color=self.files["color.jpg"],
                 roughness=self.files["rough.jpg"],
                 normal=self.files["normal.jpg"], tile=1.2)
a.box(brick, (0, 0, .5), (2, .3, 1))
a.picture(self.files["menu.png"], (0, -.16, 1.4), .4, .6)
```

`tile=1.2` means that one photograph covers 1.2 m. `a.picture` puts an image on the front of something, such as a label or a screen.

## Before you share it

Git is a poor place for large files. List everything over 1 MB in `block.json`, with its address, checksum and license. The code stays the same, because `self.files` uses the same names for both.

```json
"files": [
  {"path": "drawer_cabinet.bin",
   "url": "https://dl.polyhaven.org/file/…/drawer_cabinet.bin",
   "sha256": "3460b9fe…", "license": "CC0-1.0",
   "author": "Poly Haven"}
]
```

[Block specification](block-spec.md#assets) has the places and licenses that work.

## If it looks wrong

| You see | Reason |
| --- | --- |
| Lying on its side or facing the wall | The model does not follow glTF's axes. Use `turn=180`, or export it again with +Y up |
| Far too large or small | It is not in meters. Use `scale=.01` for centimeters |
| `no object named …` | The message lists the names that the file has |
| `… needs …` | The `.gltf` names a file that is neither in the folder nor listed in `files` |
| Gray, without pictures | You see the Classic renderer, which has plain colors. [Filament and Cycles](rendering.md) show the textures |
