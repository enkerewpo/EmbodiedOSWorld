# Connect your OS

One attempt uses one ordered, bidirectional gRPC stream. The OS receives
only the service address and the [v1 schema](../src/embodiedosworld/world.proto).
Keep the episode, checker, simulation SDK and output directory on the worker.
The loopback endpoint uses plaintext and assumes trusted local processes.

## Run a pair

Run [the quick start](../README.md#quick-start) once for the environment
and assets. In **terminal A**, from the checkout, select the same renderer.
On Ubuntu with a local OSMesa install, keep the
[library path](../README.md#first-install) in this shell.

```sh
export EOW_RENDERER=classic
if [ "$(uname)" = Linux ]; then export MUJOCO_GL=osmesa; fi
uv run python -m embodiedosworld.server episodes/changes.json out/my-first-run
```

For the [modeled kitchen](modeled-kitchen.md), use
`./quickstart --kitchen modeled` once and append `--kitchen modeled` to
the worker command above. This preserves the orange cup, eight beads and
all scored events. The trial's `manifest.json` records the effective
episode. Omit the flag to run the episode as written.

Wait for `Listening on 127.0.0.1:50051`. In **terminal B**, from the checkout,
run the [copyable adapter](../examples/minimal_os/client.py).

```sh
uv run examples/minimal_os/client.py 127.0.0.1:50051
```

If the port is busy, append `--port 0` to the worker command and pass its
printed endpoint to the adapter. Each worker accepts one stream. Wait for
terminal A to exit and read its verdict and `out/my-first-run/result.json`.
Choose a fresh output path each time. For a no-motion control, start a
new worker and use `uv run scripts/client.py --noop` on the default port.
Expect a valid failure even with timely acknowledgments.

## Bindings

Generate a client for your language from the [proto](../src/embodiedosworld/world.proto)
with `src` as the include root. The fully qualified method is
`/embodiedosworld.v1.World/Run`. Both sides stream messages. Allow **at
least 8 MiB** per incoming message. Two RGB-D images exceed the usual
4 MiB receive limit. Python bindings ship in the package.

```python
import grpc
from embodiedosworld import world_pb2 as pb, world_pb2_grpc as rpc

channel = grpc.aio.insecure_channel(
    "127.0.0.1:50051", options=[("grpc.max_receive_message_length", 8 << 20)])
stream = rpc.WorldStub(channel).Run()
```

Create the async channel inside the running event loop. Read before writing.
The [full adapter](../examples/minimal_os/client.py) owns the channel,
cancels outstanding work and closes it on return or error.

## Exchange

```text
Worker                                      OS
       -- Output(header, hello) --------->
       <- Input(same header, ready) ------
       -- Output(header, sensors, events?, receipts?) -->
       <- Input(same header, acks?, commands?, claims?) -
                    repeat
       -- Output(header, receipts?, finished=true) -->
                    no reply
```

| Handle | Send |
| --- | --- |
| `Hello` with clock, end tick, ACK budget and `RobotProfile` | Check protocol and robot. Echo the protocol and profile SHA-256 in `Ready`. In Python use `packet.HasField("hello")`. |
| Every nonterminal `Output` | Exactly one ordered `Input` with its complete `Header` (episode ID, epoch, stream sequence, simulation tick). Use `pb.Input(header=packet.header)` even when idle. |
| Public `TaskEvent` including a repeated delivery | Send `Ack(event_id)` every time. Dispatch once per ID within the episode and epoch. The first ACK counts. |
| `SensorFrame` and zero or more `Image` messages | Optionally send `Command` with a unique ID, target and exclusive expiry tick. Select one of joints, TCP, gripper or base. |
| `Receipt` with accepted, applied, expired or rejected state | Track by command ID. Optionally send a `TaskStatus` claim with task, revision and state. The worker checks actual effects. |
| `finished` and any last receipts | Stop reading, cancel jobs and close the channel without another reply. |

## Handle a change of plan

In [the first episode](../episodes/changes.json), the adapter starts cancellable
300 ms planning calls for A and B. At tick 100, `replace` retires A@1.
The adapter cancels that job and starts a fixed lift skill for A@2 using
the sensed TCP orientation. At 600, `cancel` retires B@1. Its job stops
while the lift continues. The drawer was already closed. This run exercises
cancellation without demonstrating how to close an open drawer.

- Keep the reader responsive. Awaiting inference inside the reader can delay
  ACKs, cause redelivery and make commands expire. Offload blocking work to
  a cancellable worker and discard stale completions by task and revision.
- A replacement or cancellation does **not** retract actuator commands.
  Drop unsent work, supersede unsafe motion and honor cleanup deadlines.
  The gripper latches. Arm expiry holds position. A base command expires
  to zero velocity. See the [device rules](interface.md#frames-timing-and-limits).
- Use `capture_tick` for the measurement and `delivery_tick` for its delivery.
  A receipt for tick 100 can arrive in the packet at 150. Check image
  `valid` before decoding. At 500 the wrist image is invalid with empty
  bytes. Between camera ticks the list is empty. ACK only public events.
- The TCP uses metres in the base frame and a unit quaternion in wxyz order.
  RGB uses H×W×3 bytes. Depth uses little-endian float32 metres. Apply
  each image's calibration for its optical frame (right, down, forward).
- Lockstep waits for replies. With `--clock realtime`, schedule ahead for
  computation and transport. Start from the sensor delivery tick. The
  worker can advance while a frozen camera scene renders. A late target expires even before its expiry
  tick. The worker reports missed targets, maximum lag and the first rule
  violation. An **INVALID** trial cannot establish OS performance even if
  the physical goal passed.
