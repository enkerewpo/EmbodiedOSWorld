# One interface for every robot

A fixed arm, an arm on wheels and a robot dog have different motors, but your program should not care. Every robot here is made of the same few kinds of devices, and each kind has the same methods on every robot. They are plain Python functions.

```python
from embodiedosworld import Robot

def look_closer(robot):
    if robot.base:  # wheels or legs
        robot.base.navigate(1, .5)
    if robot.arm:
        place, _ = robot.arm.get_tcp_pose()
        robot.arm.move_tcp(place - [0, 0, .03])
        robot.gripper.open()
    return robot.camera.capture()

yard = {"schema": "scene.v1", "ground": "paving"}
for name in ("tiago", "go2", "go2_piper"):
    with Robot(name, scene=yard) as robot:
        picture = look_closer(robot)

with Robot("panda") as robot:  # at its table
    picture = look_closer(robot)
```

## The devices {#devices}

Lengths are in meters, angles in radians, forces in newtons.

| Device | Methods | Robonix primitive |
| --- | --- | --- |
| `arm` | `get_joint_positions`, `get_tcp_pose`, `move_joints`, `move_tcp` | `arm`: `joint_states`, `end_pose`, `joint_command`, `pos_command` |
| `gripper` | `get_width`, `set_width`, `open`, `close`, `max_width` | `gripper`: `state`, `move`, `open`, `grip`, `info` |
| `base` | `get_odometry`, `move` | `chassis` and `quadruped`: `odom`, `move`, `twist_in` |
| `camera`, `wrist`, `head` | `capture` | `camera`: `snapshot`, `depth_snapshot`, `intrinsics`, `extrinsics` |
| `head`, `torso` | `turn`, `move` | none yet |
| satellite receiver | `robot.state()["gnss"]` | `gnss`: `fix`, `rtk_status` |

The kinds follow the primitives of [Robonix](robonix.md), an agentic operating system that runs on real robots. So connecting the two takes little code. We use Python functions in place of messages, as everything here runs in one process.

A device that the robot lacks is `None`. A target that is out of range is refused with a reason, never quietly changed. Pass `blocking=False` to go on while the robot moves, and `wait()` for it later.

`robot.base.navigate(x, y, yaw)` comes on top: it plans a way around what the laser sees. The scan takes steps and ramps for walls, so use `move` there.

## Where each part lives {#layers}

| Layer | File | What it knows |
| --- | --- | --- |
| Your program | | Only the devices |
| `Robot`, MCP and shell tools | `robot.py`, `connect/tools.py` | Only the devices |
| The interfaces | [`interfaces.py`](../src/embodiedosworld/interfaces.py) | One abstract class for each kind, and no robot |
| Drivers | [`robots/drivers.py`](../src/embodiedosworld/robots/drivers.py), [`go2.py`](../src/embodiedosworld/robots/go2.py), [`go2_piper.py`](../src/embodiedosworld/robots/go2_piper.py) | The motors of one robot |
| Robots | [`robots/__init__.py`](../src/embodiedosworld/robots/__init__.py) | Which model and which drivers belong together |

gRPC is only a way in for systems that run in another process or language. [`connect/server.py`](../src/embodiedosworld/connect/server.py) turns its messages into the same calls. A program in Python never needs it.

## Add a robot {#add-a-robot}

A robot is one entry in `ROBOTS`. The Universal Robots UR5e with a Robotiq gripper uses two drivers that exist already:

```python
"ur5e": RobotModel(
    "universal_robots_ur5e/ur5e.xml", "base",
    dict(arm="drivers.ServoArm", gripper="drivers.Robotiq2F85"),
    # then joint names, limits and the pose at the start
    …)
```

If the motors need something new, write a driver. This is all of it for another kind of two-finger gripper:

```python
class PandaHand(SlidingFingers):
    def _command(self, width, force):
        # what the motor gets, and its force limit
        return 255*width/self.max_width, 2*force
```

A driver runs its `update` once every simulated millisecond, before the physics. That is where the [robot dog](robots.md#unitree-go2) computes the torques of its legs.

Then run the tests. They send every robot in `ROBOTS` through the same program.

```sh
uv run pytest tests/test_interfaces.py
```
