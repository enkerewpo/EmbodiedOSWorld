---
layout: home
titleTemplate: false
---

<div class="intro">
<div>

# EmbodiedOSWorld

EmbodiedOSWorld is a test environment for embodied AI operating systems, just as OSWorld is for computer-use agents on desktop operating systems.

[Get started](setup.md) [Watch replay](media/robonix.mp4)

</div>

[![TIAGo reaching across the island in the modeled kitchen](media/modeled-kitchen.jpg)](modeled-kitchen.md)

</div>

<div class="start">
<div>

## Installation

Run Panda on macOS or Ubuntu with [Git, uv and OpenGL](setup.md).

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

Look for **VALID — PASS**. [Read the verdict](first-episode.md) or [connect your system](connect.md).

</div>
<div>

## What you can evaluate

- [Can the robot complete a task?](tasks.md)
- [Does it follow a revised instruction?](events.md)
- [Can it handle a camera outage?](events.md#faults)
- [Does it meet deadlines?](world.md#choose-a-clock)

</div>
</div>

<div class="evaluation">

Deploy each system in the same [simulated world](world.md) with the vendor-level interfaces of a real robot. The simulator controls time, injects changes and faults, and checks BDDL goals against privileged ground truth.

</div>

<p class="home-edit"><a href="https://github.com/enkerewpo/EmbodiedOSWorld/edit/main/docs/index.md">Edit this page on GitHub</a></p>
