# Block specification

This is version 1 of the format, `block.v1`. [Build with blocks](blocks.md) explains it with examples. A checker enforces the rules marked with ✓.

## Three layers

| Layer | File | Says |
| --- | --- | --- |
| Block | `block.json` and `block.py` | What one thing is, looks like and does |
| Scene | `scene.json` | Which blocks stand where |
| Task | `task.bddl` | What must be true at the end |

Each layer only refers to the one above it. A block knows nothing about scenes, and a scene knows nothing about tasks.

## The folder

```text
vending_machine/
    block.json    the sheet
    block.py      the shape and the logic
```

- The folder name is the name of the block: lower case, words joined by `_`, a noun in the singular, no brand.
- Models and textures can lie beside `block.py` while you work. [Use your own model](models.md) shows how.
- Before you share the block, files over 1 MB [move elsewhere](#assets) and are listed in `block.json`. A block in this repository holds text only. ✓

## block.json

| Key | Needed | Value |
| --- | :---: | --- |
| `schema` | ✓ | `"block.v1"` |
| `description` | ✓ | One line that says what it is and what it can do |
| `author` | ✓ | You, or your project |
| `license` | ✓ | [SPDX name](https://spdx.org/licenses/) of the license of your code |
| `parts` | | Doors, drawers and shelves that a scene may name, as `{"drawer": "the upper drawer"}`. Other names are refused ✓ |
| `properties` | | State that others can read, as `{"name": {"enum": [...]}}` or `{"name": {"type": "integer"}}` |
| `actions` | | Buttons, as `{"name": {"description", "result", "within"}}` |
| `files` | | Assets, see below |

Unknown keys are refused, so a typing mistake is noticed. ✓

## block.py

One class that inherits from `Block`, with the same options for everybody:

| Member | Meaning |
| --- | --- |
| `size` | Width, depth and height in meters. The built block must fit, within 5 cm ✓ |
| Your own lower-case attributes | Options that a scene may set, with their default |
| `build(self, a)` | Makes the parts. Runs once |
| `step(self)` | The logic. Runs every simulated millisecond |
| `places()` | Surfaces and rooms where a scene can put things. The one called `top` also goes by the name of the block |
| `loose` | `True` for things that can be picked up and knocked over, such as a cup |
| `flat` | `True` for things that others may stand on, such as a rug |
| `main` | The part that a task means when it names the block, such as the body of a fridge |
| `clearance` | `True` if the moving parts never rub against each other. They then also push what is in their way |
| `origin` | The point that counts as the position of the block, if it is not the floor |
| `state` | A `dict` with the properties of the sheet ✓ |

It may import `embodiedosworld`, `mujoco`, `numpy` and Python's standard library. It must not open network connections, start programs or write files.

## Conventions

- Meters, kilograms and seconds. `turn` is in degrees, and joints and motors that turn use radians. [Coordinates and units](coordinates.md) has the details.
- The origin is on the floor, in the middle of the block. `+z` points up and the front faces `-y`.
- What a robot can touch is solid. Decoration has no contact.
- Buttons are pressed by 4 N and at least 12 mm wide. Their name is the name of the action.
- Nothing moves by setting a position. What people open by hand, such as a drawer or a fridge, the hand of the robot has to pull. Only what really moves by itself gets a motor, with a top speed and a top force.
- The block behaves the same every time. Random choices use a seed that is an option.

## Assets {#assets}

**Git holds text. Assets live at a lasting public address and are listed with their checksum and license.**

```json
"files": [
  {"path": "snack.glb",
   "url": "https://github.com/someone/their-blocks/releases/download/v1.0/snack.glb",
   "sha256": "9c58254c099b2d211478f50a427fcdde622af24249ff2e94da41fb836f8c857f",
   "license": "CC-BY-4.0", "author": "Someone"}
]
```

`path` is the name that `block.py` uses: `self.files["snack.glb"]`, the same as for a file in the folder. It is downloaded when a scene first needs it, checked and kept on the computer. A file with another checksum is refused. ✓

### Where to put them

| Place | Good for | Address to list |
| --- | --- | --- |
| A public library such as [Poly Haven](https://polyhaven.com) | Materials and scans that exist already | The library's own file address |
| A release of your own GitHub repository | Your models, up to 2 GB each | `https://github.com/<you>/<repository>/releases/download/<tag>/<file>` |
| A Hugging Face dataset | Large collections | `https://huggingface.co/datasets/<you>/<name>/resolve/<commit>/<file>` |

On Hugging Face, write the commit and not `main`, because `main` changes. Links that expire or need an account do not work, such as Google Drive, Dropbox and Discord.

**An address is for ever.** Never replace a file at an address that a block lists. Upload the new one beside it and change `url` and `sha256`.

When a block is accepted here, a maintainer also stores each of its files in this project's [`assets-v2` release](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2), as `<block>-<file>`. If the first address stops working, the copy is used.

### What they look like

- Models are glTF 2.0, as `.glb` or `.gltf` with its textures. Other formats are converted first.
- Textures are JPEG, or PNG where transparency is needed. 1024 pixels are enough for most things and 2048 is the most.
- Aim for less than 50 000 triangles and 20 MB for a block, and 150 000 for a tree or a car. Reduce scans before you upload them.

### Licenses

`license` is an [SPDX name](https://spdx.org/licenses/). Blocks in this repository accept `CC0-1.0`, `CC-BY-4.0`, `Apache-2.0`, `MIT` and `BSD-3-Clause`. ✓ Assets that forbid commercial use or changes can be used in a block of your own repository, but not in one here. Give the author's name when the license asks for it. Do not copy logos or the exact design of a real product.

## Versions

- A block in this repository changes with EmbodiedOSWorld.
- A block in your repository is installed by tag or commit, as in `…/vending_machine@v1.0`. Use a new tag for each change.
- Adding options, properties or actions is fine at any time. Renaming or removing one breaks other people's scenes and needs a new block name or a note in the pull request.
