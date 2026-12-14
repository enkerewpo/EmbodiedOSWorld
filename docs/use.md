# How to use it

First see it run once. You need a computer with Windows, macOS or Ubuntu, and [Git and uv](setup.md). A graphics card or an AI account is not needed.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

A robot arm lifts a cup, and the terminal shows `VALID — PASS` and a folder with the film of it. [Installation](setup.md) helps if something goes wrong, and [Your first episode](first-episode.md) explains what you saw.

Then pick what you want to do. Robots, models and textures are downloaded when you first use them.

| I want to | Start here | Time |
| --- | --- | --- |
| [Test my agent or operating system](#test-a-system) | Connect it over MCP, a shell, Python or gRPC | An hour |
| [Build a place](#build-a-place) | Describe it to a coding agent, or write 10 lines of JSON | Minutes |
| [Make a new device or building](#make-a-block) | Copy a block and change it, or [start from a 3D model](models.md) | An evening |
| [Test a navigation or manipulation model](#test-a-policy) | Send speeds or gripper poses from your model | An hour |
| [Collect training data](#collect-data) | Run scripted demonstrations | Minutes |

## Test a system {#test-a-system}

**A coding agent** such as Claude Code or Codex writes a program that imports the robot. It can also use the robot as MCP tools.

```python
from embodiedosworld import Robot

robot = Robot("panda")
picture = robot.camera.capture()
robot.arm.move_tcp(picture.point(350, 341) + [0, 0, .10])
```

```sh
claude mcp add embodiedosworld -- uv run eow mcp --robot panda
```

[Connect a coding agent](agents.md) has both ways, and a scored trial in a container.

**An operating system or your own program** connects through one gRPC interface, in any language. Start from the [smallest client](../examples/minimal_os/client.py), then read [Connect your system](connect.md). Software for ROS 2 uses the [bridge](ros2.md).

Either way you get a verdict, a video and a recording. The test can [change orders and break devices](events.md) while your system works.

## Build a place {#build-a-place}

Ask your coding agent, in any folder. It installs the command itself.

```text
Read https://embodiedos.world/AGENTS.md.
Build a street corner with a crossing, a café and an office on two
stories with an elevator and stairs. Check it and show me the pictures.
```

Or write the scene yourself.

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "at": [0, 0]},
    {"block": "crosswalk", "at": [0, 0]},
    {"block": "office", "name": "office", "at": [0, 16]}
  ]
}
```

```sh
uv run eow check my-scene.json --output out/my-scene
```

The check names everything that overlaps or cannot open, and saves pictures. For a building of your own design, [describe every story](author.md#a-building) with its rooms and doors. The check then also tells whether a robot can get from the street to every room. [Blocks](blocks.md) lists everything you can put there.

## Make a block {#make-a-block}

A phone, a till, a machine tool: anything with a shape and buttons. Copy the [wall lamp](../examples/blocks/wall_lamp), change its two files and check it.

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

The check presses each button and looks whether the promised thing happens. [Use your own model and textures](models.md) shows how a model from Blender gets buttons and moving parts. Then [share it](contribute.md).

## Test a policy {#test-a-policy}

| Model | It receives | It sends |
| --- | --- | --- |
| Navigation (VLN) | Camera pictures, odometry, [satellite position](positioning.md) | Base speed, or a goal pose |
| Manipulation (VLA) | Camera pictures, joint angles | Joint or gripper targets |

The Python side is short. A policy runs inside this loop.

```python
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="examples/street/scene.json") as sim:
    for _ in range(100):
        picture = sim.camera.render()
        position = sim.gnss.read()
        # your model decides here
        sim.step(50)
```

The [robot dog](robots.md#unitree-go2) runs in the same loop. It takes a speed and places its feet by itself, also on stairs.

```python
from embodiedosworld import Simulation

scene = "examples/street/scene.json"
with Simulation("go2", scene=scene, start=(0, 6.5, 1.57)) as sim:
    for _ in range(100):
        picture = sim.cameras["head"].capture()
        # your model decides here
        sim.base.set_velocity(.6, 0)  # forward, turning
        sim.step(20)
```

No public VLN or VLA model has been tried yet. If you connect one, [tell us](contribute.md). Policies that you [train here](training.md) work already.

## Collect data {#collect-data}

Scripted robots solve the built-in tasks and record every picture, joint and command. [Collect data](data.md) exports them to LeRobot, RLDS or robomimic.
