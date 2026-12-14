# Coordinates and units

Every number in a scene file, a block or a program follows the rules on this page.

## The short version

- Lengths are in **meters**, `z` points **up** and all axes are right-handed.
- `turn` is in **degrees**, in a scene file and in a block. Joints, motors and everything in a program are in **radians**.
- Positive turns are **counterclockwise** seen from above.
- Quaternions have the scalar first: `[w, x, y, z]`. `[1, 0, 0, 0]` means no rotation.
- One tick is one simulated **millisecond**.

## Which frame a number is in

| Where you read or write it | Frame |
| --- | --- |
| `at` in a scene file | World `x` and `y`. Heights count from the floor |
| `at` together with `on` | From the middle of that surface or room, along its own axes |
| `build` of a block | The block itself |
| `Robot`, MCP tools, shell | The base of the robot |
| `Simulation`, `solve.py` | World |
| gRPC | Tool poses in the base frame. Each image names its own frame |
| `get_odometry()` | Where the robot started |
| `gnss` | Latitude, longitude and altitude on earth |

## World

A robot starts at `x = 0`, `y = 0` and looks along `+x`. So `+y` is on its left, and its worktable is in front of it.

A scene file counts heights from the floor, because that is how people measure a room. In the simulator `z = 0` is where the robot is mounted. That is the floor for a robot on wheels or legs, and the top of the stand for an arm.

| Robot and place | World `z` of the floor |
| --- | ---: |
| TIAGo, Go2 | 0 |
| Arm at the plain table | −0.025 |
| Arm in a kitchen, a room or a scene file | −0.78 |

You only notice this when you mix the two. A camera `eye` at height 1.5 in the scene file of an arm is at `z = 0.72` in `Simulation`. `where("cup.n.01_1")` in `solve.py` already gives world positions.

## Robot base

`Robot` and the tools measure from the base of the robot, as a real one would. For Panda, Gen3 and TIAGo at its starting place this is the same as the world. Three arms differ.

| Robot | Base in the world | So the worktable is at |
| --- | --- | --- |
| xArm7 | 0.12 m up, on a riser | `+x` |
| PiPER | 0.081 m up, on a riser | `+x` |
| UR5e | Turned by 180°, as the maker defines it | `-x` |

When TIAGo drives, its base frame drives with it. A position from an earlier picture is then out of date.

**The tool point (TCP)** lies between the fingertips. Its `z` axis points out of the hand, so it points down when the gripper does. If you leave the quaternion out, `move_tcp` keeps the direction that the hand has.

## Cameras

A picture is 640 × 480. `u` counts pixels to the right and `v` counts them down, both from 0 at the top left.

Depth is in meters along the direction the camera looks, not along the ray to the pixel. In the camera frame `x` goes right, `y` down and `z` forward.

`picture.point(u, v)` does the conversion. The position comes back in `picture.frame`: `"base"` from `Robot` and `"world"` from `Simulation`. By hand it is this.

```python
depth = picture.depth[v, u]
ray = np.linalg.inv(picture.K) @ [u, v, 1]
point = (picture.T @ [*(ray * depth), 1])[:3]
```

`K` is the 3 × 3 calibration and `T` the 4 × 4 pose of the camera in that frame.

## Blocks

The origin is on the floor, in the middle of the block. Seen from the front, `x` goes right, `y` goes back and `z` goes up. The front therefore faces `-y`.

```text
size = (width, depth, height)      # x, y, z
front of the block                 # y = -depth / 2
```

Parts of a door or a drawer are written where they are when it is closed.

In a scene, `at` places the origin and `turn` rotates around it.

| `turn` | The front faces |
| ---: | --- |
| 0 | `-y` |
| 90 | `+x` |
| 180 | `+y` |
| −90 | `-x`, towards the robot if the block stands in front of it |

The check draws a plan from above with a black dot at the front of each block.

## 3D models

glTF files have `y` up and the front facing `+z`. `a.scan` converts them, so a model that follows the standard stands upright with its front to `-y`. Use `turn` and `scale` for one that does not. Blender's glTF export already converts from Blender's `z` up.

## On earth

`"gnss": {"latitude": 51.4779, "longitude": 0, "altitude": 46}` says where the origin of the scene is. `+x` is east and `+y` is north. `"north": 30` turns north by 30° counterclockwise from `+y`. `sim.gnss.to_scene(latitude, longitude, altitude)` turns a reading back into meters.

## Other units

| Quantity | Unit |
| --- | --- |
| Speed of the tool, base or a drawer | m/s |
| Speed of a joint or a turning base | rad/s |
| A motor in a block (`limits`, `speed`) | Meters and m/s when it slides, radians and rad/s when it turns |
| Gripper | Opening between the fingers in meters, force in newtons |
| Mass | kg |
| Depth in saved PNG files | Millimeters as 16-bit numbers, 0 where there is none |
