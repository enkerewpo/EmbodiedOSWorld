# gRPC protocol

This page is for writing a client. [Connect your system](connect.md) explains the idea first.

There is one method, `embodiedosworld.v1.World/Run`. It opens a stream in both directions that stays open for the whole episode. [`world.proto`](../src/embodiedosworld/connect/world.proto) defines the messages.

<Exchange />

## The smallest client

This client completes the handshake, acknowledges instructions and never moves the robot. Start a [worker](connect.md#run-a-pair) and run it in place of the example client. The result is a valid run that fails.

```python
import asyncio
import grpc
from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc

async def main():
    options = [("grpc.max_receive_message_length", 8 << 20)]
    async with grpc.aio.insecure_channel(
            "localhost:50051", options=options) as channel:
        stream = rpc.WorldStub(channel).Run(timeout=120)
        async for packet in stream:
            if packet.finished:
                return
            reply = pb.Input(header=packet.header)
            if packet.HasField("hello"):
                hello = packet.hello
                assert hello.protocol == "embodiedosworld.v1"
                reply.ready.protocol = hello.protocol
                reply.ready.profile_sha256 = hello.profile_sha256
            for event in packet.events:
                reply.acks.add(event_id=event.event_id)
            await stream.write(reply)

asyncio.run(main())
```

Set the maximum message size to at least 8 MB. Two images with depth are larger than gRPC's default limit of 4 MB.

## The rules of the stream

1. **Read first.** The first `Output` contains `hello`. Check the protocol name and the robot, then reply with `ready` and repeat the profile hash you received.
2. **Answer each packet once, in order.** Copy its `header` into your `Input`. A wrong or late header ends the episode.
3. **Add what you have.** An `Input` can carry acknowledgments, commands and status claims, or nothing.
4. **Stop at `finished`.** Read the last receipts and close the stream. Do not reply.

In lockstep the worker waits up to 60 seconds for an answer. In realtime it does not wait, and the stream ends if 64 packets pile up unread.

## Send a command

A `Command` contains one target: joints, tool position, trajectory, gripper, base, head or torso. A trajectory gives the joint angles point after point, with the time of each point in seconds from the start of the command.

| Field | Meaning |
| --- | --- |
| `id` | A name you choose. Use each one once. Sending it again returns its latest receipt and does not repeat the motion. |
| `target_tick` | When the command should start |
| `expiry_tick` | When it stops being useful. The arm then holds its position and the base stops. The gripper keeps its setting. |

A command that arrives after its target tick expires at once. In realtime, count from `sensors.delivery_tick` and add time for planning and sending. A new arm command replaces the one in progress. [Robots](robots.md#command-limits) lists units and limits, and [Coordinates](coordinates.md) says where zero is.

Receipts tell you what happened to each command.

| State | Meaning |
| --- | --- |
| `accepted` | Waiting for its start tick |
| `applied` | Handed to the motors. This does not mean the arm has arrived, so check the sensors. |
| `expired` | Too late, or its time ran out |
| `rejected` | Not allowed, or the device has a [fault](events.md#faults). `reason` says why. |

## Read the sensors

Packets arrive at decision points, when a camera image is due and when an instruction appears. `capture_tick` is when the measurement was taken. `delivery_tick` is when it was sent. In realtime these differ, because drawing an image takes time.

A client gets joint positions, the tool pose, the gripper, odometry and the default cameras without asking. For more, name it in `Ready.sensors`:

| Name | What comes in each `SensorFrame` |
| --- | --- |
| `joints` | Position and speed of every joint, in the order of `Hello.urdf_joints` |
| `imu` | Orientation, turning speed and acceleration |
| `scan` | A level laser scan with 720 beams up to 12 m, ten times a second |
| `points` | 16 rings of a 3D lidar up to 40 m, ten times a second |
| the name of a camera, such as `head_camera` | Its pictures, with the others. In realtime only the default cameras are there |

`Hello.urdf` describes the robot in URDF with its root at `base_link`. `Hello.srdf` names the links that never touch, which a motion planner needs.

An `Image` with `valid` set to false is a [camera fault](events.md#faults). An empty image list only means that no image was due.

## Report status

`TaskStatus` says whether a task is `running`, `completed`, `canceled`, `blocked` or `infeasible`. The worker records it but gives no credit for it.

## Other languages

Generate bindings from `world.proto` with `src` as the include directory. After changing the schema, regenerate the Python files like this.

```sh
uv run python -m grpc_tools.protoc -Isrc \
  --python_out=src --grpc_python_out=src \
  src/embodiedosworld/connect/world.proto
```
