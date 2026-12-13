# Command line

Run commands from the checkout. The launcher checks OpenGL, downloads verified assets and runs a scored Panda episode. Use the [setup guide](setup.md) for prerequisites.

```sh
uv run eow quickstart --help
./quickstart --scene apartment
```

## Launcher and worker

`./quickstart` wraps `uv run --locked eow quickstart`. For a custom episode, start a [worker and client](connect.md#run-a-pair).

```sh
uv run python -m embodiedosworld.server --help
```

| Option | Values |
| --- | --- |
| `--clock` | `lockstep` (default) or `realtime` |
| `--kitchen` | `legacy` (launcher default), `episode` (worker default) or `modeled` (both) |
| `--scene` | `apartment`, `patio` or `connected` instead of `--kitchen` |
| `--port` | Worker port, default 50051. Use 0 for automatic selection. |
| `--record-fps` | Worker [recording rate](data.md). Add `--privileged` for poses and masks. |
| `--source` | Worker recording label, `os` or `teleop` |

Worker arguments are `episode output`. Use a fresh directory. Exit status 0 means valid pass, 1 valid failure and 2 invalid trial. Setup errors also return nonzero.

## Scripts

Use `uv run` before each path.

| Script | Options |
| --- | --- |
| [scripts/client.py](../scripts/client.py) | `--address`, `--noop` |
| [scripts/demo.py](../scripts/demo.py) | Choose `--robot`, `--pour` or `--cloth`. Set `--particles` and `--radius` for beads. |
| [scripts/check_tasks.py](known-answers.md) | `--robot`, `--task`, `--output`, `--no-video`, `--kitchen` |
| [scripts/bench.py](../scripts/bench.py) | `--steps`, `--frames`, `--robot`, `--particles`, `--radius` |
| [scripts/profile_particles.py](../scripts/profile_particles.py) | `--steps` |
| [scripts/bench_kitchen.py](../scripts/bench_kitchen.py) | `--robot`, `--steps`, `--frames`, `--backend`, `--kitchen` |

Set `EMBODIEDOSWORLD_ASSETS` for Menagerie models and `EMBODIEDOSWORLD_KITCHEN` for fixtures. See [asset setup](setup.md#more-examples), [renderers](rendering.md), [showcases](showcase.md) and [Blender replay](replay.md).
