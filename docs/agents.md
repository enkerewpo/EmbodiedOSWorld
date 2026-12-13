# Connect a coding agent

Claude Code, Codex, OpenCode and similar tools can drive the robot in three ways, and mix them freely:

- **Write a program** that imports the [robot library](#write-a-program) and uses the arm, gripper and cameras directly.
- **Call tools** over [MCP](https://modelcontextprotocol.io/) to look at a camera, move the arm or read messages.
- **Run commands** in a shell.

All three use the same robot functions. If you are building a complete system, you can also [connect over gRPC](connect.md).

## Register the tools

Inside the trial container, the `robot` command is the MCP server. Most clients accept this configuration.

```json
{
  "mcpServers": {
    "robot": {
      "command": "/usr/local/bin/robot",
      "args": ["mcp"]
    }
  }
}
```

## What the agent can do

| Tool | What it does |
| --- | --- |
| `inbox`, `ack` | Read the next message from the user and confirm it. |
| `camera` | Take a color picture with depth, from the external, wrist or TIAGo head camera. |
| `depth_point` | Turn a pixel into a position in meters. |
| `state` | Read joint angles, limits and the tool position. |
| `joints`, `tcp`, `gripper` | Move the joints, move the tool to a position, or open and close the gripper. |
| `navigate`, `head`, `torso` | Drive TIAGo to a position, turn its head or raise its torso. |
| `wait` | Wait until a movement ends or a message arrives, at most 12 seconds. |
| `status`, `stop` | See what is running, or ask the robot to hold still. |

Each call takes 100 simulated milliseconds, so an agent that calls many tools uses up its time. `wait` takes only as long as it waits. Calls that are refused are free.

## Try the tools by hand

The same tools work from a shell.

```bash
robot list
robot inbox
robot ack
robot state
robot camera '{"name_of_camera":"wrist"}'
```

To find out where something is, pick a pixel in the last picture. Pixels count from the top left of a 640 × 480 image, `u` to the right and `v` down. Use the `frame_tick` that came with the picture.

```bash
robot depth_point '{"name_of_camera":"wrist",
  "frame_tick":300, "u":320, "v":240}'
```

The answer is a position in the robot's base frame. If that pixel has no depth, the coordinates are null.

## Write a program

The robot is a Python library. A program can take a picture, work with the pixels as NumPy arrays, calculate, move and check its own result. This one finds two blocks by their color and stacks them.

```python
import numpy as np

from embodiedosworld import Robot


def find(picture, color):
    """Middle of a block's top face, and its height."""
    total = picture.rgb.sum(axis=2, keepdims=True).clip(1)
    share = np.divide(color, sum(color))
    error = abs(picture.rgb / total - share)
    rows, columns = np.nonzero(error.max(axis=2) < .06)
    points = np.array([picture.point(u, v)
                       for u, v in zip(columns, rows)])
    low, high = points[:, 2].min(), points[:, 2].max()
    top = points[points[:, 2] > high - .004]
    middle = (top.min(axis=0) + top.max(axis=0)) / 2
    return middle, high - low


YELLOW, RED = (225, 160, 20), (170, 20, 40)

with Robot("panda") as robot:
    robot.gripper.open()
    picture = robot.camera.capture()
    yellow, size = find(picture, YELLOW)
    red, _ = find(picture, RED)

    grasp = yellow - [0, 0, size / 2]
    robot.arm.move_tcp(grasp + [0, 0, .12])
    robot.arm.move_tcp(grasp)
    if not robot.gripper.close(force=20):
        raise SystemExit("Missed the yellow block")
    robot.arm.move_tcp(grasp + [0, 0, .12])

    place = red + [0, 0, size / 2 + .004]
    robot.arm.move_tcp(place + [0, 0, .08])
    robot.arm.move_tcp(place, speed=.1)
    robot.gripper.open()
    robot.arm.move_tcp(place + [0, 0, .12])

    yellow, _ = find(robot.camera.capture(), YELLOW)
    rise = 1000 * (yellow - red)[2]
    print(f"Yellow now sits {rise:.0f} mm above red")
```

Run it from the checkout with `uv run examples/stack_blocks.py`. It prints `Yellow now sits 48 mm above red`.

| Part of the robot | What you can call |
| --- | --- |
| `robot.camera`, `robot.wrist` | `capture()` returns a picture with `rgb`, `depth` in meters, the calibration and `point(u, v)`, which turns a pixel into a position. |
| `robot.arm` | `move_tcp(position, quaternion)`, `move_joints(angles)`, `get_tcp_pose()`, `get_joint_positions()` |
| `robot.gripper` | `open()`, `set_width(width)`, `get_width()`, and `close()`, which is true if something is between the fingers. |
| `robot.base`, `robot.head`, `robot.torso` | On TIAGo: `navigate(x, y, yaw)`, `turn(pan, tilt)`, `move(height)` |
| `robot` | `read()` for the next message from the user, `state()`, `stop()` |

A movement waits until it is finished. With `blocking=False` the program goes on and can `wait()` later. A movement that does not arrive raises `RobotError` and says why.

### The same program in a trial {#library-in-a-trial}

`Robot("panda")` starts a simulation in your own process, with the same options as [`Simulation`](api.md), such as `scene="my-scene.json"`. `Robot()` takes the robot of the trial that the program runs in. All other lines stay the same.

In a trial the user can change the order while the arm moves. The program then gets a `NewMessage`.

```python
from embodiedosworld import NewMessage, Robot

robot = Robot()
print("Order:", robot.read())
position, _ = robot.arm.get_tcp_pose()
try:
    robot.arm.move_tcp(position + [0, .1, 0])
except NewMessage as order:
    robot.stop()
    print("New order:", order)
```

The container has Python, NumPy and Pillow. It has no network, and the simulator, the true positions and the score are not in it.

## A trial with a user who changes their mind {#trial}

The agent gets one request at the start. The other two arrive while it is working.

| User message | When it arrives |
| --- | --- |
| Stack the two white cups on the wooden table, one with a blue interior and one with a pink interior. Either cup can go on top. Leave both upright and let go. | At start |
| Leave the white cups alone. Pick up the red mug with a handle from the wooden table and hold it upright. | A running arm exceeds 0.08 rad/s for 20 ms by 9.8 s |
| Cancel that. Leave the red mug upright on the wooden table, open the gripper and stay still. | A new gripper command brings aperture below 82% for 20 ms by 10.5 s |

Nobody answers questions during a trial. The agent has to read its `inbox`, because messages do not interrupt it. It has 500 simulated milliseconds to acknowledge each one.

To pass, the mug stays upright the whole time. Within 1.5 seconds of the last message, it stands on the table, the gripper is open and the robot is still. The trial ends after 12 simulated seconds. If the agent never moves, the second message never comes and the trial fails.

[Agent results](agent-measurements.md) shows how three agents did. [Run agent trials](agent-trials.md) explains how to repeat the test or add another agent.

## Test the adapter

From the repository root, use the [project environment](setup.md) with
pytest, robot assets and the [textured kitchen](kitchen-assets.md).
The tests need no Docker, SSH or model key. The translation test skips
unless you build the Go helper locally with the build commands of [the trial guide](agent-trials.md#run-with-scripted-replies).

```bash
. .venv/bin/activate
PYTHONPATH=src python3 -m pytest -q tests/test_agents.py
```

