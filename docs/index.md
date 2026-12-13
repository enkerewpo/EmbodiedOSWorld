---
layout: home
titleTemplate: false
---

<script setup>
import { withBase } from 'vitepress'
</script>

<Film :shots="[[0, 'TIAGo carries a block out to the patio'], [2.4, 'UR5e stacks two cups'], [4.67, 'TIAGo sets the block on the garden table'], [7.27, 'Robonix puts a bottle in the fridge'], [9.87, 'Kinova Gen3 moves a mug'], [12.13, 'Panda tidies a block in the living room'], [14.4, 'Robonix pours water'], [16.8, 'Panda moves a cup on the patio'], [19.07, 'xArm7 puts a cup in a bowl'], [21.33, 'Panda picks up a mug']]">

# EmbodiedOSWorld

A test environment for agentic operating systems for embodied AI. Connect Robonix, Claude Code, Codex, OpenCode or your own system to a simulated robot. EmbodiedOSWorld changes its orders midway, breaks a camera and checks what really happened in the room.

[Get started](setup.md) [See a robot work](#robonix-puts-a-bottle-in-the-fridge)

</Film>

## What it does

<div class="features">

**Connects coding agents**
Claude Code, Codex and OpenCode see through the cameras and move the arm with ready-made tools.

**Lets agents build the tests**
Describe a room and a task in a sentence. The agent builds it, writes the goal and proves that it can be solved.

**Changes the orders midway**
The user adds a task, swaps it or calls it off while the robot is already moving.

**Breaks things on schedule**
A camera goes dark or the wheels respond late, at the moment you choose.

**Checks every millisecond**
Goals and rules are tested against what really happened, not against what the system reports.

**Runs on a laptop**
No GPU is needed. Add one for realistic camera pictures in real time.

</div>

## How it works

Your system sees only what a real robot would show it. EmbodiedOSWorld keeps the true positions and the score to itself.

<Framework />

## Orders change and cameras fail

Orders, faults and rules sit on one timeline, so every system meets the same surprises at the same moment. This is the first episode that you run after installing.

<Timeline />

[Write your own timeline](events.md), or let the clock run on while your model thinks, in [realtime mode](world.md).

## Four ways to connect

<div class="ways">

<div>

### Robot tools over MCP

For Claude Code, Codex, OpenCode and other MCP clients. They call tools such as `camera`, `depth_point`, `tcp` and `gripper`.

```json
{"mcpServers": {"robot": {
  "command": "/usr/local/bin/robot",
  "args": ["mcp"]
}}}
```

[Connect a coding agent](agents.md)

</div>

<div>

### The same tools in a shell

For any agent that can run a command. Each one prints JSON.

```sh
robot inbox
robot camera '{"name_of_camera":"wrist"}'
robot gripper '{"width_m":0.04,"force_n":10}'
```

[See all the tools](agents.md#what-the-agent-can-do)

</div>

<div>

### Python

For agents that write programs. They measure, calculate and move in one script.

```python
from embodiedosworld.sdk import Simulation

with Simulation("panda") as sim:
    rgb, depth, K, pose = sim.camera.capture()
    xyz, turn = sim.arm.get_tcp_pose()
    sim.arm.move_tcp(xyz - [0, 0, .05], turn)
    sim.gripper.close()
```

[Script a robot](motion.md)

</div>

<div>

### gRPC

For a complete system in any language. Sensor data and orders arrive on one stream, and commands go back on it.

```proto
service World {
  rpc Run(stream Input)
      returns (stream Output);
}
```

[Connect your system](connect.md)

</div>

</div>

[Agent results](agent-measurements.md) shows how Claude Code, Codex, OpenCode and Robonix have done so far.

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

## Try it

This runs on macOS or Ubuntu. You need [Git, uv and OpenGL](setup.md), but no GPU and no model account.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

A Panda arm lifts a cup while its instructions change. The run ends with `VALID — PASS`. [Walk through what happened](first-episode.md), then [connect your own system](connect.md).

<div class="evaluation">

Pictures are Cycles renders of the simulated scenes. Kitchen objects are adapted from the [RoboCasa Team, Lightwheel AI and Objaverse contributors](kitchen-assets.md#attribution-and-modifications) (CC BY 4.0). See also the [robot model licenses](robots.md#model-licenses) and [scene credits](scenes.md#assets-and-licenses).

</div>
