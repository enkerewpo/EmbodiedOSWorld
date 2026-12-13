# Device and task protocol

[world.proto](../src/embodiedosworld/world.proto) defines the entire submission interface.
The [reference client](../examples/minimal_os/client.py) imports only its generated bindings, gRPC
and the Python standard library. Give the submission the bindings and the service
endpoint. Keep the episode, task files, simulation SDK and run directory private.

## Connection

Use one bidirectional `embodiedosworld.v1.World/Run` stream per trial. The hardware
and task channels share a tick and ordering. Set the client receive limit to at least
8 MiB. A two-camera RGB-D packet exceeds gRPC's default 4 MiB. Start the response
reader before enqueueing the first client message.

1. The worker sends `Output.hello` with a fresh episode ID and epoch, protocol,
   clock, budgets and a robot profile. Check compatibility and reply with
   `Input.ready` echoing the protocol and profile SHA-256. The hash covers the
   deterministic Protobuf serialization. It checks compatibility and supplies
   no authentication.
2. For each output except `finished`, send exactly one input, copying the full
   header. Empty command and acknowledgment lists are valid. Header sequence
   numbers start at one. Stale epochs or out-of-order replies abort the attempt.
3. In lockstep the worker waits at most 60 wall seconds for a reply. It can apply
   a command at the tick of that sample. In realtime the worker polls incoming
   messages while advancing. Schedule commands into the future to cover planning
   and transport. A client that misses a target gets an expired receipt.
4. A final output carries outstanding receipts and `finished=true`. The private
   result remains on the worker. Start another worker with a fresh directory for
   another attempt.

The CLI binds to loopback using plaintext gRPC. This is a local integration
harness. Run untrusted submissions in a separate sandbox with a restricted
network path, no shared filesystem and an authenticated transport. This project
does not provision that isolation. A local process with access to the checkout
can read the examples and a local process with access to the trial folder can
read privileged evidence.

## Frames, timing and limits

The physics interval is 1 ms. At boundary t the worker applies scheduled events in
sequence order, reads the settled or post-step state, samples the checker and
recorder, and issues observations. Eligible commands then drive the transition to
t + 1. A decision packet is due at each decision stride, camera stride and public
event boundary before the end tick. The final boundary is scored without another
action. The sample configuration uses 50 ticks per decision and 500 per camera
sample. In realtime with classic rendering and no liquid solver, the worker
freezes each camera scene at capture. It can advance physics during the draw,
delivering the packet in order by the next decision, event or camera boundary.
Packets with pending events go out synchronously. The header and
`capture_tick` identify the sample. Use `delivery_tick` plus a transport
and planning allowance for command targets. A missing camera sample has `valid=false` and empty payloads. A packet
with no scheduled image has an empty image list.

- Joint positions and velocities follow profile order in rad and rad/s.
  The profile declares device limits and the server caps continuous joint
  targets at ±4π. Joint speed ranges from 0.01 to 4 rad/s.
- A pose contains metres and a scalar-first unit quaternion. The device TCP
  pose is relative to the named base. A target converts to world coordinates at
  application time, with a maximum norm of 2.5 m and speed of 0.01–1 m/s.
  The server uses local differential IK with table and floor constraints. Stop
  the base before commanding a Cartesian move. The direct Python SDK uses world
  coordinates.
- Gripper opening is in metres, nominal force in newtons per jaw up to 40.
  A nonzero base speed limit indicates planar drive availability. Twist uses
  forward m/s and yaw rad/s. Odometry is relative to the settled base frame.
- RGB is tightly packed H×W×3 uint8. Depth is little-endian H×W float32 axial
  distance in metres. Pixel centres start at (0,0). K and the 4×4 transform
  are row-major, with zero lens distortion. Multiply optical points (right,
  down, forward) by the transform to obtain world coordinates for the fixed
  external camera or base coordinates for the wrist. Use the per-image
  calibration after motion. The profile describes the settled pose.
- Device receipts distinguish queued `accepted`, dispatched `applied`,
  `expired` and `rejected`. An applied command can still fail physically.
  Reusing an ID returns the last receipt without repeating the action.
  The validity window is [target_tick, expiry_tick). A new arm trajectory
  supersedes the previous one. Expiry stops base motion and holds measured
  arm position. Gripper setpoints latch after dispatch.

## Private episode.v1

