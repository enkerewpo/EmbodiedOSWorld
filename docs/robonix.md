# Robonix stows a bottle

> Put the capped bottle upright inside the refrigerator. Release it and close the door.

[Robonix](https://github.com/syswonder/robonix) received this request, a Panda arm and a closed refrigerator. Nobody told it where the handle or the bottle was, and it had no ready-made grasping skill. This page shows how such a system works with what EmbodiedOSWorld gives it: pictures, depth and joint angles.

<figure>
<Movie name="robonix" picture="robonix" label="Robonix opens the refrigerator, stows the bottle and closes the door" />
<figcaption>Movement plays at simulated speed. Pauses while the model thinks are shortened.</figcaption>
</figure>

## What Robonix had to work with

Robonix's planner is a language model that writes Python. It could call functions to take a picture, read depth, read the arm's state, compute joint angles and move the arm or gripper. Variables stay in memory between calls, so it can measure in one step and use the result in the next.

It did not get object positions, a grasp planner, a recorded motion or its score.

## Step 1. Find things in the picture

![The external camera view with the pixels that were sampled along the door, the handle and the bottle](https://embodiedos.world/media/robonix-pixels.png)

The model chose pixels by looking at the image, on the edge of the door, the handle and the bottle. The depth and the calibration of the camera turn each pixel into a position near the robot. With the Python library this is `picture.point(u, v)`, and [Coordinates](coordinates.md#cameras) shows the calculation.

## Step 2. Work out the shapes

![Top view with the estimated hinge, the handle and the bottle](https://embodiedos.world/media/robonix-geometry.png)

One pixel only gives a point on a surface. The model combined several points to estimate where the hinge is, where the handle is and how wide the bottle is. From the hinge and the handle it planned an arc for pulling the door.

## Step 3. Move and check

1. **Open.** It hooks the closed fingertips behind the handle and pulls along the arc. When the arm does not end up where it should, it measures again and corrects its tilt.
2. **Stow.** It grasps the bottle and watches the opening of the gripper. As long as the fingers stay apart, the bottle is still there. It lets go on the lower shelf and takes a picture of the result.
3. **Close.** Its first look at the door finds nothing, so it looks elsewhere, estimates how far the door is open and pushes it shut in short moves.

The checker knew the true positions all along and confirmed the result. Robonix never saw them.

Robonix can also map, navigate and plan arm motion here, with [its existing services](robonix-services.md).
