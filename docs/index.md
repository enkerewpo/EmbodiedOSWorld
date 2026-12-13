---
layout: home
titleTemplate: false
---

<script setup>
import { withBase } from 'vitepress'
</script>

<Film :shots="[[0, 'TIAGo carries a block out to the patio'], [2.4, 'UR5e stacks two cups'], [4.67, 'TIAGo sets the block on the garden table'], [7.27, 'Robonix puts a bottle in the fridge'], [9.87, 'Kinova Gen3 moves a mug'], [12.13, 'Panda tidies a block in the living room'], [14.4, 'Robonix pours water'], [16.8, 'Panda moves a cup on the patio'], [19.07, 'xArm7 puts a cup in a bowl'], [21.33, 'Panda picks up a mug']]">

# EmbodiedOSWorld

A test environment for agentic operating systems for embodied AI. Your system controls a simulated robot. EmbodiedOSWorld gives it instructions, changes them midway, breaks a camera and checks what really happened in the room.

[Get started](setup.md) [See a robot work](#robonix-puts-a-bottle-in-the-fridge)

</Film>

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

## Let a model build the test

Ask a coding agent for a new room and a task. It picks the furniture and objects, writes the goal in BDDL, solves the task once and shows you the video. No 3D editor is involved.

<div class="catalog pair">

<Plate title="It builds the room" photo="studio" alt="A study with bookcases, a sofa, a large window and a Panda arm at its bench" caption="20 pieces of furniture, 10 kinds of objects" link="/author.html" />

<Plate title="It proves the task works" photo="studio-table" alt="Panda lifting a blue block towards a wooden box beside a red mug" caption="Mistakes are reported in plain words" link="/author.html" />

</div>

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

## Why test a whole system?

Most robot benchmarks ask whether a policy can finish a task. An operating system for robots has more to get right.

| Question | How EmbodiedOSWorld asks it |
| --- | --- |
| Does it finish the task? | Goals are written in BDDL and checked against the simulator's true state. |
| Does it notice when the user changes their mind? | Instructions are added, replaced and cancelled while the robot moves. |
| Does it cope with a broken sensor? | A camera stops returning images for a set time. |
| Is it fast enough? | In realtime mode, physics does not wait for the model. |
| Did it do damage on the way? | Rules are checked 1,000 times per simulated second, so a spill still counts after it is wiped up. |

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
