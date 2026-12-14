# Command line

Every command starts with `eow`, short for EmbodiedOSWorld. Run it from the checkout as `uv run eow …`. `uv run eow --help` lists the commands, and `uv run eow check --help` explains one.

## Try it

| Command | What it does |
| --- | --- |
| `./quickstart` | Finds OpenGL, then runs `eow quickstart` |
| `eow quickstart` | Downloads what is missing and runs a first episode |

Both take `--clock realtime` and either `--kitchen modeled` or `--scene apartment`, `patio` or `connected`.

## Build and check

These print JSON. They exit with 0 when the result is good and with 1 when it is not.

| Command | What it does |
| --- | --- |
| `eow assets` | Lists rooms, grounds and blocks |
| `eow block NAME` | Builds one block and presses its buttons. Takes a name or a folder |
| `eow add github.com/OWNER/REPO/FOLDER@TAG` | Installs a block from GitHub |
| `eow check scene.json` | Reports what is wrong with a scene. Add `--task goal.bddl` to check a goal too |
| `eow try scene.json goal.bddl solve.py` | Runs your solution and scores it |
| `eow episode scene.json goal.bddl episode.json --text "…"` | Writes the test file |

`--output FOLDER` saves pictures, or a video with `try`. `--robot` chooses the robot.

## Connect a system

| Command | What it does |
| --- | --- |
| `eow urdf go2 FOLDER` | Writes a robot with its meshes as URDF |
| `eow mcp --robot panda` | Simulates a robot and offers it to an MCP client |
| `eow serve episode.json OUTPUT` | Runs a test and waits for your system over gRPC |
| `eow tools`, `eow call TOOL '{…}'` | Inside a [trial](agents.md#trial), lists the robot's tools or uses one |

`eow mcp` also takes `--scene FILE` or `--kitchen real`. `eow serve` takes these options.

| Option | Values |
| --- | --- |
| `--clock` | `lockstep` (default) or `realtime` |
| `--port` | 50051 by default. 0 picks a free one |
| `--kitchen`, `--scene` | Another place than the one in the episode file |
| `--record-fps` | Also [records for training](data.md). Add `--privileged` for true positions and masks |
| `--source` | Label of the recording, `os` or `teleop` |

`OUTPUT` must be a new folder. `eow serve` exits with 0 for a valid pass, 1 for a valid failure and 2 for an invalid run.

## Scripts

| Script | What it does |
| --- | --- |
| [`fetch_assets.py`](../src/embodiedosworld/downloads/fetch_assets.py), [`fetch_kitchen.py`](../src/embodiedosworld/downloads/fetch_kitchen.py), [`fetch_render.py`](../src/embodiedosworld/downloads/fetch_render.py) | Download everything at once, for a computer that will be offline |
| [`demo.py`](../scripts/demo.py), [`showcase.py`](../scripts/showcase.py) | [Scripted demonstrations](showcase.md) |
| [`collect_data.py`](../scripts/collect_data.py), [`view_data.py`](../scripts/view_data.py), [`export_data.py`](../scripts/export_data.py), [`teleop.py`](../scripts/teleop.py) | [Collect data](data.md) |
| [`train_act.py`](../scripts/train_act.py), [`evaluate_act.py`](../scripts/evaluate_act.py) | [Train a policy](training.md) |
| [`replay.py`](../scripts/replay.py), [`render_gallery.py`](../scripts/render_gallery.py), [`bake_kitchen.py`](../scripts/bake_kitchen.py) | [Pictures](rendering.md) |
| [`check_tasks.py`](../scripts/check_tasks.py), [`check_scenes.py`](../scripts/check_scenes.py) | Test the scoring with scripted robots |

Run them with `uv run` in front.

## Settings

| Variable | Meaning |
| --- | --- |
| `EOW_RENDERER` | `auto`, `classic` or `filament`. See [Rendering](rendering.md) |
| `EMBODIEDOSWORLD_CACHE`, `EMBODIEDOSWORLD_ASSETS`, `EMBODIEDOSWORLD_KITCHEN` | [Where downloaded files are kept](models.md#where-the-files-are) |