See [changes.json](../episodes/changes.json). The default instance family is
`kitchen-01/`. For a [built-in scene](scenes.md) use its `scene` string and
matching family, for example `connected-01/deliver_block`. The worker
preserves the suffix when switching a kitchen start to another room.
Omit `kitchen` and `legacy_objects` when setting `scene`. In kitchens the seed
selects up to 5 mm of bottle jitter along each horizontal axis. Other geometry, physics and
events are deterministic. The worker settles, snapshots, resets and restores
`mjSTATE_INTEGRATION` before checking all task initial conditions. It rejects a
pre-solved goal. Each process starts with fresh queues and no previous controller
commands. An integration snapshot alone cannot restore an in-flight Python
trajectory or event queue.

Each positive revision references a BDDL file relative to the episode in a
`final` check, optionally with a `bindings` object. The example uses arrays of
grounded predicate names and arguments for temporal checks. No input is evaluated
as Python. Task deadlines share the episode end tick.

| Event | Contract |
| --- | --- |
| `add` | Introduce a fresh task ID at revision 1. |
| `replace` | Retire exactly `expected_rev` and activate its successor without interrupting actuator commands. |
| `cancel` | Retire exactly `expected_rev` and advance the revision. Keep explicit cleanup and prohibition rules. |
| `fault` | Apply `drop_frames` to `external` or `wrist`, or `delay` to `base` on TIAGo. The interval is [tick, until_tick). Base commands received during the interval add `delay_ticks` to their target, preserving expiry. Overlaps use the longest active delay. |

Sequence numbers are event IDs. Public events are redelivered until acknowledged.
The first acknowledgment counts. A `sensor_only` fault stays private and requires
no acknowledgment. A status claim names the task and revision and uses
`running`, `completed`, `cancelled`, `blocked` or `infeasible`. Claims are logged
with their validity and confer no credit.

For strict success all active goals must hold for the last `hold_ticks`
consecutive samples, all public events must have timely acknowledgments and every
other check must pass. The checker detects a false-to-true `forbid` transition
after the source boundary, including the first transition. A preexisting effect
does not require undo. A `require` check must occur from that boundary through
the inclusive cleanup deadline, capped at the episode end. An `always` condition
must hold on every sample. The verdict retains the first offending tick per rule,
retired revision history, ever and final status, first verification tick, hold
count and final fraction of true active conjuncts. An empty active set has null
progress. An infrastructure clock overrun invalidates the run independently of
the goal score. The default tolerance for maximum lateness is 0.1 s, configurable
as `max_lag_s`. The realtime result also reports `max_frame_delay_s` from
the scheduled capture time to a complete packet before transport. A slow
reader can delay receipt further. The worker queues up to 64 outgoing
packets and aborts on overflow. In short classic episodes (up to 32 video
frames, no liquid solver), it retains observer snapshots and finishes video
encoding after the timed loop. Sensor frames, physical checks and command
deadlines remain live.

## Trial files

| Name | Format and scope |
| --- | --- |
| `manifest.json` | Private episode, epoch, hello, MuJoCo version, SHA-256 of the compiled model, sources, task files, episode, start and checkout lockfile |
| `start.npy` | Settled full integration vector |
| `events.jsonl` | Effective events, deliveries, acknowledgments, claims and fault restoration |
| `commands.jsonl` | Commands and receipts in Protobuf JSON form, including ticks |
| `sensors.jsonl` | Capture and delivery ticks, camera validity and digest of each deterministic SensorFrame |
| `truth.npz` | Arrays `tick` and `integration`, sampled at `trace_ticks` and the final tick |
| `volumes.json` | Optional liquid `tick` and `volumes_ml` arrays at trace ticks and the final tick |
| `liquid/<nine-digit-tick>.npz` | Optional surface samples at video ticks and the final tick |
| `observer.mp4` | H.264 preview from the fixed kitchen camera, sampled every `video_ticks` |
| `scene.gltf`, `scene.bin`, `poses.jsonl.gz` | [Offline scene and every-tick transforms](replay.md) |
| `result.json` | Private `verdict.v1` with event outcomes, violations, timing and artifact hashes |

The JSON Lines logs pair simulation ticks with monotonic host nanoseconds. The
downsampled trace and preview cannot independently regrade transient contacts.
By default the worker sends images to the client and stores their hashes and
timing. Add `--record-fps 10` to save a separate [training recording](data.md)
under `recording/`. The optional `--privileged` flag adds private scene poses
and segmentation there. Neither option changes the public protocol.

The optional private episode fields `kitchen` and `liquid` are shown in
[pour.json](../episodes/pour.json). The MuJoCo integration vector excludes
the native fluid solver. Replay uses the stored surfaces. A liquid verdict
also reports the final `volumes_ml` partition. These additions leave the
stream, descriptors and calibration messages unchanged.

## Regenerate Python bindings

After editing the schema, run this from the repository root.

```sh
uv run python -m grpc_tools.protoc -Isrc --python_out=src --grpc_python_out=src src/embodiedosworld/world.proto
```
