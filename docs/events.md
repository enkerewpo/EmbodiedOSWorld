# Instructions and faults

People change their minds, and hardware fails. An episode file schedules both, so every system faces the same surprises at the same moment.

## Instructions

| Operation | What the user is saying |
| --- | --- |
| `add` | Here is a new task. |
| `replace` | Do this instead. The task keeps its name and gets a new revision number. |
| `cancel` | Never mind. Cleanup that the task requires still has to happen. |

Your system receives the operation, the task name, the revision and the text. It should answer each one with an acknowledgment. Until you do, the worker sends the instruction again with every packet. Acknowledge repeats as well, but act on each event ID only once.

The first acknowledgment has a deadline, 150 ms in [the first episode](first-episode.md). The limit for your run is in `Hello.task_ack_limit_ticks`. Acknowledging means "I have read this", not "I am finished", so answer before you start planning.

Canceling a task does not stop the robot. The arm keeps following its last command until your system sends another.

## Faults

| Device | Fault | What your system notices |
| --- | --- | --- |
| `external`, `wrist` | `drop_frames` | Images from that camera arrive empty, with `valid` set to false. |
| `external`, `wrist` | `freeze` | The last picture before the fault keeps arriving, with `valid` still true. The calibration stays current, because it comes from the joints. |
| `base` | `delay` | Base commands take effect `delay_ticks` later than requested, and some expire first. |
| `arm`, `gripper`, `base` | `stall` | The device stops where it is. Commands are accepted, then `rejected` with the reason `device fault` at their start tick. A gripper that holds an object keeps its grip. |
| `odometry` | `drift` | The position slides along the robot's heading by `drift_m_s` meters per second, even at rest. The error stays after the fault ends, as it does after wheel slip. |
| `gnss` | `jam` | The receiver sees no satellites and reports `none`. Afterward it has to settle again before it fixes. |
| `gnss` | `no_corrections` | The RTK corrections stop. After ten seconds the position falls back from centimeters to about a meter. |

Only TIAGo has `base` and `odometry`, and `gnss` needs a scene with a [place on earth](scenes.md#satellite-positioning). A stalled device does not resume its old motion when the fault ends, so send a new command. A camera can freeze from tick 1, because it needs a picture to repeat.

A fault lasts for a set time and then goes away. Some faults are announced like an instruction. Others are silent, and your system has to notice them in the sensor data. The wrist camera fault in the first episode is silent.

## Write your own schedule

This is an excerpt from [`episodes/changes.json`](../episodes/changes.json), with the texts shortened. Times are in milliseconds.

```json
{"seq": 2, "tick": 50, "op": "add", "task": "B", "rev": 1,
 "text": "Also open the upper of the two green drawers."},
{"seq": 4, "tick": 500, "op": "fault", "device": "wrist",
 "mode": "drop_frames", "until_tick": 1000,
 "visibility": "sensor_only"},
{"seq": 5, "tick": 600, "op": "cancel", "task": "B", "rev": 2,
 "expected_rev": 1, "text": "Cancel the drawer request."}
```

This one jams the gripper for half a second without telling your system. `delay` also needs `delay_ticks`, a whole number above zero. `drift` needs `drift_m_s`, which can be negative.

```json
{"seq": 6, "tick": 1200, "op": "fault", "device": "gripper",
 "mode": "stall", "until_tick": 1700,
 "visibility": "sensor_only"}
```

Copy the file, change the events and start a [worker](connect.md#run-a-pair) with your copy. Events at the same tick run in `seq` order, and a camera that recovers does so before a new fault starts. [How an episode is scored](tasks.md#score-an-episode) explains how to attach goals and rules.

## Add a fault

Every fault is one entry in `FAULTS` in [`faults.py`](../src/embodiedosworld/episodes/faults.py). The entry names the devices, checks the event's own fields and says what happens through one hook: `picture` for a camera, `delay` for the start of a command, or `tick` for anything that runs every millisecond. To give an existing fault to another device, add the device to its entry. Then copy `test_odometry_drift` in [`test_episode.py`](../tests/test_episode.py), which checks the effect during the fault and after it, and add a row to the table above.

## Light changes

A `light` event changes world lighting at its scheduled tick. It takes the
same optional keys as a scene's `light`. Unspecified keys keep their values.
It does not send a task instruction or require an acknowledgment.

```json
{"seq": 7, "tick": 2000, "op": "light", "light": {"time": "21:30", "lamps": true}}
```

[Day and night](author.md#day-and-night) describes scene lighting, the solar clock, runtime changes, and previews.
