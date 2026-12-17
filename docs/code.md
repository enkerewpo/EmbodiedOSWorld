# The code and its interfaces

This page is a map: which interface is meant for you, what happens behind it, and what every folder and file is for.

## Which interface is yours {#interfaces}

| You want to | Use | It can see | Positions are in |
| --- | --- | --- | --- |
| Write a program or an agent that controls a robot | [`Robot`](agents.md#write-a-program) in Python | What a real robot can: cameras, joints, messages | Robot base |
| Give a robot to an agent that already runs | [MCP tools](agents.md#register-the-tools), `eosworld mcp` | The same | Robot base |
| Connect a complete system in any language | [gRPC](interface.md), `eosworld serve` | The same, as a stream | Robot base |
| Write a test, a demonstration or training code | [`Simulation`](motion.md) in Python | Everything, also the true position of each object | World |
| Make something that stands in the world | [`Block`](inside-a-block.md) in Python | Its own buttons, motors and sensors | The block |

`Robot`, the MCP tools and the shell are one set of functions. `robot.arm.move_tcp(…)`, the MCP tool `move_tcp` and `eosworld call move_tcp …` do the same thing. Give a system under test only these or gRPC. `Simulation` would show it the answers.

### Robot

```python
from embodiedosworld import Robot

with Robot("panda") as robot:
    picture = robot.camera.capture()      # .rgb .depth .K .T
    robot.arm.move_tcp(picture.point(350, 341) + [0, 0, .1])
    robot.gripper.close()
```

### Simulation

```python
from embodiedosworld import Simulation

scene = "examples/studio/scene.json"
with Simulation("tiago", scene=scene) as sim:
    sim.step(500)                          # milliseconds
    # the true position
    print(sim.data.body("basket.n.01_1").xpos)
```

`sim.model` and `sim.data` are the ordinary MuJoCo objects, so everything MuJoCo can do is available. `sim.arm`, `sim.gripper`, `sim.base` and `sim.camera` have the same methods as on `Robot`, for [every robot](hardware.md).

### Block

```python
from embodiedosworld.blocks import Block

class Bell(Block):
    size = (.2, .1, 1.2)
    def build(self, a):                    # once: what it is made of
        a.box("steel", (0, .01, .6), (.2, .08, 1.2))
        self.key = a.button("ring", (0, -.03, 1.1))
    def step(self):                        # every millisecond: what it does
        self.key.light.on = self.key.down
        self.state = {"bell": "ringing" if self.key.down else "quiet"}
```

[Use your own model and textures](models.md) and [How a block works](inside-a-block.md) continue from here. The [Python API](api.md) lists every method.

## One command

Everything in a terminal is a subcommand of `eosworld`, short for EmbodiedOSWorld.

| Command | What it does |
| --- | --- |
| `eosworld quickstart` | Downloads what is missing and runs a first episode |
| `eosworld drive` | Lets you drive a robot with the keyboard or a gamepad |
| `eosworld run` | Runs your Python program with the library |
| `eosworld assets` | Lists robots, rooms, grounds and blocks |
| `eosworld block`, `eosworld add` | Checks a block, installs one from GitHub |
| `eosworld check`, `eosworld try`, `eosworld episode` | Checks a scene, tries a solution, writes a test file |
| `eosworld mcp` | Offers a robot to an MCP client |
| `eosworld serve` | Runs a test and waits for your system over gRPC |
| `eosworld urdf` | Writes a robot as URDF with its meshes, for viewers such as RViz |
| `eosworld robot` | Simulates a robot that stays until you stop it |
| `eosworld tools`, `eosworld call` | Lists the tools of the robot that runs, or uses one |

## What happens when you run something {#paths}

**You check a scene.** `cli.py` reads the command. `author/scene.py` loads the file, `scenes/checks.py` looks for mistakes in it, and `scenes/files.py` puts each block in its place. `blocks/store.py` finds the block and downloads its files, and its `build` adds shapes and motors through `blocks/builder.py`. MuJoCo compiles the result. `author/problems.py` looks for collisions, `author/plan.py` draws the floor plan, and `author/routes.py` looks for a way to every room.

**A program moves a robot.** `robot.py` sends each call to `connect/tools.py`, which checks it and calls a device of the robot. The driver of that device in `robots/` turns the call into motor commands. `simulation.py` moves the world on by one millisecond at a time, and `blocks/running.py` runs the `step` of every block in between. In a trial `robot.py` sends the same call through a socket instead.

**A system is tested.** `connect/server.py` accepts the gRPC connection. `episodes/trial.py` runs the clock: it sends sensor data and orders, hands commands to `episodes/hardware.py` and causes faults from `episodes/faults.py`. `episodes/episode.py` checks the rules after each millisecond with `predicates.py`, and `episodes/record.py` writes the video and the files.

## Every file {#files}

### `src/embodiedosworld`, the package

| File | What it is for |
| --- | --- |
| `robot.py` | `Robot`, the library for programs and agents |
| `interfaces.py` | [What an arm, a gripper, a base and a camera can do](hardware.md), on any robot |
| `simulation.py` | `Simulation`, the whole world behind it |
| `window.py` | Sends pictures of a robot at work to a window in its own process |
| `panel.py` | What that window and the one for driving look like, with Dear ImGui |
| `camera.py` | Color and depth from any camera, with any renderer |
| `predicates.py` | Reads BDDL goals and measures whether they are true |
| `navigation.py` | Plans a way around obstacles to a place |
| `gnss.py` | The satellite receiver |
| `cli.py` | The `eosworld` command |
| `quickstart.py` | The first episode |
| `downloads.py` | Fetches robots and kitchen models when they are needed |
| `domain_embodiedosworld.bddl` | The conditions that a BDDL goal may use |

### `connect/`, how systems reach the robot

| File | What it is for |
| --- | --- |
| `tools.py` | The robot's functions, with their limits. `Robot`, MCP and the shell all end up here |
| `mcp.py` | Speaks MCP |
| `local.py` | Keeps the robot of `eosworld robot` running |
| `drive.py` | Lets a person drive, as a client of `server.py` |
| `depth.py` | Turns depth into a picture that a model can read |
| `server.py` | Speaks gRPC |
| `world.proto` | The gRPC messages. `world_pb2.py` and `world_pb2_grpc.py` are generated from it |

### `blocks/`, what everything is made of

| File | What it is for |
| --- | --- |
| `block.py` | The class that every block inherits from |
| `builder.py` | The `a` in `build(self, a)`: models, materials, motors, buttons, screens |
| `shapes.py` | Details that several blocks share, such as window frames and the steps and ramp of an entrance |
| `floors.py` | Reads the description of a `building`: its rooms, doors, elevators and stairs. Names every mistake and works out the walls |
| `devices.py` | What `step` reads and sets: joint, button, motor, light, display, belt, sensor |
| `running.py` | Calls every `step` once per millisecond |
| `store.py` | Finds blocks by name, installs them and downloads their files |
| `library/` | 64 blocks, sorted into `buildings`, `street`, `furniture`, `objects`, `devices` and `industry` |

### `scenes/`, places

| File | What it is for |
| --- | --- |
| `files.py`, `checks.py` | Read a scene file, and explain what is wrong with it |
| `compose.py` | Joins robot, stand, table and place into one MuJoCo model |
| `assembly.py`, `materials.py` | Basic shapes, and the finishes such as `oak` and `steel` |
| `gltf.py` | Reads 3D models and their textures |
| `environments.py`, `furniture.py` | Apartment, patio and the house with a garden |
| `joinery.py`, `garden.py`, `pantry.py`, `pastry.py`, `cloth.py` | The modeled kitchen: cabinets, view, food and towels |
| `kitchen.py`, `kitchen_assets.py`, `appliances.py` | The two kitchens with RoboCasa models |
| `randomization.py` | Random variations for training |

### `robots/`, the robots

| File | What it is for |
| --- | --- |
| `__init__.py` | One entry for each robot: model file, drivers, joints, start pose |
| `drivers.py` | Drive arms, grippers, wheels, head and torso |
| `grippers.py` | Builds the models: attaches grippers, motors and cameras |
| `finishes.py`, `tiago_finishes.py` | Colors and materials |
| `go2.py` | The walking Go2 and its trained gait |
| `go2_piper.py`, `go2_piper_skills.py` | Go2 with an arm, what it can do, and its gait |

### `author/`, the checks

| File | What it is for |
| --- | --- |
| `scene.py` | `eosworld check`, `eosworld try` and `eosworld episode` |
| `block.py` | `eosworld block`: builds a block alone and presses its buttons |
| `problems.py` | Finds things inside each other and doors that cannot open |
| `plan.py` | Draws the floor plan |
| `routes.py` | Finds where robots on wheels and on legs can go, and draws a map of every story |

### `episodes/`, a scored test

| File | What it is for |
| --- | --- |
| `trial.py` | The main loop |
| `episode.py` | Reads the episode file and keeps score |
| `hardware.py` | The border between gRPC messages and the robot's devices. Only what a robot could know gets through |
| `driving.py` | Pictures for a person who drives, and the camera that follows a robot |
| `faults.py` | Broken cameras, late wheels and lost satellites |
| `instructions.py` | The wording of the orders |
| `realtime.py` | Takes pictures while the clock keeps running |
| `record.py`, `verdict.py` | Files, video and the readable result |
| `collection.py` | Recordings for training |

### `rendering/`, pictures

| File | What it is for |
| --- | --- |
| `filament.py`, `studio.py`, `optics.py`, `contact.py` | Real-time pictures: scene, materials, glass, contact shadows, light from the sky |
| `cycles_room.py`, `blender_joinery.py`, `patina.py` | Pictures calculated with Blender |
| `usd_scene.py`, `ovrtx_scene.py` | One retained USD stage, mesh and material authoring, array views, and OVRTX export |
| `lighting.py`, `ibl.py` | UsdLux scene lights and the panorama for bounced light and reflections; separate display settings |
| `export.py` | Writes a recording as glTF |

`liquid/` simulates and draws water. Models and textures are not in Git. `downloads/` fetches them from the releases when a scene first needs them.

### Beside the package

| Folder | What is in it |
| --- | --- |
| [`examples/`](../examples) | Start here. Blocks, scenes with tasks and solutions, a program and a small gRPC client |
| [`episodes/`](../episodes), [`tasks/`](../tasks) | The built-in tests, and their goals in BDDL |
| [`agents/`](../agents) | Runs a coding agent in a container without network access. `run.py` is the main file, and [Run agent trials](agent-trials.md) explains the rest |
| [`scripts/`](../scripts) | Tools you run by hand: downloads, demonstrations, training and rendering. The package never imports them |
| [`tests/`](../tests) | One file per topic. Run them with `uv run pytest` |
| [`docs/`](../docs) | This site |

## What depends on what

`blocks` knows nothing about robots or tests. `scenes` puts blocks and a robot into one model, and `simulation.py` runs it. `episodes` adds orders, faults and scoring. `connect` is the way in for a system. Everything above `robots` knows only the [interfaces](hardware.md), not which robot it is. `predicates.py` only reads.

So you can add a block without touching anything else, and change how a test is scored without touching a block.
