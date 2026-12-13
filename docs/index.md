---
layout: home
title: EmbodiedOSWorld, an embodied AI benchmark and robot simulator for agents
titleTemplate: false
---

<script setup>
import { withBase } from 'vitepress'
</script>

<Film :shots="[[0, 'TIAGo carries a block out to the patio'], [2.4, 'UR5e stacks two cups'], [4.67, 'TIAGo sets the block on the garden table'], [7.27, 'Robonix puts a bottle in the fridge'], [9.87, 'Kinova Gen3 moves a mug'], [12.13, 'Panda tidies a block in the living room'], [14.4, 'Robonix pours water'], [16.8, 'Panda moves a cup on the patio'], [19.07, 'xArm7 puts a cup in a bowl'], [21.33, 'Panda picks up a mug']]">

<p class="kind">A test environment for agentic operating systems for embodied AI</p>

# EmbodiedOSWorld

Build streets and buildings from blocks that work. Let any agent drive a robot from the pavement into the lift. Change its orders and break its sensors on the way.

[How to use it](use.md) [Build with blocks](blocks.md)

</Film>

## One world, from the street to the third floor

<Plate photo="street" alt="A crossroads with an office cut open to show its floors, a café, traffic lights, trees and a robot on the zebra crossing" caption="Street, café and office are made of blocks and form one physical scene. The front of the office is left out for the picture" />

TIAGo crosses the street, takes the ramp, passes the automatic door, calls the lift with its finger and gets out on the third floor. Nothing is loaded on the way, and the robot never jumps.

<div class="catalog">

<Plate title="On the street" photo="street-crossing" alt="TIAGo on the pavement beside the ramp of the office" caption="Satellite positioning with RTK, until a building gets in the way" link="/positioning.html" />

<Plate title="Through the door" photo="street-door" alt="TIAGo entering through the automatic glass door" caption="The door notices the robot and opens by itself" link="/blocks.html" />

<Plate title="Up in the lift" photo="street-lift" alt="TIAGo pressing the lift button, which lights up" caption="A real press on a real button. It lights up and the car comes" link="/scenes.html#street-and-office" />

</div>

## Blocks that work

A block joins the shape of a thing, its materials, its moving parts and the program that runs it. Put blocks together in a short text file. No 3D editor and no huge download.

<div class="ways">
<div>

### Place them

```json
{"blocks": [
  {"block": "crosswalk", "at": [0, 0]},
  {"block": "building", "name": "office", "at": [0, 16],
   "options": {"floors": [["lobby"], ["office", "meeting"]]}}
]}
```

