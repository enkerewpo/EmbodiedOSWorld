# gRPC protocol

[world.proto](../src/embodiedosworld/world.proto) defines one ordered, bidirectional stream, `/embodiedosworld.v1.World/Run`. Python bindings ship with the package.

## Read and acknowledge

Start a [fresh worker](connect.md#run-a-pair) on the default port. Run this Python client instead of the adapter. It exercises the handshake and acknowledgments. The episode fails because it sends no motion.

```python
import asyncio
import grpc
from embodiedosworld import world_pb2 as pb, world_pb2_grpc as rpc

async def main():
    options = [("grpc.max_receive_message_length", 8 << 20)]
    async with grpc.aio.insecure_channel("localhost:50051", options=options) as channel:
        stream = rpc.WorldStub(channel).Run(timeout=120)
        async for packet in stream:
            if packet.finished:
                return
            reply = pb.Input(header=packet.header)
            if packet.HasField("hello"):
                hello = packet.hello
                if hello.protocol != "embodiedosworld.v1" or hello.profile.robot != "panda":
                    raise ValueError("Expected a v1 Panda worker")
                reply.ready.CopyFrom(pb.Ready(protocol=hello.protocol,
                                              profile_sha256=hello.profile_sha256))
            for event in packet.events:
                reply.acks.add(event_id=event.event_id)
            await stream.write(reply)

asyncio.run(main())
```

Allow at least 8 MiB per message. Two RGB-D images exceed the default 4 MiB.

## Exchange

1. Read `Output.hello` first. Verify protocol and `RobotProfile`, then echo the protocol and deterministic profile SHA-256 in `Ready`. The hash checks compatibility only.
2. Reply to each nonterminal `Output` with exactly one `Input`. Copy episode ID, epoch, stream sequence (starts at 1) and sample tick. Stale epochs and out-of-order replies abort the stream.
3. Send [acknowledgments](events.md) and optional commands. `TaskStatus` claims name a task, revision and state (`running`, `completed`, `cancelled`, `blocked` or `infeasible`). Claims earn no credit.
4. Process final receipts on `finished`, cancel pending work and close without replying. The [verdict](recording.md) stays on the worker.

## Frames, timing and limits

The handshake and lockstep replies have a 60 s watchdog. Packets arrive at decision, camera and public-event boundaries. The [example](first-episode.md) uses 50 ticks per decision and 500 per camera frame.

Use `capture_tick` for observations and `delivery_tick` plus planning and transport time for realtime targets. With classic rendering and no liquid solver, physics can advance while a frozen scene renders. Pending events force synchronous delivery. The outgoing queue holds 64 packets and aborts on overflow.

Each `Command` selects joints, TCP, gripper or base. Follow the [profile limits and frames](robots.md). Supply a unique ID and a window `[target_tick, expiry_tick)`. Missed targets expire immediately. Retrying an ID returns its latest receipt without repeating motion.

| Receipt | Meaning |
| --- | --- |
| `accepted` | Queued for dispatch |
| `applied` | Sent to the actuator. Check sensors for the physical effect. |
| `expired` | Missed target or elapsed window |
| `rejected` | Invalid command. Inspect `reason`. |

A new arm trajectory supersedes the previous one. Expiry holds the measured arm position and stops the base. Gripper setpoints latch.

## Regenerate Python bindings

For other languages, use `src` as the include root. To regenerate the Python files after a schema edit, run

```sh
uv run python -m grpc_tools.protoc -Isrc --python_out=src --grpc_python_out=src src/embodiedosworld/world.proto
```
