---
layout: home
title: EmbodiedOSWorld, an embodied AI benchmark and robot simulator for agents
titleTemplate: false
---

<Film :shots="[[0, 'Street, café and office are one scene'], [3.4, 'Unitree Go2 takes the entrance steps'], [7.6, 'With an arm on its back, it opens the office door'], [10.83, 'It presses 15 on the parcel locker'], [13.07, 'The parcel goes into the tray on its back'], [15.7, 'It picks the third floor in the elevator'], [17.6, 'And sets the parcel on the desk'], [21.6, 'TIAGo follows the sidewalk'], [24.7, 'It calls the elevator with its finger'], [28.5, 'All of it is built from blocks'], [33.1, 'Robonix puts a bottle in the fridge'], [35.7, 'UR5e stacks two cups'], [37.97, 'Robonix pours water']]">

<p class="kind">A test environment for agentic operating systems for embodied AI</p>

# EmbodiedOSWorld

Build streets and buildings from blocks that work. Let any agent drive a robot from the sidewalk into the elevator. Change its orders and break its sensors on the way.

[How to use it](use.md) [Build with blocks](blocks.md)

</Film>

## What you can test in it

<Features />

## How it works

Your system sees only what a real robot would show it. EmbodiedOSWorld keeps the true positions and the score to itself.

<Framework />

## One world, from the street to the third floor

TIAGo drives from the sidewalk to the third floor and calls the elevator with its finger. A Unitree Go2 takes the stairs instead. With an AgileX PiPER arm on its back, it fetches a parcel from the locker on the street and brings it up to a desk. Street, café and office form one physical scene. Nothing is loaded on the way, and the robots never jump.

<div class="catalog">

<Plate title="On the street" clip="walk" alt="TIAGo on the sidewalk beside the ramp of the office" caption="Satellite positioning with RTK, until a building gets in the way" link="/positioning.html" />

<Plate title="Through the door" clip="door" alt="TIAGo entering through the automatic glass door" caption="The door notices the robot and opens by itself" link="/blocks.html" />

<Plate title="Up in the elevator" clip="press" alt="TIAGo pressing the elevator button, which lights up" caption="A real press on a real button. It lights up and the car comes" link="/scenes.html#street-and-office" />

<Plate title="Up the stairs" clip="stairs" alt="A Go2 climbs a flight of stairs, seen from the side" caption="To the second floor and back down, on its own legs" link="/robots.html#unitree-go2" />

<Plate title="Types its box number" clip="dog_key" alt="The gripper presses key 15 on the parcel locker and box 15 opens" caption="Key 15 lights up and box 15 springs open" link="/robots.html#with-an-arm" />

<Plate title="Delivers" clip="dog_desk" alt="The Go2 stands the parcel on a desk" caption="On the desk after about 300 simulated seconds" link="/robots.html#with-an-arm" />

</div>

