# Robonix writes a policy for the refrigerator

> Put the capped bottle upright inside the refrigerator. Release it and close the door.

[Robonix](https://github.com/syswonder/robonix) Pilot received one instruction,
a tool manual and operating constraints. GPT-6.3 wrote Python as it worked.
The simulated Panda started with the door closed and the bottle outside.
On the second submission, it pulled the door open, stowed the bottle on
the lower shelf, let go, closed the door and withdrew.

[![Recorded robot motion, latest camera image and generated Python](media/robonix.jpg)](media/robonix.mp4)

[Watch the 2 min 47 s preview · 720p H.264](media/robonix.mp4). The main
view is a Filament replay. The inset shows the latest camera image returned
to the agent. Motion plays at simulated speed. The simulation paused during
model calls, and the video compresses or stretches each of 44 waits to 1.5 s.
The wall clock shows the original elapsed time.

## What the model could use

Pilot discovered the [code_tools](https://github.com/syswonder/skill-code_tools-rbnx)
manual through Atlas. The deployed copy used a Panda adapter and omitted
grasp execution. It exposed calibrated RGB-D, robot state, geometry helpers,
inverse kinematics, arm targets, gripper commands and a simulation clock.
There were no task skills, reference trajectories, ground-truth object poses
or scoring feedback. The Executor kept Python variables across calls and
returned output, errors and images to Pilot. The public [Python kernel](../src/embodiedosworld/policy_tools/README.md)
illustrates this kind of interaction separately from the Robonix deployment.

## From pixels to targets

The model recognized the bottle and handle in the fixed and wrist views.
It selected 20 external pixels and four wrist pixels, then wrote rectangular
masks and sampled depth along three rows to locate the door edge. It never
called detection, segmentation or grasp proposal tools during the successful run.

![External image with selected pixels, cloud regions and a depth scan across the door edge](media/robonix-pixels.png)

Each pixel gives a ray through the camera intrinsics K. Axial depth d sets
its scale. The calibrated transform maps the result to the robot base.

```text
p_camera = d K⁻¹ [u, v, 1]ᵀ
p_base   = R p_camera + t
```

For example, pixel (382, 341) had depth 1.346 m. Its surface point in the
base frame was (447.1, −88.5, 162.5) mm. The model fitted the bottle center
from many points. It estimated the hinge from the door edge and used the
handle position to compute a pulling arc.

![Top-down geometry inferred from depth, including the handle, hinge and bottle](media/robonix-geometry.png)

| Preview | Decisions and feedback |
| --- | --- |
| 0:00–1:22 | Fit a handle radius near 7 mm. Hook closed fingertips behind it. At 11.3 mm tracking error, pause, remeasure and adjust the tilt. |
| 1:22–2:01 | Fit a bottle radius near 31.9 mm. Adjust the elbow, grasp diagonally and check that jaw width stays within 59–66 mm during transport. Release on the lower shelf and inspect the wrist view. |
| 2:01–2:40 | Recover from an empty point cloud by changing the region. Estimate a 34.9° door angle, push in six segments, withdraw and compare depth with the initial view. |

## Both submissions

| Submission | Outcome | Wall time | Simulated time | Executed cells |
| --- | --- | ---: | ---: | ---: |
| 1 | Failed before motion. A logging change caused an indentation error during Python startup. | 41.32 s | 0.250 s | 0 |
| 2 | Passed after the startup fix, with the same instruction. | 475.51 s | 62.680 s | 29 |

The second run used 24 plans, 17 camera calls and 47 motion commands.
Of 26 model requests, one returned HTTP 500 and was retried. The 25 replies
with usage reported 780,616 tokens including repeated context. Wall time
runs from client launch to exit and excludes OS startup, replay and rendering.

Action replay reproduced the verdicts. In the successful run the bottle
was inside, upright and released with the door closed for the last **8.141 s**
against a 0.200 s requirement. At 100 ms sampling, the door reached 37.9%
of full travel. The task required room for the bottle and a closed door
at the end. A separate `open` check would require 80% travel.

Only one fixed layout (seed 17) was tested. Depth was ideal simulated
surface depth rounded to millimeters. Occlusion can hide targets, and a
reachable arm pose does not guarantee clearance for the fingers, bottle
and door. This trace cannot establish a success rate or hardware transfer.
