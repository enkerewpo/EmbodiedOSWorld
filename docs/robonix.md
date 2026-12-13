# Robonix stows a bottle

> Put the capped bottle upright inside the refrigerator. Release it and close the door.

[Robonix](https://github.com/syswonder/robonix) received this request, a Panda arm and a closed refrigerator. Nobody told it where the handle or the bottle was, and it had no ready-made grasping skill. This page shows how it worked that out from camera images.

<figure>
<video controls playsinline preload="none" width="1280" height="720" poster="./media/robonix.jpg" :src="withBase('/media/robonix.mp4')" aria-label="Robonix opens the refrigerator, stows the bottle and closes the door"></video>
<figcaption>2 min 47 s. Movement plays at simulated speed. Pauses while the model thinks are cut to 1.5 s each.</figcaption>
</figure>

<script setup>
import { withBase } from 'vitepress'
</script>

## What Robonix had to work with

Robonix's planner is a language model that writes Python. It could call functions to take a picture, read depth, read the arm's state, compute joint angles and move the arm or gripper. Variables stay in memory between calls, so it can measure in one step and use the result in the next.

It did not get object positions, a grasp planner, a recorded motion or its score.

## Step 1. Find things in the picture

![The external camera view with the pixels that were sampled along the door, the handle and the bottle](media/robonix-pixels.png)

The model picked 24 pixels by looking at the images and read the depth along three rows to find the edge of the door. The camera's calibration turns each pixel with depth into a position near the robot.

For example, pixel (382, 341) is 1.346 m from the camera. That puts it 447 mm in front of the robot base, 89 mm to the right and 163 mm up.

## Step 2. Work out the shapes

![Top view with the estimated hinge, the handle and the bottle](media/robonix-geometry.png)

One pixel only gives a point on a surface. The model combined several points to estimate where the hinge is, where the handle is and how wide the bottle is. From the hinge and the handle it planned an arc for pulling the door.

## Step 3. Move and check

| Time in the video | What happens |
| --- | --- |
| 0:00 to 1:22 | It hooks the closed fingertips behind the handle and pulls. When the arm ends up 11 mm from where it should be, it measures again and corrects its tilt. |
| 1:22 to 2:01 | It estimates the bottle's radius as 31.9 mm and grasps it. The gripper stays 59 to 66 mm open, which confirms that the bottle is still there. It lets go on the lower shelf and looks at the result. |
| 2:01 to 2:40 | Its first look at the door finds no points, so it looks elsewhere. It estimates that the door is open by 35° and pushes it shut in six moves. |

The [results page](agent-measurements.md#robonix-refrigerator) covers the full run, including the attempt that failed to start.
