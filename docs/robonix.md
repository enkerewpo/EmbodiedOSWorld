# How Robonix stows a bottle

> Put the capped bottle upright inside the refrigerator. Release it and close the door.

[Robonix](https://github.com/syswonder/robonix) Pilot starts with a closed
door, a bottle outside the refrigerator and a simulated Panda. Follow how it uses
depth to plan a grasp and check the result.

[![Panda replay with the latest camera view and Python commands](media/robonix.jpg)](media/robonix.mp4)

[Watch the replay (2:47, 720p H.264)](media/robonix.mp4).
The main view replays motion at simulated speed in Filament. The inset
shows the last camera image Pilot received. Physics paused during model
calls. The video shows each of 44 waits for 1.5 s while the clock tracks
original wall time.

## What Pilot sees

Pilot discovers the [code_tools](https://github.com/syswonder/skill-code_tools-rbnx)
manual through Atlas. The Panda adapter exposes calibrated RGB-D, robot
state, geometry, inverse kinematics, arm targets, gripper commands and
a clock. Pilot writes Python across calls. The Executor retains variables
and returns images, output and errors. Pilot gets no grasp execution tool,
task skill, reference motion, object poses or score. The [Python kernel](../src/embodiedosworld/policy_tools/README.md)
illustrates this interaction separately.

## From pixels to targets

![Selected pixels and depth samples along the door edge](media/robonix-pixels.png)

Pilot selects 20 external and four wrist pixels, masks rectangular regions
and samples three rows of depth to find the door edge. It uses no detector,
segmentation or grasp proposal tool. For intrinsics K and axial depth d,
the calibrated rotation R and translation t give the point in the robot base.

```text
p_camera = d K⁻¹ [u, v, 1]ᵀ
p_base   = R p_camera + t
```

Pixel (382, 341) at 1.346 m maps to (447.1, −88.5, 162.5) mm.
This is a surface point. Pilot fits the bottle centre from multiple points
and uses the estimated hinge and handle to plan a pulling arc.

![Top view of estimated hinge, handle and bottle geometry](media/robonix-geometry.png)

| Replay | What to watch for |
| --- | --- |
| 0:00–1:22 | Hook closed fingertips behind the handle (radius ≈7 mm). At 11.3 mm tracking error, remeasure and adjust tilt. |
| 1:22–2:01 | Fit the bottle radius (31.9 mm), grasp diagonally and check that jaw width stays at 59–66 mm. Release on the lower shelf and inspect the wrist view. |
| 2:01–2:40 | After an empty point cloud, change the sampled region. Estimate 34.9° of opening, push in six segments, withdraw and compare depth with the initial view. |

[See both submissions, the startup failure and the final hold check](agent-measurements.md#robonix-refrigerator).
