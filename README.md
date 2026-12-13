# EmbodiedOSWorld

**EmbodiedOSWorld is a test environment for embodied AI operating systems.** It serves the same role for these systems that [OSWorld](https://osworld-v1.xlang.ai/) serves for computer-use agents on desktop operating systems.

<p align="center"><a href="docs/modeled-kitchen.md"><img src="docs/media/gallery/modeled.jpg" width="720" alt="TIAGo reaching over the island in the modeled kitchen"></a></p>

Robonix and the coding-agent harnesses connect to a MuJoCo world through vendor-level robot interfaces. The interfaces are also designed for systems such as OM1 and PhyAgentOS, which need their own adapters. The simulator owns the clock, changes instructions, injects faults and checks BDDL goals against privileged ground truth.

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
- [Record demonstrations](docs/data.md) and export LeRobot v3, RLDS/TFDS or robomimic HDF5.

## Environment comparison

| Environment | Example evaluation or workflow |
| --- | --- |
| EmbodiedOSWorld | Score task outcomes, response deadlines and physical effects in one robot episode. |
| OSWorld | Evaluate computer-use agents on desktop workflows. |
| Habitat 3 | Coordinate a robot and a person rearranging a home. |
| BEHAVIOR-1K / OmniGibson | Measure progress on household goals. |
| ManiSkill3 | Train manipulation policies in parallel. |
| robosuite / RoboCasa | Replay robot actions and evaluate kitchen tasks. |
| Isaac Lab / Arena | Evaluate policies in parallel and measure model wait times. |
| Genesis | Save scene checkpoints and replay trajectories. |
| MuJoCo Playground | Train control policies with JAX and MJX. |

See [versions, sources and CPU measurements](docs/comparison.md) for the scope of each comparison.

## License

[Apache-2.0](LICENSE). [Menagerie models](scripts/fetch_assets.py) retain their upstream licenses. Kitchen assets and derived showcase media credit the RoboCasa Team, Lightwheel AI and Objaverse contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [fixtures](docs/kitchen.md#attribution-and-modifications), [mesh modifications](docs/kitchen-assets.md) and [Poly Haven and ambientCG assets](docs/rendering.md#assets).
