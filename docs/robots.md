# Robots and interfaces

The system under test sees the robot's vendor-level controls and sensors through a [gRPC adapter](connect.md). It can send joint targets, move the tool center point (TCP), set the gripper and drive a mobile base. The worker keeps the ground truth.

Run the [Panda episode](first-episode.md) or inspect the [models](../src/embodiedosworld/robots.py) locally.

```sh
uv run python -c 'from embodiedosworld.robots import ROBOTS; print(list(ROBOTS))'
```

## Tool frames

The TCP lies along the palm's z axis near the grasp point. Linkages can move the pads relative to this fixed point.

| Robot | Hand | Max width (mm) | TCP frame | z (mm) |
| --- | --- | ---: | --- | ---: |
| `panda` | Franka Panda | 80 | `hand` | 103 |
| `ur5e` | Robotiq 2F-85 | 85.4 | `rq_base` | 154 |
| `gen3` | Robotiq 2F-85 | 85.4 | `rq_base` | 154 |
| `xarm7` | UFACTORY | 88.924 | `xarm_gripper_base_link` | 159 |
| `piper` | AgileX | 70 | `link6` | 110 |
| `tiago` | PAL parallel | 90 | `arm_7_link` | 258 |

## Control limits

- **Joints** follow profile order in radians. Use 0.01–4 rad/s. Continuous targets are capped at ±4π.
- **TCP** targets use base-frame metres and unit quaternions in wxyz order. Maximum norm is 2.5 m, speed 0.01–1 m/s. The worker converts to world coordinates at application and uses local differential IK with table and floor constraints. Stop the base first.
- **Gripper** commands use metres and up to 40 N nominal force per jaw.

## TIAGo base

Only TIAGo accepts forward velocity (±0.45 m/s) and yaw rate (±1.5 rad/s, positive left). Odometry measures chassis displacement relative to the settled base. Planar servos omit slip, suspension and encoder noise. See [drive and reset](motion.md#drive-tiago).

## RGB-D

RGB uses packed H×W×3 uint8. Axial depth uses H×W little-endian float32 metres. Pixel centers start at (0,0). Intrinsics and the 4×4 transform are row-major with zero distortion.

Transform optical points (right, down, forward) into the external camera's world frame or the wrist camera's robot base frame. The profile gives reset calibration. Use each image's transform after motion.
