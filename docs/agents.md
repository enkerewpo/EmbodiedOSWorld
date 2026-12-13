# Connect a coding agent

Claude Code, Codex, OpenCode and similar tools can drive the robot in three ways, and mix them freely:

- **Write a program** in Python or any other language that calls the robot.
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
| `camera` | Take a colour picture with depth, from the external, wrist or TIAGo head camera. |
| `depth_point` | Turn a pixel into a position in metres. |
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

An agent does not have to make one tool call at a time. It can write a script that measures, calculates, moves and reacts, and run it. The `robot` command works from any language that can start a process.

This Python program finds the yellow block in the external camera picture, picks it up and prints the orders that arrive while the arm is moving.

```python
import json, subprocess

def robot(tool, **args):
    run = subprocess.run(["robot", tool, json.dumps(args)], capture_output=True, text=True)
    return json.loads(json.loads(run.stdout)["content"][0]["text"])

def finish(device):
    while robot("wait", device=device, timeout_ms=4000)["reason"] == "inbox":
        print("New message:", robot("inbox"))
        robot("ack")

def move(x, y, z):
    robot("tcp", xyz_m=[x, y, z], wxyz=[0, 1, 0, 0], speed_m_s=0.2)
    finish("arm")

picture = robot("camera", name_of_camera="external")
x, y, z = robot("depth_point", name_of_camera="external",
                frame_tick=picture["frame_tick"], u=350, v=341)["xyz_m"]
move(x, y, z + 0.10)
move(x, y, z - 0.02)
robot("gripper", width_m=0.02, force_n=20)
finish("gripper")
move(x, y, z + 0.15)
```

The pixel comes from looking at the picture first. `wait` returns early when a message arrives, so the program never misses a change of plan.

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

