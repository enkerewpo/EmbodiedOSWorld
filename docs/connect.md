# Connect your system

Your system talks to EmbodiedOSWorld the way it would talk to a robot. It receives joint positions, camera images and instructions, and it sends motion commands. The connection is a single [gRPC](https://grpc.io/) stream, so you can use any language that gRPC supports.

This page starts the two sides by hand and shows where your system fits.

## Run both sides yourself {#run-a-pair}

Run [the first episode](first-episode.md) once so that the files are downloaded. Then open two terminals in the checkout.

**Terminal A** starts the worker. On Ubuntu, run `export MUJOCO_GL=osmesa` first.

```sh
export EOW_RENDERER=classic
uv run python -m embodiedosworld.server \
  episodes/changes.json out/my-first-run
```

**Terminal B** starts the example client once the worker prints `Listening`.

```sh
uv run examples/minimal_os/client.py localhost:50051
```

Both exit when the episode ends. The score is in `out/my-first-run/result.json`. Every run needs a new output directory. If port 50051 is taken, add `--port 0` to the worker and use the address it prints.

Now try a client that answers politely and never moves. The run is valid, and it fails.

```sh
uv run scripts/client.py --noop
```

## What the two sides say

<Exchange />

The worker speaks first and describes the robot. After that it sends sensor data and waits for one answer each time. Your answer can be empty. Commands and acknowledgments are added when you have them.

The [protocol reference](interface.md) lists every message. The [example client](../examples/minimal_os/client.py) is about 100 lines of Python.

## Write your client

1. **Read the robot profile.** The first message lists the joints, cameras, limits and gripper width. Use it instead of hard-coding one robot. See [Robots](robots.md).
2. **Acknowledge every instruction.** Tell the worker that you received it, even if you are still deciding what to do. In the first episode you have 150 simulated milliseconds.
3. **Keep reading while your model thinks.** Run the model in a separate task. If the instruction changes before the answer arrives, throw the answer away.
4. **Replace motion that is no longer wanted.** Canceling a task does not stop the arm. Your system has to send a new command.

## Connect an agentic operating system {#operating-systems}

A system in Python can import the [robot library](agents.md#write-a-program). For a system that already speaks MCP, register the [robot tools](agents.md) in its own settings.

**OM1**, in the JSON5 configuration:

```json
"mcp_servers": [{
  "name": "robot", "transport": "stdio",
  "command": "/usr/local/bin/robot", "args": ["mcp"]
}]
```

**PhyAgentOS**, under `tools` in its configuration:

```json
"mcpServers": {"robot": {
  "command": "/usr/local/bin/robot", "args": ["mcp"]
}}
```

**InsightOS**, in `configs/semantic-server.yaml`:

```yaml
mcp_servers:
  - name: robot
    transport: stdio
    command: /usr/local/bin/robot
    args: [mcp]
```

On December 13, 2026 we connected the MCP client from each project, unmodified and without a model. Each one listed the 11 Panda tools and read the user's order. The clients of OM1 and InsightOS also read the joint angles and moved the gripper. That shows the connection works. It does not show how well these systems do a task.

[Robonix](robonix.md) takes another route. Its model writes Python that calls the cameras and the arm.

## Keep the test fair

Give your system only the address and the [message definitions](../src/embodiedosworld/world.proto). The task files, true object positions and scores stay with the worker. A system that can read them is no longer being tested.

The connection is not encrypted and is meant for one machine. To test a system that you do not trust, run it in a container without access to the worker's files. The [coding agent guide](agents.md) includes one.