[All the blocks and their options](blocks.md#the-blocks-that-come-with-it)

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

<Plate photo="blocks" alt="Thirty-three blocks, each on its own plinth: buildings, streets, doors, lifts, devices and street furniture, and one empty plinth for yours" caption="33 blocks so far, each scaled to its plinth. The empty one is yours" />

Every block is checked by pressing its buttons. Missing one? Ask your coding agent for it and [share it with everybody](contribute.md).

## Press a button, and something happens

A block is more than a shape. Its buttons, logic, motors, lamps and screens belong together, so a robot can use it like the real thing. Each pair below is one simulation, before and after the press.

<Functions />

Phones, home appliances, lifts, doors, machines: whatever has buttons can be described this way, in [about 40 lines](blocks.md#functions).

## What you can test in it

<Features />

## How it works

Your system sees only what a real robot would show it. EmbodiedOSWorld keeps the true positions and the score to itself.

<Framework />

## Orders change and devices fail

Orders, faults and rules sit on one timeline, so every system meets the same surprises at the same moment. This is the first episode that you run after installing.

<Timeline />

[Write your own timeline](events.md), or let the clock run on while your model thinks, in [realtime mode](world.md).

## Connect any system

Every way below is open to every system. A coding agent can look around with a tool, then write a program that does the rest.

<div class="ways">

<div>

### Write a program

In Python or any other language. This one measures where a block is, picks it up and reads new orders on the way.

```python
import json, subprocess

def robot(tool, **args):
    run = subprocess.run(["robot", tool, json.dumps(args)],
                         capture_output=True, text=True)
    return json.loads(json.loads(run.stdout)["content"][0]["text"])

def finish(device):
    while robot("wait", device=device, timeout_ms=4000)["reason"] == "inbox":
        print("New message:", robot("inbox"))
        robot("ack")

def move(x, y, z):
    robot("tcp", xyz_m=[x, y, z], wxyz=[0, 1, 0, 0], speed_m_s=0.2)
    finish("arm")

picture = robot("camera", name_of_camera="external")
x, y, z = robot("depth_point", name_of_camera="external",
                frame_tick=picture["frame_tick"], u=350, v=341)["xyz_m"]
move(x, y, z + 0.10)
move(x, y, z - 0.02)
robot("gripper", width_m=0.02, force_n=20)
finish("gripper")
move(x, y, z + 0.15)
```

[What a program can call](agents.md#write-a-program)

</div>

<div>

### Call tools over MCP

`camera`, `depth_point`, `tcp`, `gripper`, `navigate` and more, for any MCP client.

```json
{"mcpServers": {"robot": {
  "command": "/usr/local/bin/robot",
  "args": ["mcp"]
}}}
```

### Use a shell

The same tools as commands. Each one prints JSON.

```sh
robot inbox
robot camera '{"name_of_camera":"wrist"}'
robot gripper '{"width_m":0.04,"force_n":10}'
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
| Claude Code, Codex, OpenCode | Programs, MCP tools or a shell | [One full trial each](agent-measurements.md) |
| Gemini CLI, Cursor, GitHub Copilot, Qwen Code, Cline | The same three ways. Each one speaks MCP and runs commands | Not tried yet |
| [Robonix](https://github.com/syswonder/robonix) | Its model writes Python that calls the cameras and the arm | [Puts a bottle in the fridge](robonix.md) |
| [PhyAgentOS](https://github.com/PhyAgentOS/PhyAgentOS-core), [OM1](https://github.com/OpenMind/OM1), [InsightOS](https://github.com/insightos-community/Semantic-Framework) | MCP tools, through the client each one already has | [Connection only](connect.md#operating-systems), no full trial yet |
| [ROSClaw](https://github.com/ros-claw/rosclaw), [ABot-Claw](https://github.com/amap-cvlab/ABot-Claw), [AEROS](https://github.com/s20sc/embodied-capability-modules) | Programs, since their robot code is Python | Not tried yet |

## Agents build the tests too

Give a coding agent one request. No 3D editor is involved.

```text
Read AGENTS.md. Build a small study with a window, and a task in which
the robot tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate title="It builds the room" photo="studio" alt="A study with bookcases, a sofa, a large window and a Panda arm at its bench" caption="It picks from 20 pieces of furniture and 10 kinds of objects. A check reports every collision in plain words." link="/author.html" />

<Plate title="It proves the task works" photo="studio-table" alt="Panda lifting a blue block towards a wooden box beside a red mug" caption="It writes the goal in BDDL, then a program that reaches it. You get the video and a test file." link="/author.html" />

</div>

## Choose how it looks

One setting changes the renderer. The physics stays the same.

<div class="catalog">

<Plate title="Classic" photo="kitchen-classic" alt="The kitchen in plain colours" caption="Plain colours on any computer" link="/rendering.html" />

<Plate title="Filament" photo="kitchen-filament" alt="The same kitchen with wood grain, reflections and sunlight" caption="Textures, reflections and sun shadows in real time on a GPU" link="/rendering.html" />

<Plate title="Cycles" photo="modeled" alt="The same kitchen, path traced" caption="Path traced for pictures and videos, seconds to a minute each" link="/rendering.html" />

</div>

BEHAVIOR-1K and Isaac Lab-Arena need an NVIDIA GPU to run at all, and ManiSkill3 needs a GPU to draw. Here a GPU is optional. With one, Filament's fast setting draws a 1280 × 720 picture in 5.5 to 7 ms.

<Speed />

The scenes differ, so read this as a guide and not a ranking. [All measurements](scene-measurements.md#speed-beside-other-simulators) include physics, where the other two cover more simulated time per second.

## Beside other simulators

Most simulators ask whether the robot reached the goal. EmbodiedOSWorld also asks how the whole system behaved on the way.

<Versus />

We found no other simulator that documents the first four together. A dash means that we found nothing in the project's code or documentation on 13 December 2026. [The full comparison](comparison.md) has the sources, and says when another simulator is the better choice.

## Robonix puts a bottle in the fridge

<div class="replay">
<figure>
<video controls playsinline preload="none" width="1280" height="720" poster="./media/robonix.jpg" :src="withBase('/media/robonix.mp4')" aria-label="Robonix uses a Panda arm to put a bottle in the refrigerator"></video>
</figure>
<div>

[Robonix](https://github.com/syswonder/robonix) is an agentic operating system for embodied AI. Here its model gets camera images and joint readings, but not the positions of objects. It measures where the door handle is, opens the door, places the bottle on a shelf and closes the door again.

[Read how it found the handle](robonix.md)

</div>
</div>

## Robots

All six use the same interface. Your system reads the joints, cameras and limits of each robot when it connects.

<div class="catalog">

<Plate title="Franka Panda" photo="panda" alt="White Panda arm above the kitchen worktop" caption="7 joints, 80 mm parallel gripper" link="/robots.html#franka-panda" />

<Plate title="PAL TIAGo" photo="tiago" alt="TIAGo on its wheeled base at the island" caption="7-joint arm, lifting torso and wheeled base" link="/robots.html#pal-tiago" />

<Plate title="Universal Robots UR5e" photo="ur5e" alt="UR5e with blue joint covers and a two-finger gripper" caption="6 joints, Robotiq 2F-85 gripper" link="/robots.html#universal-robots-ur5e" />

<Plate title="Kinova Gen3" photo="gen3" alt="Gen3 reaching over the cups with a Robotiq gripper" caption="7 joints, Robotiq 2F-85 gripper" link="/robots.html#kinova-gen3" />

<Plate title="UFACTORY xArm7" photo="xarm7" alt="xArm7 bending over the wooden counter" caption="7 joints, xArm gripper" link="/robots.html#ufactory-xarm7" />

<Plate title="AgileX PiPER" photo="piper" alt="PiPER on its riser beside the cups" caption="6 joints, 70 mm gripper" link="/robots.html#agilex-piper" />

</div>

## Scenes

Doors, drawers and appliances open. Walls and furniture are solid.

<div class="catalog">

<Plate title="Modeled kitchen" photo="modeled" alt="Kitchen island, cabinets and open window" caption="Island, working appliances and a garden view" link="/scenes.html#modeled-kitchen" />

<Plate title="Apartment" photo="apartment" alt="TIAGo between the sofa and the living room window" caption="Living room, hallway and study" link="/scenes.html#apartment" />

<Plate title="Patio" photo="patio" alt="TIAGo on the paved patio by a worktable" caption="Outdoor worktable and garden path" link="/scenes.html#patio" />

<Plate title="Indoors to outdoors" photo="connected" alt="Dining room with an open doorway to the patio" caption="A dining room that opens onto the patio" link="/scenes.html#indoors-to-outdoors" />

<Plate title="Textured kitchen" photo="textured" alt="Panda in a kitchen with a wood floor and island" caption="RoboCasa appliances, cups and bowls" link="/scenes.html#textured-kitchen" />

<Plate title="Compact kitchen" photo="compact" alt="Panda in front of a cabinet and sink" caption="The smallest setup, with a cloth towel" link="/scenes.html#compact-kitchen" />

</div>

## Tasks

A task describes the result, not the motion. Any way of getting there counts.

<div class="catalog">

<Plate title="Stack two cups" photo="stack" alt="Panda setting one cup on top of another" caption="Both upright, both released" link="/tasks.html" />

<Plate title="Pour water" photo="pour" alt="Panda tilting an orange mug so that water runs into a blue bowl" caption="At least 80% lands in the bowl" link="/tasks.html" />

<Plate title="Put a bottle in the fridge" photo="fridge" alt="Panda carrying a bottle towards the open refrigerator" caption="Bottle upright inside, door closed" link="/tasks.html" />

</div>

## Start

This runs on macOS or Ubuntu. You need [Git, uv and OpenGL](setup.md), but no GPU and no model account.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

A Panda arm lifts a cup while its instructions change. The run ends with `VALID — PASS`. What next?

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
