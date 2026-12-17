# Connect your system

Your system talks to EmbodiedOSWorld the way it would talk to a robot. It receives joint positions, camera images and instructions, and it sends motion commands. The connection is a single [gRPC](https://grpc.io/) stream, so you can use any language that gRPC supports. Systems for ROS 2 use the [ROS 2 bridge](ros2.md).

Choose how to connect before you start:

| Goal | Entry point | Where to look |
| --- | --- | --- |
| Try the robot without a test | `Robot("panda")`, `eosworld mcp --robot panda` or [`eosworld robot panda`](agents.md#try-the-tools-by-hand) | A new simulation; no orders or score |
| Run a scored episode over gRPC | `eosworld serve` and a client, as below | `result.json` in the worker's output directory |
| Use the robot inside an [agent trial](scoreboard.md#submit) | `Robot()` or `eosworld mcp` **without** `--robot` | The trial provides the connection and writes `run.json` and `verdict.json` |

## Run both sides yourself {#run-a-pair}

Run [the first episode](first-episode.md) once so that the files are downloaded. Then open two terminals in the same folder.

**Terminal A** starts the worker. On Ubuntu, first run `export MUJOCO_GL=osmesa`. In PowerShell, use `$env:EOW_RENDERER = "classic"` instead of the `export` line below.

```sh
export EOW_RENDERER=classic
eosworld serve episodes/changes.json out/my-first-run
```

**Terminal B** starts the example client once the worker prints `Listening`.

```sh
eosworld run examples/minimal_os/client.py 127.0.0.1:50051
```

Expect `PASSED` in terminal A. Check `out/my-first-run/result.json`. Both programs exit: each worker accepts **one** client and needs a new output directory. If port 50051 is taken, add `--port 0` to `eosworld serve` and replace `127.0.0.1:50051` in the client command with the address printed by that worker.

Add `--window` to `eosworld serve` or `eosworld mcp` to watch the robot while your system controls it. The outside picture follows a robot that moves around. The observer video is recorded separately.

Now check that acknowledging every instruction is not enough to pass. **Restart the worker in terminal A** with a different output directory:

```sh
eosworld serve episodes/changes.json out/noop
```

**Terminal B**, after the new `Listening` message:

```sh
eosworld run scripts/client.py --noop --address 127.0.0.1:50051
```

The arm stays still. Terminal A should print `FAILED` and exit with code 1: the client replied but did not lift the cup. `INVALID` (code 2) means the run cannot be scored.

## What the two sides say

<Exchange />

The worker describes the robot first. Reply with `ready`, then answer each observation in order, even if the reply contains no commands. In [lockstep](world.md), the worker waits for each answer. In realtime, physics continues while you plan. Do not reply to `finished`.

The [protocol reference](interface.md) lists every message. The [example client](../examples/minimal_os/client.py) is about 100 lines of Python.

## Write your client

1. **Read the robot profile.** The first message lists the joints, cameras, limits and gripper width. Use it instead of hard-coding one robot. See [Robots](robots.md).
2. **Acknowledge every instruction.** Tell the worker that you received it, even if you are still deciding what to do. In the first episode you have 150 simulated milliseconds.
3. **Keep reading while your model thinks.** Run the model in a separate task. If the instruction changes before the answer arrives, throw the answer away.
4. **Replace motion that is no longer wanted.** Canceling a task does not stop the arm. Send a new target and check the sensors. An `accepted` receipt means the command was queued; `applied` means the target was set, not that the arm arrived.

## Connect an agentic operating system {#operating-systems}

The configurations below start a **standalone** Panda for each MCP server. They do not attach to `eosworld serve`. Try the `state` tool first. An empty `inbox` is normal here. To receive scored orders instead, launch the client [inside an agent trial](agents.md#library-in-a-trial) and use `eosworld mcp` without `--robot`.

**OM1**, in the JSON5 configuration:

```json
"mcp_servers": [{
  "name": "embodiedosworld", "transport": "stdio",
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eosworld", "mcp", "--robot", "panda"]
}]
```

**PhyAgentOS**, under `tools` in its configuration:

```json
"mcpServers": {"embodiedosworld": {
  "command": "uv", "args": ["--directory", "/path/to/EmbodiedOSWorld",
    "run", "eosworld", "mcp", "--robot", "panda"]
}}
```

**InsightOS**, in `configs/semantic-server.yaml`:

```yaml
mcp_servers:
  - name: embodiedosworld
    transport: stdio
    command: uv
    args: [--directory, /path/to/EmbodiedOSWorld,
           run, eosworld, mcp, --robot, panda]
```

[Robonix](robonix.md) takes another route. Its model writes Python that calls the cameras and the arm. Its [mapping, navigation and arm services](robonix-services.md) connect through ROS 2.

## Keep the test fair

For a gRPC test, give your system only the address and the [message definitions](../src/embodiedosworld/connect/world.proto). Keep task files, true object positions and scores on the worker side. The example client knows the cup's position; use it to check the connection, not as a perception baseline.

Agent trials and gRPC trials deliver orders and faults the same way. In `episodes/scoreboard/cafe.change.json`, for example, the order changes once the base has moved for 15 simulated seconds. Keep the clock of the task file when comparing systems.

The connection is not encrypted and is meant for one machine. To test a system that you do not trust, run it in a container without access to the worker's files. The [coding agent guide](agents.md) includes one.
