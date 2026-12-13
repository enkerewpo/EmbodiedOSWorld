# EmbodiedOSWorld

**Connect a robot OS or coding agent to MuJoCo and test whether it changes course when a user revises or cancels a task mid-motion.**

<p align="center"><a href="docs/modeled-kitchen.md"><img src="docs/media/modeled-kitchen.jpg" width="520" alt="TIAGo reaching over the island in the modeled kitchen, rendered with Filament"></a></p>

[Documentation](https://enkerewpo.github.io/EmbodiedOSWorld/) · [Run Panda](#quick-start) · [Explore the scenes](docs/scenes.md) · [Connect an agent](#coding-agents) · [Watch Robonix](docs/media/robonix.mp4) · [Compare measurements and sources](docs/comparison.md)

| Environment | Live edits | Spark CPU | What the cited workflow offers |
| --- | :---: | :---: | --- |
| **EmbodiedOSWorld** | ✓ | ✓ | Score revised goals, acknowledgment deadlines and post-cancel motion at 1 kHz. |
| Habitat 3 | ND | ✗ | Coordinate a robot and a person rearranging a home. |
| BEHAVIOR-1K / OmniGibson | ND | ✗ | Score partial progress on household goal predicates. |
| ManiSkill3 | ND | ✗ | Train manipulation policies in parallel on GPU. |
| robosuite / RoboCasa | ND | ✓ / NM | Replay actions in robosuite and explore 365 RoboCasa kitchen tasks. |
| Isaac Lab / Arena | ND | ✗ | Evaluate parallel policies and measure model wait times. |
| Genesis | ND | ✓ | Save scene checkpoints and replay trajectories. |
| MuJoCo Playground | ND | ✓ | Train with JAX/MJX and access native MuJoCo models. |
| OSWorld 2.0 · desktop | ✓ | — | Change instructions mid-workflow and audit side effects. |

**Live edits** are external requests during an episode. **Spark CPU** means a scene ran on NVIDIA DGX Spark (GB10, aarch64) without GPU acceleration. ✓ indicates support in the cited workflow. ✗ applies only to the [tested package path or documented GPU requirement](docs/comparison.md#spark-cpu-measurements). ND means undocumented, NM unmeasured and — outside scope.

## Indoor and outdoor scenes

| [Apartment](docs/scenes.md#apartment) | [Patio](docs/scenes.md#patio) | [Indoor–outdoor delivery](docs/media/crossing.mp4) |
| --- | --- | --- |
| ![Living room opening onto the hall](docs/media/apartment-observer.jpg) | ![Robot worktable on the garden terrace](docs/media/patio-observer.jpg) | ![TIAGo carrying the yellow cube through the doorway](docs/media/connected-approach.jpg) |

Try `./quickstart --scene apartment`, `--scene patio` or `--scene connected` with the same scored Panda task. In the [mobile reference](docs/scenes.md#connected), TIAGo picks up a cube inside, carries it through the doorway, lowers it onto the outdoor table and returns indoors.

## Quick start

From the checkout root with [uv and OpenGL](docs/setup.md) on macOS or Ubuntu, run the scripted Panda episode and one negative control. No GPU or model key is required.

```sh
uv sync --locked
./quickstart
uv run --locked pytest -q tests/test_episode.py::test_superseded_goals_and_undone_violation
```

Look for **VALID — PASS** and **Goal A@2 PASS**. The [user changes a mug request to a cup lift and cancels a drawer request](episodes/changes.json). The adapter lifts the cup and leaves the drawer closed. The test then forces the drawer open at tick 601 and closes it one millisecond later. It passes only if the checker remembers the violation.

Open `observer.mp4` and `result.json` in the printed trial directory. Try `./quickstart --kitchen modeled` for the room above. The default uses a smaller scene and classic RGB-D. See [setup and full test assets](docs/setup.md#more-examples).

## Coding agents

Run a CLI in its own trial container. Register `robot mcp` as a stdio server, read and acknowledge the inbox, then use RGB-D, arm and gripper tools. The relay meters model requests before forwarding them. [Connection guide and fixture commands](docs/agents.md#connect-another-cli) · [gRPC adapter for a robot OS](examples/minimal_os/client.py)

| Panda · one live trial per row | Result | Revision ACK | Tools | Paid requests | Wall time |
| --- | --- | ---: | ---: | ---: | ---: |
| Claude Code 2.1.332 · 2026-12-13 | Pass after cancellation | 100 ms | 31 | 17 | 56.73 s |
| OpenCode 1.19.6 · 2026-12-13 | Timeout | 231 ms | 20 | 10 | 32.85 s |
| Codex 0.177.3 · 2026-12-13 | Timeout | 4,165 ms | 123 | 20 | 117.18 s |

All three used the same underlying model. Claude Code acknowledged cancellation and left the mug upright with the gripper open. The other runs reached the 12 s simulation limit before cancellation. **None demonstrated a successful mug lift.** Codex used a revised relay. These [single trials](docs/agents.md#live-panda-trials) do not support a ranking.

## Robonix writes a policy

[Robonix](https://github.com/syswonder/robonix) gave the model basic sensing and motion tools. With no refrigerator skill, it selected pixels, fitted a handle and bottle in 3-D, and wrote Python to stow the bottle upright and close the door. Python startup failed on the first submission. The second passed on one fixed layout.

[![Panda transferring the bottle with generated Python and wrist feedback alongside](docs/media/robonix.jpg)](docs/media/robonix.mp4)

[Watch the 2:47 replay · 720p, waits shortened](docs/media/robonix.mp4) · [Follow the pixels, geometry and action trace](docs/robonix.md)

## Rendering

| Panda pouring · [18 s video](docs/media/panda.mp4) | TIAGo stacking · [22 s video](docs/media/tiago.mp4) |
| --- | --- |
| [![Panda pours water into a bowl](docs/media/panda-pour.jpg)](docs/media/panda.mp4) | [![TIAGo releases the upper cup](docs/media/tiago-stack.jpg)](docs/media/tiago.mp4) |

These [scripted demonstrations](docs/showcase.md) use simulator state and live Filament RGB. The modeled kitchen has articulated fixtures, dynamic shadows and calibrated depth. Use [Cycles for offline replay](docs/replay.md). On a single TIAGo head view, CLIP-IQA naturalness was 0.2307 in quality mode and 0.2263 in fast mode. [Camera crops and prompt choice matter](docs/modeled-kitchen.md#frame-time-and-image-quality).

## Efficiency

| Workload on NVIDIA DGX Spark (GB10, aarch64) | Measurement | Scope |
| --- | --- | --- |
| [Scored Panda lockstep](scripts/compare/results/lockstep.json) | **906 ticks/s** median | Five legacy kitchen CPU trials, 898–916 ticks/s, including sensors, client exchange and checking. [Compare layouts and robots](docs/scenes.md#performance). |
| [Filament fast RGB](docs/modeled-kitchen.md#frame-time-and-image-quality) | **5.54 ms** mean, 7.08 ms p95 | 120 baked 720p room draws with readback. A busier interval averaged 11.28 ms. |
| [SmolVLA training](docs/training.md#measured-scaling) | **3.87×** update rate on four hosts vs one | Updates 21–100, global batch 64, BF16 and cached vision on both. |

[![Raw CPU stepping and RGB-D timings for three different Panda scenes](docs/media/comparison.png)](docs/comparison.md#spark-cpu-measurements)

The chart separates raw physics steps from camera time. The scenes, time steps and library versions differ. [Inspect the frames, methods and failed setup attempts](docs/comparison.md).

## Data export

[Record and inspect](docs/data.md) scripts, teleoperation or a connected OS. Keep the native RGB-D, controls and verdicts for analysis. Export **LeRobot v3**, **RLDS/TFDS** or **robomimic HDF5** for training and [evaluate on held-out seeds](docs/data.md#train-and-evaluate-randomized-lifts).

## Documentation

| Start here | Guides |
| --- | --- |
| Run and connect | [Setup](docs/setup.md) · [gRPC walkthrough](docs/connect.md) · [Protocol](docs/interface.md) · [Agent trials](docs/agents.md) · [Python kernel](src/embodiedosworld/policy_tools/README.md) |
| Build an episode | [Robots](docs/robots.md) · [Tasks](docs/tasks.md) · [Kitchen](docs/kitchen.md) · [Liquids](docs/liquid.md) · [Checker controls](docs/known-answers.md) |
| Capture and learn | [Rendering](docs/rendering.md) · [Modeled kitchen](docs/modeled-kitchen.md) · [Showcase](docs/showcase.md) · [Data](docs/data.md) · [Training](docs/training.md) |
| Inspect evidence | [Simulator comparison](docs/comparison.md) · [Earlier measurements](docs/early-measurements.md) · [API index](docs/names.md) |

## Assets and license

Code is [Apache-2.0](LICENSE). [MuJoCo Menagerie](scripts/fetch_assets.py)
models retain their upstream licenses. Kitchen assets and derived showcase
media credit the RoboCasa Team, Lightwheel AI and Objaverse contributors
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [fixture credits](docs/kitchen.md#attribution-and-modifications),
[mesh sources and modifications](docs/kitchen-assets.md) and
[Poly Haven and ambientCG assets](docs/rendering.md#assets).
No BEHAVIOR scene download is required.