The errand of the Go2 is [a short Python file](robots.md#with-an-arm). It also says what is still easier than in a real building.

## From morning to night

Set the hour in the scene file. The sun and the sky follow it, and street lamps, rooms and shop signs light up at dusk. A program or an event can change the hour while the robot works, so one task can be tested at noon and at night.

<Plate clip="day-night" alt="The street from morning until night: the sun moves on, the windows and signs light up, a robot crosses" caption="The street from 9:00 to 21:12, path traced with Cycles" />

```json
"light": {"time": "20:45", "sky": "clear"}
```

[Day and night](author.md#day-and-night) lists every setting, and [the comparison](comparison.md#day-and-night) shows what other simulators offer. Filament draws the same lamps, sun and sky live.

## Blocks that work

Everything in a scene is a block: cups and bottles, tables and chairs, doors, elevators, whole buildings. A block joins the shape of a thing, its materials, its moving parts and the program that runs it. Put blocks together in a short text file. No 3D editor and no huge download.

<div class="ways">
<div>

### Place them

```json
{"blocks": [
  {"block": "road", "at": [0, 0]},
  {"block": "building", "name": "clinic", "at": [0, 12],
   "options": {"floors": [{
    "rooms": {
     "lobby": {"x": [-4, 2], "y": [-4, 4]},
     "lab": {"x": [2, 7], "y": [-4, 4]}},
    "doors": [
     {"from": "outside", "to": "lobby", "side": "south",
      "kind": "automatic_door"},
     {"from": "lobby", "to": "lab", "width": 1.2}]}]}},
  {"block": "desk", "on": "clinic:lab", "at": [1, 2]}
]}
```

[Describe a whole building](author.md#a-building) · [All the blocks](blocks.md#the-blocks-that-come-with-it)

</div>
<div>

### Or write your own

```python
class WallLamp(Block):
    def build(self, a):
        self.lamp = a.light("lamp", (0, 0, 1.6), (.2, .2))
        self.button = a.button("push", (0, 0, 1.1))

    def step(self):
        if self.button.pressed:
            self.lamp.on = not self.lamp.on
```

[Write a block](blocks.md#write-a-block)

</div>
</div>

<Plate photo="blocks-home" :tall="2250" alt="Furniture and objects, each on its own plinth: sofa, armchair, tables, chairs, bookcases, fridge, oven, plants, cups, mug, glass, bottles, bowl, plate, book, basket and parcel" caption="Furniture and objects. Doors and drawers open, and everything small can be picked up" />

<Plate photo="blocks" :tall="1700" alt="Buildings, streets, doors, elevators, devices and street furniture, each on its own plinth, and one empty plinth for yours" caption="Buildings, streets, devices and machines. The empty plinth is for yours" />

That makes 64 blocks so far, and a program checks each by pressing its buttons. Missing one? Ask your coding agent for it and [share it with everybody](contribute.md).

## Press a button, and something happens

A block is more than a shape. Its buttons, logic, motors, lamps and screens belong together, so a robot can use it like the real thing. Each clip below is one simulation. Watch what happens after the press.

<Functions />

Phones, home appliances, elevators, doors, machines: whatever has buttons can be described this way, in about 40 lines. [See how it works inside](inside-a-block.md).

## Orders change and devices fail

Orders, faults and rules sit on one timeline, so every system meets the same surprises at the same moment. This is the first episode that you run after installing.

<Timeline />

[Write your own timeline](events.md), or let the clock run on while your model thinks, in [realtime mode](world.md).

## Connect any system

Every way below is open to every system. A coding agent can look around with a tool, then write a program that does the rest.

<div class="ways">

<div>

### Write a program

Import the library and use the robot. Here it measures where the yellow block is and picks it up.

```python
from embodiedosworld import Robot

robot = Robot("panda")
picture = robot.camera.capture()
block = picture.point(350, 341)
above = block + [0, 0, .12]

robot.gripper.open()
robot.arm.move_tcp(above)
robot.arm.move_tcp(block - [0, 0, .02])
robot.gripper.close(force=20)
robot.arm.move_tcp(above)
```

`Robot("panda")` starts a simulation of your own. In a trial, write `Robot()` and leave the rest as it is.

[More you can do in Python](agents.md#write-a-program)

### Use ROS 2

Navigation, mapping and arm software connects to the usual topics and actions. [slam_toolbox and Nav2](robonix-services.md) already drive through the library and the street.

```sh
ros2 topic echo /scan
ros2 topic pub --rate 10 /cmd_vel \
  geometry_msgs/msg/Twist "{linear: {x: 0.3}}"
```

[Topics, actions and setup](ros2.md)

</div>

<div>

### Call tools over MCP

`capture`, `move_tcp`, `set_gripper`, `navigate` and more, for any MCP client. This is all it takes in Claude Code.

```sh
claude mcp add embodiedosworld -- \
  uv run eow mcp --robot panda
```

### Use a shell

The same tools as commands. The first one starts a robot and stays. The others go in a second terminal and print JSON.

```sh
uv run eow robot panda
uv run eow call state
uv run eow call capture '{"camera": "wrist"}'
```

### Speak gRPC

One [interface file](connect.md) for a complete system in any language. Sensor data and orders arrive on a stream, and commands go back on it.

```proto
service World {
  rpc Run(stream Input) returns (stream Output);
}
```

</div>

</div>

### What has been connected

| System | How it drives the robot | Tested so far |
| --- | --- | --- |
| Claude Code, Codex, OpenCode | Programs that import the library, MCP tools or a shell | [Full trials](agents.md#trial), over MCP |
| Gemini CLI, Cursor, GitHub Copilot, Qwen Code, Cline | The same three ways. Each one speaks MCP and runs commands | Not tried yet |
| [Robonix](https://github.com/syswonder/robonix) | Its model writes Python that calls the cameras and the arm. Its services connect through ROS 2 | [Puts a bottle in the fridge](robonix.md), [maps, navigates and moves the arm](robonix-services.md) |
| [PhyAgentOS](https://github.com/PhyAgentOS/PhyAgentOS-core), [OM1](https://github.com/OpenMind/OM1), [InsightOS](https://github.com/insightos-community/Semantic-Framework) | MCP tools, through the client each one already has | [Connection only](connect.md#operating-systems), no full trial yet |
| [ROSClaw](https://github.com/ros-claw/rosclaw), [ABot-Claw](https://github.com/amap-cvlab/ABot-Claw), [AEROS](https://github.com/s20sc/embodied-capability-modules) | Programs, since their robot code is Python | Not tried yet |

## Agents build the tests too

Give a coding agent one request, in any folder. It installs what it needs with one command. No 3D editor is involved.

```text
Read https://embodiedos.world/AGENTS.md.
Build a small study with a window, and a task in which the robot
tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate title="It builds the room" clip="build" alt="A study is put together: walls, sofa, bookcases and objects appear one after another, an armchair that touches the wall turns red and moves" caption="Block by block: walls, sofa, bookcases, a mug. A check reports every collision in plain words." link="/author.html" />

<Plate title="It proves the task works" clip="solve" alt="Panda puts a blue and a yellow block into a wooden box beside a red mug while a list of three goals fills up" caption="It writes the goal in BDDL, then a program that reaches it. You get the video and a test file. Shown 2.4 times faster." link="/author.html" />

</div>

## Choose how it looks

One setting changes the renderer. The physics stays the same. The [setup table](render-profiles.md#setup) has the command for your computer.

<div class="catalog">

<Plate title="Classic" photo="kitchen-classic" alt="The kitchen in plain colors" caption="Plain colors on any computer" link="/rendering.html" />

<Plate title="Filament" photo="kitchen-filament" alt="The same kitchen with wood grain, reflections and sunlight" caption="Textures, reflections and sun shadows in real time on a GPU" link="/rendering.html" />

<Plate title="Cycles" photo="modeled" alt="The same kitchen, path traced" caption="Path traced for pictures and videos, seconds to a minute each" link="/rendering.html" />

</div>

It runs on Windows, macOS and Linux, and a GPU is optional. Isaac Sim 6.0 asks for [at least a GeForce RTX 4080](comparison.md#where-it-runs), and ManiSkill3 needs a GPU to draw. [How fast each scene runs](rendering.md#speed) has measurements from a Mac and an NVIDIA computer.

## Beside other simulators

Others connect streets and houses, generate buildings or let agents drive robots. Here it is one world, and the robot does everything in it by itself.

<Versus world />

Most simulators ask whether the robot reached the goal. EmbodiedOSWorld also asks how the whole system behaved on the way.

<Versus />

A dash means that we found nothing in the project's code, documentation or paper by December 15, 2026. Isaac Sim, Gazebo, Webots and others connect to ROS 2 as well, and [the ROS 2 comparison](ros2.md#compare) lists their sensors and versions. [The full comparison](comparison.md) covers more than 30 projects with sources, and says when another one is the better choice.

## Robonix puts a bottle in the fridge

<div class="replay">
<figure>
<Movie name="robonix" picture="robonix" label="Robonix uses a Panda arm to put a bottle in the refrigerator" />
</figure>
<div>

[Robonix](https://github.com/syswonder/robonix) is an agentic operating system for embodied AI. Here its model gets camera images and joint readings, but not the positions of objects. It measures where the door handle is, opens the door, places the bottle on a shelf and closes the door again.

[Read how it found the handle](robonix.md)

</div>
</div>

## Robots

Eight robots: fixed arms, an arm on wheels, a robot dog and a robot dog with an arm. All of them have [the same interface](hardware.md), so one program runs on each. Your system reads the joints, cameras and limits when it connects.

<div class="catalog">

<Plate title="Franka Panda" clip="real" alt="Panda picks up a red mug in a kitchen" caption="7 joints, 80 mm parallel gripper" link="/robots.html#franka-panda" />

<Plate title="PAL TIAGo" clip="table" alt="TIAGo lowers a block onto the garden table" caption="7-joint arm, lifting torso and wheeled base" link="/robots.html#pal-tiago" />

<Plate title="Universal Robots UR5e" clip="stack" alt="UR5e sets one cup on top of another" caption="6 joints, Robotiq 2F-85 gripper" link="/robots.html#universal-robots-ur5e" />

<Plate title="Kinova Gen3" clip="mug" alt="Gen3 lifts a mug over the counter" caption="7 joints, Robotiq 2F-85 gripper" link="/robots.html#kinova-gen3" />

<Plate title="UFACTORY xArm7" clip="bowl" alt="xArm7 lowers a cup into a wooden bowl" caption="7 joints, xArm gripper" link="/robots.html#ufactory-xarm7" />

<Plate title="AgileX PiPER" photo="piper" alt="PiPER on its riser beside the cups" caption="6 joints, 70 mm gripper" link="/robots.html#agilex-piper" />

<Plate title="Unitree Go2" clip="climb" alt="A Go2 walks down the stairs of the office" caption="Four legs, a camera, and stairs are no obstacle" link="/robots.html#unitree-go2" />

<Plate title="Unitree Go2 with PiPER" clip="dog_door" alt="A Go2 with an arm on its back pushes a door open by its lever" caption="18 joints, 70 mm gripper and a tray on its back" link="/robots.html#with-an-arm" />

</div>

## Scenes: design your own

Every place on this page comes with the repository: the street with its office and café, the library, the factory floor, the homes, the garden and the kitchens. You can open each one right after cloning, and each is a starting point. Change it, take parts of it, or begin with an empty ground. A scene is a text file that puts streets, buildings, rooms, machines and objects together. You can write it yourself or tell your coding agent what you need.

<div class="catalog">

<Plate title="A street corner" clip="cross" alt="TIAGo crosses the street while the people's light is green" caption="Traffic lights, sidewalks, a ramp, a café and an office" link="/scenes.html#street-and-office" />

<Plate title="A library on two stories" photo="library" alt="A red brick library beside a street, with steps and a ramp at the entrance" caption="Made from a list of rooms and doors, with an elevator, stairs and two entrances" link="/scenes.html#library" />

<Plate title="A factory floor" clip="shop" alt="Blocks ride on a conveyor while TIAGo drives up to it" caption="A conveyor that carries things, shelves and workbenches" link="/blocks.html" />

<Plate title="An apartment" clip="room" alt="Panda moves a block on a table in the living room" caption="Living room, hallway and study" link="/scenes.html#apartment" />

<Plate title="From a room to the garden" clip="leave" alt="TIAGo drives through the open doorway with a block in its gripper" caption="A dining room that opens onto the patio" link="/scenes.html#indoors-to-outdoors" />

<Plate title="A kitchen" photo="modeled" alt="Kitchen island, cabinets and open window" caption="Every door, drawer and appliance opens" link="/scenes.html#modeled-kitchen" />

</div>

[Build a scene from blocks](blocks.md) or [let a model build it](author.md).

## Tasks: write your own

You decide what the robot should achieve, in any scene and with any robot. Write the result in BDDL and combine conditions as you like: where things are, what is open, what an elevator or a machine reports. The motion is up to the robot. These are examples.

<div class="catalog">

<Plate title="Go up to the third floor" clip="exit" alt="The elevator doors open and TIAGo drives out" caption="From the street. On wheels, only the elevator gets you there" link="/tasks.html" />

<Plate title="Open locker 7" clip="locker" alt="TIAGo presses a key and door 7 of the parcel locker springs open" caption="Wait for the green light, cross, press the right key" link="/tasks.html" />

<Plate title="Stop the line in time" clip="stop" alt="TIAGo presses the stop button of a conveyor" caption="Before anything falls off the belt" link="/tasks.html" />

<Plate title="Pour water" clip="pour" alt="Panda tilts an orange mug and water runs into a blue bowl" caption="At least 80% lands in the bowl" link="/tasks.html" />

<Plate title="Put a bottle in the fridge" clip="fridge" alt="Panda puts a bottle into the open refrigerator" caption="Bottle upright inside, door closed" link="/tasks.html" />

<Plate title="Bring up a parcel" clip="dog_take" alt="The Go2 takes a parcel out of the open box" caption="From the locker on the street to a desk on the third floor" link="/tasks.html" />

</div>

[Write a task](tasks.md#how-a-task-is-written)

## Try it on your computer {#start}

Any computer with Windows, macOS or Ubuntu is enough. You do not need a graphics card, and you do not need an account with an AI company. Install two free tools first, [Git and uv](setup.md). Then copy these three lines into a terminal.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

The first run takes a few minutes, because it downloads Python packages and a robot arm. Then you watch one test from start to end. The arm is told to move a mug, then to lift the orange cup instead, and its camera goes dark for half a second. A window shows the arm at work. At the end the terminal shows `PASSED` and the name of a folder. The film of the test is in there, `observer.mp4`.

<Plate photo="window-watch" alt="The window during a test: Panda beside a kitchen, its wrist camera, curves of the gripper and the joints, and the instructions and commands" caption="The window at the end of the first episode" />

You can also [drive a robot yourself](setup.md#watch-it-live) down the street with the keyboard.

A short script controls the arm in this test. Now put something of your own in its place.

<div class="paths">

[**Test a system** An agent, an operating system or your own program](use.md#test-a-system)

[**Build a place** A street, an office, a room, from a sentence or a short file](use.md#build-a-place)

[**Make a block** A device or a building with its own logic](use.md#make-a-block)

[**Test a policy** Navigation and manipulation models](use.md#test-a-policy)

</div>

## Build it with us

One open world in which any robot system can be tested as a whole, before it meets people. That is too much for one team, so the foundation is small and the library belongs to everyone.

<div class="steps">

1. **Make** a block, a place or a material. Your coding agent can do most of it.
2. **Check** it. One command presses the buttons and takes the pictures.
3. **Share** it with a pull request, or from your own repository. Others add it with one line.

</div>

Text goes into git, and large models stay at a public address with a checksum, so a clone stays small. You remain the author of what you make.

[How to contribute](contribute.md) · [What is missing](roadmap.md#help-wanted) · [The specification](block-spec.md)

## Cite EmbodiedOSWorld

If you use EmbodiedOSWorld in your work, please cite the [GitHub project](https://github.com/enkerewpo/EmbodiedOSWorld).

```bibtex
@software{han2026embodiedosworld,
  author = {Han, Yulong},
  title  = {{EmbodiedOSWorld}: A Composable Indoor--Outdoor Test
            Environment for Agentic Operating Systems for Embodied {AI}},
  year   = {2026},
  url    = {https://github.com/enkerewpo/EmbodiedOSWorld}
}
```

<div class="evaluation">

Pictures are Cycles renders of the simulated scenes. Kitchen objects are adapted from the [RoboCasa Team, Lightwheel AI and Objaverse contributors](kitchen-assets.md#attribution-and-modifications) (CC BY 4.0). See also the [robot model licenses](robots.md#model-licenses) and [scene credits](scenes.md#assets-and-licenses).

</div>
