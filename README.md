# EmbodiedOSWorld

<p>
<a href="https://github.com/enkerewpo/EmbodiedOSWorld/stargazers"><img src="https://img.shields.io/github/stars/enkerewpo/EmbodiedOSWorld" alt="Stars"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/enkerewpo/EmbodiedOSWorld" alt="License"></a>
<img src="https://img.shields.io/github/languages/top/enkerewpo/EmbodiedOSWorld" alt="Language">
<img src="https://img.shields.io/github/languages/code-size/enkerewpo/EmbodiedOSWorld" alt="Code size">
<img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fembodiedos.world%2Frepo-size.json" alt="Repository size">
<a href="https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml"><img src="https://img.shields.io/github/actions/workflow/status/enkerewpo/EmbodiedOSWorld/quickstart.yml?branch=main&label=tests" alt="Tests"></a>
</p>

English · [简体中文](README.zh-CN.md)

**Build streets and buildings from blocks that work. Let any agent drive a robot from the sidewalk into the elevator. Change its orders and break its sensors on the way.**

EmbodiedOSWorld is an open-source simulator and benchmark environment for embodied AI. It tests LLM agents, coding agents, agentic operating systems, VLA and VLN policies that control robots, indoors and outdoors. It does for them what [OSWorld](https://osworld-v1.xlang.ai/) does for computer-use agents.

<p align="center"><a href="https://embodiedos.world/"><img src="https://embodiedos.world/media/gallery/street.jpg" width="860" alt="An intersection with an office cut open to show its floors, a café, traffic lights, trees and a robot on the crosswalk"></a></p>

<p align="center"><img src="https://embodiedos.world/media/moves.webp" width="860" alt="Unitree Go2 climbs the entrance steps, opens a door with an arm on its back and sets a parcel on a desk; TIAGo presses the elevator button"></p>

- **The scenes and tasks are yours.** Design any place, choose the robot and write down the result you want. The street with its office, the library, the factory floor, the homes and the kitchens in the pictures all [come with the repository](docs/scenes.md), as starting points to change or copy from.
- **Build with [blocks](docs/blocks.md).** Everything in a scene is a block: cups and bottles, tables and chairs, elevators, traffic lights, conveyors, whole buildings. A block joins the shape of a thing, its materials, its moving parts and the program that runs it. Write them into a short text file, or [bring your own 3D model](docs/models.md) and give it parts that move. No 3D editor and no huge download.
- **One world, indoors and outdoors.** [TIAGo](docs/scenes.md#street-and-office) crosses the street, takes the ramp, passes the automatic door, calls the elevator with its finger and gets out on the third floor, in one physical scene. A [Unitree Go2](docs/robots.md#unitree-go2) takes the stairs, and with an arm on its back it [fetches a parcel](docs/robots.md#with-an-arm).
- **Day and night.** One line [sets the hour](docs/author.md#day-and-night). The sun and sky follow it, and lamps and windows light up at dusk, on the street and in the rooms. A program can change the hour while the robot works.
- **[Satellite positioning](docs/positioning.md) with RTK**, which gets worse beside the buildings and ends at the door.
- **Press a button, and something happens.** Phones, coffee makers, washing machines, parcel lockers: form, buttons, logic, motors and screens are described together, [in two small files](docs/blocks.md#functions).
- **Agents build the tests.** Ask a coding agent for [a building on several stories](docs/author.md#a-building), a task or a new block. It lists the rooms and doors, and walls, stairs, steps and ramps follow from that. A check reports mistakes in plain words and tells whether a robot can get to every room.
- **Things go wrong on cue.** [Orders change](docs/events.md), and cameras, arm, gripper, wheels, odometry and satellites fail, while the world keeps moving.
- **The score comes from what happened.** BDDL goals are checked at every simulated millisecond.
- **[Eight robots](docs/robots.md).** Franka Panda, UR5e, Kinova Gen3, xArm7, AgileX PiPER, the mobile manipulator PAL TIAGo and the robot dog Unitree Go2, alone or with a PiPER arm on its back. [One interface](docs/hardware.md) for all of them. The trained gaits of both dogs come with the code.
- **Any system can connect.** Coding agents, agentic operating systems, large models, and navigation and manipulation policies, through [a Python library](docs/agents.md#write-a-program), MCP, a shell, gRPC or [ROS 2](docs/ros2.md).

<p align="center"><img src="https://embodiedos.world/media/day-night.webp" width="800" alt="The street from morning until night: the sun moves on, the windows and signs light up, a robot crosses"></p>

<p align="center"><img src="https://embodiedos.world/media/gallery/blocks-home.jpg" width="860" alt="Furniture and objects, each on its own plinth: sofas, tables, chairs, fridge, oven, plants, cups, bottles, bowls and books"></p>

<p align="center"><img src="https://embodiedos.world/media/gallery/blocks.jpg" width="860" alt="Buildings, streets, doors, elevators, devices and machines, each on its own plinth, and one empty plinth for yours"></p>

## Build it with us

One open world in which any robot system can be tested as a whole, before it meets people. That is too much for one team, so the foundation is small and the library belongs to everyone. Ask your coding agent for a block, run one check, and send a pull request or share it from your own repository. Large models stay out of git, at a public address with a checksum.

[How to contribute](docs/contribute.md) · [What is missing](docs/roadmap.md#help-wanted) · [The block specification](docs/block-spec.md)

## Connect a system

Claude Code, Codex, OpenCode and Robonix have driven robots in it. PhyAgentOS, OM1 and InsightOS connect through [their own MCP clients](docs/connect.md#operating-systems).

[Documentation](https://embodiedos.world/) · [Questions and answers](docs/about.md) · [How to use it](docs/use.md) · [The code and its interfaces](docs/code.md) · [Connect a system](docs/connect.md) · [Watch Robonix stow a bottle](https://embodiedos.world/media/robonix.mp4) · [Explore the scenes](docs/scenes.md)

## Quick start

Install [Git and uv](docs/setup.md) on Windows, macOS or Ubuntu. On Ubuntu also install `libosmesa6` for software rendering. On Windows you need working OpenGL; our [Windows CI setup](.github/actions/windows/action.yml) uses Mesa when there is no GPU. The first episode needs no model or API key.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

Run the quick start from the checkout: it uses the episode and client shipped in this repository. The first run downloads Python packages, the Panda arm and a small kitchen. The script lifts the orange cup after the order changes. It knows the cup's location, so a wrist camera outage does not stop it.

<p align="center"><img src="https://embodiedos.world/media/gallery/window-watch.jpg" width="860" alt="The window during the first episode: Panda beside a kitchen, its wrist camera, curves, instructions and commands"></p>

A window shows the robot at work. In the terminal, look for `PASSED` and the paths to `observer.mp4` and `result.json`. This checks installation and scoring, not whether a model understood the new order. Next, [run a client that deliberately fails](docs/connect.md) or [drive the robot yourself](docs/setup.md#watch-it-live).

Next, put something of your own in place of the script.

- [Build a street or a room](docs/use.md#build-a-place) from a short file.
- [Understand what you saw](docs/first-episode.md), step by step.
- [Connect through ROS 2](docs/ros2.md), or run the [mapping, navigation and arm services of Robonix](docs/robonix-services.md).
- [Connect an agent](docs/agents.md) or start from the [minimal gRPC client](examples/minimal_os/client.py). Claude Code, OpenCode and Codex are examples of connected clients.
- [Let a model build the test](docs/author.md). Tell Codex, Claude Code or another coding agent, in any folder: “Read https://embodiedos.world/AGENTS.md and build a library on two stories beside a street.” It installs the command, checks the scene, solves a task in it and shows you the video.
- [Record demonstrations](docs/data.md) and export LeRobot v3, RLDS/TFDS or robomimic HDF5.

## What it tests on the way to the goal

Most robot simulators ask whether a policy reached the goal at the end. EmbodiedOSWorld tests the whole system around the model: does it follow a changed instruction, notice a broken camera, keep up with a running clock and avoid side effects on the way?

| | EmbodiedOSWorld | BEHAVIOR-1K | RoboCasa | LIBERO-Pro2.0 | ManiSkill3 | Isaac Lab-Arena |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Instructions change or are canceled mid-episode, and the score follows | **Yes** | – | – | Partly | – | – |
| Cameras go dark and commands arrive late on a schedule | **Yes** | – | Partly | Yes | – | – |
| The world keeps moving while the model thinks | **Yes** | Partly | – | – | – | – |
| A forbidden act fails the run, even if it is undone later | **Yes** | – | Partly | – | Partly | Partly |
| Your system connects over the network, in any language | **Yes** | Yes | Partly | Yes | – | Yes |
| Runs without a GPU | **Yes** | No | Yes | No | Partly | No |

A dash means we found nothing about it in that project's code or documentation on December 13, 2026. [The full comparison](docs/comparison.md) covers more than 30 projects, from connected worlds to generated buildings and agents that drive robots, and says when another one is the better choice.

The [quick start workflow](https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml) covers Windows, macOS and Linux (x86 and Arm). It tests the default lockstep episode, not a real-time frame rate. See [rendering options and measurements](docs/rendering.md).

## Cite EmbodiedOSWorld

If you use EmbodiedOSWorld in your work, please cite the GitHub project.

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

## License

[Apache-2.0](LICENSE). [Menagerie models](src/embodiedosworld/downloads/fetch_assets.py) retain their upstream licenses. Kitchen assets and derived showcase media credit the RoboCasa Team, Lightwheel AI and Objaverse contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [fixtures](docs/kitchen.md#attribution-and-modifications), [mesh modifications](docs/kitchen-assets.md) and [Poly Haven and ambientCG assets](docs/rendering.md#assets).
