# EmbodiedOSWorld

**EmbodiedOSWorld is a test environment for agentic operating systems for embodied AI.** It serves the same role for these systems that [OSWorld](https://osworld-v1.xlang.ai/) serves for computer-use agents on desktop operating systems.

<p align="center"><a href="docs/modeled-kitchen.md"><img src="docs/media/gallery/modeled.jpg" width="720" alt="TIAGo reaching over the island in the modeled kitchen"></a></p>

Claude Code, Codex, OpenCode and Robonix drive robots in a MuJoCo world through vendor-level robot interfaces, by writing programs, calling MCP tools, using a shell or speaking gRPC. PhyAgentOS, OM1 and InsightOS connect through [their own MCP clients](docs/connect.md#operating-systems). The simulator owns the clock, changes instructions, injects faults and checks BDDL goals against privileged ground truth.

[Documentation](https://enkerewpo.github.io/EmbodiedOSWorld/) · [Connect a system](docs/connect.md) · [Watch Robonix stow a bottle](docs/media/robonix.mp4) · [Explore the scenes](docs/scenes.md)

## Quick start

With [Git, uv and OpenGL](docs/setup.md) on macOS or Ubuntu, run the scripted Panda episode. No GPU or model key is required.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

Panda lifts the orange cup and leaves the drawer closed. Look for **VALID — PASS** and **Goal A@2 PASS**. Open `observer.mp4` and `result.json` in the printed trial directory.

- [Inspect the episode](docs/first-episode.md) and run a negative control that opens the drawer for one millisecond.
- [Connect an agent](docs/agents.md) or start from the [minimal gRPC client](examples/minimal_os/client.py). Claude Code, OpenCode and Codex are examples of connected clients.
- [Let a model build the test](docs/author.md). Ask Codex, Claude Code or another coding agent for a new room and a BDDL task. It checks the scene, solves the task and shows you the video.
- [Record demonstrations](docs/data.md) and export LeRobot v3, RLDS/TFDS or robomimic HDF5.

## What it tests that others do not

Most robot simulators ask whether a policy reached the goal at the end. EmbodiedOSWorld tests the whole system around the model: does it follow a changed instruction, notice a broken camera, keep up with a running clock and avoid side effects on the way?

| | EmbodiedOSWorld | BEHAVIOR-1K | RoboCasa | LIBERO-Pro2.0 | ManiSkill3 | Isaac Lab-Arena |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Instructions change or are cancelled mid-episode, and the score follows | **Yes** | – | – | Partly | – | – |
| Cameras go dark and commands arrive late on a schedule | **Yes** | – | Partly | Yes | – | – |
| The world keeps moving while the model thinks | **Yes** | Partly | – | – | – | – |
| A forbidden act fails the run, even if it is undone later | **Yes** | – | Partly | – | Partly | Partly |
| Your system connects over the network, in any language | **Yes** | Yes | Partly | Yes | – | Yes |
| Runs without a GPU | **Yes** | No | Yes | No | Partly | No |

A dash means we found nothing about it in that project's code or documentation on 13 December 2026. [The full comparison](docs/comparison.md) covers nine projects with a source for each entry, and says when another simulator is the better choice.

Runs on Linux (x86 and Arm) and macOS. [GitHub's standard machines](https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml) run the quick start on all three.

## Cite EmbodiedOSWorld

If you use EmbodiedOSWorld in your work, please cite the GitHub project.

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Test Environment for Agentic
            Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

- **APA:** Han, Y. (2026). EmbodiedOSWorld: A Test Environment for Agentic Operating Systems for Embodied AI [Computer software]. GitHub. https://github.com/enkerewpo/EmbodiedOSWorld
- **MLA:** Han, Yulong. EmbodiedOSWorld: A Test Environment for Agentic Operating Systems for Embodied AI. 2026. GitHub, github.com/enkerewpo/EmbodiedOSWorld.
- **IEEE:** Y. Han, “EmbodiedOSWorld: A Test Environment for Agentic Operating Systems for Embodied AI,” GitHub, 2026. [Online]. Available: https://github.com/enkerewpo/EmbodiedOSWorld
- **GB/T 7714:** HAN Y. EmbodiedOSWorld: A Test Environment for Agentic Operating Systems for Embodied AI[CP/OL]. GitHub, 2026. https://github.com/enkerewpo/EmbodiedOSWorld.

## License

[Apache-2.0](LICENSE). [Menagerie models](scripts/fetch_assets.py) retain their upstream licenses. Kitchen assets and derived showcase media credit the RoboCasa Team, Lightwheel AI and Objaverse contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [fixtures](docs/kitchen.md#attribution-and-modifications), [mesh modifications](docs/kitchen-assets.md) and [Poly Haven and ambientCG assets](docs/rendering.md#assets).
