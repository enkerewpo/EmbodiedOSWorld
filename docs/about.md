# What is EmbodiedOSWorld?

EmbodiedOSWorld is an open-source simulator and benchmark environment for embodied AI. It tests the whole system that controls a robot: the model, the agent or agentic operating system around it, and its tools. It is built on MuJoCo and runs on an ordinary computer.

| | |
| --- | --- |
| **Tests** | LLM and VLM agents, coding agents, agentic operating systems, navigation (VLN) and manipulation (VLA) policies |
| **Connects through** | Programs in any language, MCP, a shell, gRPC, ROS 2 |
| **World** | Streets, an office with a working elevator, a factory hall, an apartment, a patio and kitchens, built from 64 blocks |
| **Robots** | Franka Panda, PAL TIAGo (mobile), UR5e, Kinova Gen3, xArm7, AgileX PiPER, Unitree Go2 (robot dog) |
| **Sensors** | RGB-D cameras, joints, gripper, odometry, GNSS with RTK |
| **Tasks** | Goals in BDDL and rules, checked at every simulated millisecond |
| **Surprises** | Instructions that change or are canceled, and faults of cameras, arm, gripper, wheels, odometry and satellites |
| **Exports** | LeRobot v3, RLDS/TFDS, robomimic HDF5 |
| **Runs on** | Windows, macOS and Linux (x86 and Arm), without a GPU |
| **License** | Apache-2.0 |

## Is it a benchmark or a simulator?

Both parts are there. The simulator supplies the world, the robots and the faults. The [scoring](tasks.md) says whether a run was valid and whether the goal was reached. A [scoreboard](scoreboard.md) with a frozen standard test of nine tasks compares coding agents, policies and robot operating systems, and anyone can add a result. A larger shared set of long tasks is on the [roadmap](roadmap.md).

## How is it related to OSWorld?

[OSWorld](https://osworld-v1.xlang.ai/) tests agents that operate a computer. EmbodiedOSWorld asks the same kind of question about agents that operate a robot. The two projects are independent.

## Which agents can it test?

Claude Code, Codex, OpenCode and Robonix have driven robots in it. PhyAgentOS, OM1 and InsightOS connect through their own MCP clients. Any other system can use [MCP, a shell, Python](agents.md), [gRPC](connect.md) or [ROS 2](ros2.md). The interface for VLN and VLA models exists, but no public model has been tried through it yet.

## What does it test that success rate does not?

Whether the system follows a changed instruction, stops after a cancellation, notices a broken sensor, keeps up with a clock that never waits, and avoids side effects on the way. [Instructions and faults](events.md) has the details.

## Can an agent build its own test?

Yes. A scene is a short JSON file made of [blocks](blocks.md), and a task is written in BDDL. A coding agent can [write both, check them and run them](author.md). New devices are a small Python class.

## Can a robot go outdoors and indoors in one scene?

Yes. In the [street scene](scenes.md#street-and-office), TIAGo crosses the street, takes the ramp, passes the automatic door, presses the elevator button and gets out on the third floor. [Satellite positioning](positioning.md) gets worse beside the buildings and ends at the door.

## How does it compare with BEHAVIOR-1K, RoboCasa, Habitat, ManiSkill or RoboARCade?

Those projects have more tasks, more data or faster training. EmbodiedOSWorld looks at how the complete system behaves when the day does not go to plan. [The comparison](comparison.md) has a source for each entry and says when another project is the better choice.

## How do I start?

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
eosworld quickstart
```

[How to use it](use.md) continues from there. The source is on [GitHub](https://github.com/enkerewpo/EmbodiedOSWorld).

## How do I cite it?

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```
