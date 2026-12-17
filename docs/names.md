# Command line

Every command starts with `eow`, short for EmbodiedOSWorld. Run it from the checkout as `uv run eow …`. `uv run eow --help` lists the commands, and `uv run eow check --help` explains one.

## Try it

| Command | What it does |
| --- | --- |
| `./quickstart` | Finds OpenGL, then runs `eow quickstart` |
| `eow quickstart` | Downloads what is missing and runs a first episode |

Both take `--json`, `--clock realtime` and either `--kitchen legacy` or `--scene apartment`, `patio` or `connected`.

## Build and check

These print JSON. They exit with 0 when the result is good and with 1 when it is not.

| Command | What it does |
| --- | --- |
| `eow assets` | Lists robots, rooms, grounds and blocks |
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
| `eow robot panda` | Simulates a robot that stays until you stop it, for the two commands below, `eow mcp` and `Robot()` |
| `eow tools`, `eow call TOOL '{…}'` | Lists the tools of the robot that runs, or [uses one](agents.md#try-the-tools-by-hand) |
| `eow serve episode.json OUTPUT` | Runs a test and waits for your system over gRPC |

`eow robot` and `eow mcp` also take `--scene FILE`, `--kitchen real` and `--window`. `eow serve` takes these options.

| Option | Values |
| --- | --- |
| `--clock` | `lockstep` or `realtime`. Without it, the clock of the episode file |
| `--layout` | 1, 2 or 3, for an episode with several layouts of the scene. 1 by default |
| `--port` | 50051 by default. 0 picks a free one |
| `--kitchen`, `--scene` | Another place than the one in the episode file |
| `--record-fps` | Also [records for training](data.md). Add `--privileged` for true positions and masks |
| `--source` | Label of the recording, `os` or `teleop` |
| `--no-observer-video` | Skips the separate observer video and its encoding. The system's sensor frames stay the same |
| `--window` | Shows the robot at work in a window, with the lockstep clock only. It changes neither the timing nor the score |

`OUTPUT` must be a new folder. `eow serve` exits with 0 for a valid pass, 1 for a valid failure and 2 for an invalid run.

## Check ray tracing

`eow render-capabilities` probes hardware ray tracing without loading a scene and prints the result as JSON. See [Rendering profiles](render-profiles.md).

| Option | Values |
| --- | --- |
| `--backend` | `auto`, `ovrtx`, `metal-rt` or `vulkan-rt`. By default `EOW_RT_BACKEND`, otherwise `auto` |
| `--profile` | `realtime-rt` or `pathtrace-reference`. By default the active `EOW_RENDER_PROFILE` if it is one of these, otherwise `realtime-rt` |
| `--require raytrace` | Exits with 2 if hardware ray tracing is unavailable |

## Scripts

| Script | What it does |
| --- | --- |
| [`fetch_assets.py`](../src/embodiedosworld/downloads/fetch_assets.py), [`fetch_kitchen.py`](../src/embodiedosworld/downloads/fetch_kitchen.py), [`fetch_render.py`](../src/embodiedosworld/downloads/fetch_render.py) | Download everything at once, for a computer that will be offline |
| [`demo.py`](../scripts/demo.py), [`showcase.py`](../scripts/showcase.py) | [Scripted demonstrations](showcase.md) |
| [`collect_data.py`](../scripts/collect_data.py), [`view_data.py`](../scripts/view_data.py), [`export_data.py`](../scripts/export_data.py), [`teleop.py`](../scripts/teleop.py) | [Collect data](data.md) |
| [`train_act.py`](../scripts/train_act.py), [`evaluate_act.py`](../scripts/evaluate_act.py) | [Train a policy](training.md) |
| [`replay.py`](../scripts/replay.py), [`render_gallery.py`](../scripts/render_gallery.py) | [Pictures](rendering.md) |
| [`check_tasks.py`](../scripts/check_tasks.py), [`check_scenes.py`](../scripts/check_scenes.py) | Test the scoring with scripted robots |

Run them with `uv run` in front.

## Settings

| Variable | Meaning |
| --- | --- |
| `EOW_RENDERER` | `auto`, `classic` or `filament`. See [Rendering](rendering.md) |
| `EMBODIEDOSWORLD_CACHE`, `EMBODIEDOSWORLD_ASSETS`, `EMBODIEDOSWORLD_KITCHEN` | [Where downloaded files are kept](models.md#where-the-files-are) |
