# Connect a coding agent

Claude Code, Codex, OpenCode and similar tools can drive the robot in three ways, and mix them freely:

- **Write a program** that imports the [robot library](#write-a-program) and uses the arm, gripper and cameras directly.
- **Call tools** over [MCP](https://modelcontextprotocol.io/) to look at a camera, move the arm or read messages.
- **Run commands** in a shell.

All three use the same robot functions. If you are building a complete system, you can also [connect over gRPC](connect.md).

## Register the tools

[Install EmbodiedOSWorld](setup.md) first. Then this adds a simulated robot to Claude Code.

```sh
claude mcp add embodiedosworld -- eosworld mcp --robot panda
```

Other clients take the same command as JSON. If an app cannot find `eosworld`, write the full path that `which eosworld` prints, or `where eosworld` on Windows.

```json
{
  "mcpServers": {
    "embodiedosworld": {
      "command": "eosworld",
      "args": ["mcp", "--robot", "panda"]
    }
  }
}
```

`--robot` takes any arm or `tiago`. Add `--scene my-scene.json` for a place of your own, or `--kitchen modeled` for a kitchen.

Without `--robot`, `eosworld mcp` offers the robot that already runs: the one you [started yourself](#try-the-tools-by-hand), or the one of the [trial](#trial).

## What the agent can do

The tools have the same names as the [Python methods](#write-a-program).

| Tool | What it does |
| --- | --- |
| `inbox`, `ack` | Read the next message from the user and confirm it. |
| `capture` | Take a color picture with depth, from the `external`, `wrist` or TIAGo's `head` camera. |
| `depth_point` | Turn a pixel of the last picture into a position in meters. |
| `state` | Read joint angles, limits and the tool position. |
| `move_joints`, `move_tcp`, `set_gripper` | Move the joints, move the tool to a position, or open and close the gripper. |
| `navigate`, `move_base` | Go to a position around obstacles, or move at a speed for a while, which also works on ramps and stairs. For robots with wheels or legs. |
| `turn_head`, `move_torso` | Turn TIAGo's head or raise its torso. |
| `wait` | Wait until a movement ends or a message arrives, at most 12 seconds. |
| `status`, `stop` | See what is running, or ask the robot to hold still. |

Positions are in the [base frame of the robot](coordinates.md#robot-base). Each call takes 100 simulated milliseconds, so an agent that calls many tools uses up its time. `wait` takes only as long as it waits. Calls that are refused are free, and say what was wrong.

## Use the tools in a shell {#try-the-tools-by-hand}

Start a robot and leave it running. It prints `Ready` when it can be used.

```sh
eosworld robot panda --window
```

Every command in another terminal then uses this robot.

```bash
eosworld tools
eosworld call state
eosworld call capture '{"camera": "wrist"}'
eosworld call set_gripper '{"width_m": 0.02, "force_n": 10}'
eosworld call wait '{"device": "gripper", "timeout_ms": 3000}'
```

`tools` lists every tool with its arguments. `call` prints the answer as JSON. `capture` saves the pictures as PNG files and prints their paths, so an agent can open the one it needs. The world stands still between calls. Ctrl+C stops the robot.

| Exit code | Meaning |
| --- | --- |
| 0 | The robot accepted the call |
| 1 | It refused, and standard error says why |
| 2 | No robot is running, or the command is wrong |

You, an MCP client with `eosworld mcp` and a program with `Robot()` can share the robot. `eosworld robot` takes the same `--scene`, `--kitchen` and `--window` as `eosworld mcp`.

In a [trial](#trial) the robot already runs. There `eosworld call inbox` and `eosworld call ack` read and confirm the messages of the user.

To find out where something is, pick a pixel in the last picture, `u` to the right and `v` down from the top left. Use the `frame_tick` that came with the picture.

```bash
eosworld call depth_point '{"camera": "wrist", "frame_tick": 300,
  "u": 320, "v": 240}'
```

If that pixel has no depth, the coordinates are null.

## Write a program

The robot is a Python library. A program can take a picture, work with the pixels as NumPy arrays, calculate, move and check its own result. This one finds two blocks by their color and stacks them.

```python
import numpy as np
from PIL import Image

from embodiedosworld import Robot


def find(picture, color):
    """Middle of a block's top face, and its height."""
    image = Image.fromarray(picture.rgb).convert("HSV")
    hue, strength, light = np.moveaxis(np.int16(image), 2, 0)
    near = abs((hue - color + 128) % 256 - 128) < 8
    on_table = picture.depth < 2  # m, so grass in the background is left out
    rows, columns = np.nonzero(near & on_table & (strength > 130) & (light > 70))
    points = np.array([picture.point(u, v)
                       for u, v in zip(columns, rows)])
    low, high = points[:, 2].min(), points[:, 2].max()
    top = points[points[:, 2] > high - .004]
    middle = (top.min(axis=0) + top.max(axis=0)) / 2
    return middle, high - low


YELLOW, RED = 32, 248  # hue, from 0 to 255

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

Run it with `eosworld run examples/stack_blocks.py`.

| Part of the robot | What you can call |
| --- | --- |
| `robot.camera`, `robot.wrist` | `capture()` returns a picture with `rgb`, `depth` in meters, the calibration, `point(u, v)` for the position of one pixel and `points()` for all of them. |
| `robot.arm` | `move_tcp(position, quaternion)`, `move_joints(angles)`, `get_tcp_pose()`, `get_joint_positions()` |
| `robot.gripper` | `open()`, `set_width(width)`, `get_width()`, and `close()`, which is true if something is between the fingers. |
| `robot.base` | With wheels or legs: `navigate(x, y, yaw)`, `move(linear, angular, sideways, seconds)`, `get_odometry()` |
| `robot.head`, `robot.torso` | On TIAGo: `turn(pan, tilt)`, `move(height)` |
| `robot` | `read()` for the next message from the user, `state()`, `stop()` |

A movement waits until it is finished. With `blocking=False` the program goes on and can `wait()` later. A movement that does not arrive raises `RobotError` and says why.

### The same program in a trial {#library-in-a-trial}

`Robot("panda")` starts a simulation in your own process, with the same options as [`Simulation`](api.md), such as `scene="my-scene.json"`. `Robot()` takes the robot that already runs, from `eosworld robot` or from the trial around the program. All other lines stay the same.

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

[Run agent trials](agent-trials.md) explains how to repeat the test or add another agent.
