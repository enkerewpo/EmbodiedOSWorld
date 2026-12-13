# Instructions and faults

People change their minds, and cameras fail. An episode file schedules both, so every system faces the same surprises at the same moment.

## Instructions

| Operation | What the user is saying |
| --- | --- |
| `add` | Here is a new task. |
| `replace` | Do this instead. The task keeps its name and gets a new revision number. |
| `cancel` | Never mind. Cleanup that the task requires still has to happen. |

Your system receives the operation, the task name, the revision and the text. It should answer each one with an acknowledgment. Until you do, the worker sends the instruction again with every packet. Acknowledge repeats as well, but act on each event ID only once.

The first acknowledgment has a deadline, 150 ms in [the first episode](first-episode.md). The limit for your run is in `Hello.task_ack_limit_ticks`. Acknowledging means "I have read this", not "I am finished", so answer before you start planning.

Cancelling a task does not stop the robot. The arm keeps following its last command until your system sends another.

## Faults

| Fault | What your system notices |
| --- | --- |
| `drop_frames` on a camera | Images from that camera arrive empty, with `valid` set to false. |
| `delay` on TIAGo's base | Base commands take effect later than requested, and some expire first. |

A fault lasts for a set time and then goes away. Some faults are announced like an instruction. Others are silent, and your system has to notice them in the sensor data. The wrist camera fault in the first episode is silent.

## Write your own schedule

This is an excerpt from [`episodes/changes.json`](../episodes/changes.json). Times are in milliseconds.

```json
{"seq": 2, "tick": 50, "op": "add", "task": "B", "rev": 1,
 "text": "Also open the upper of the two green drawers."},
{"seq": 4, "tick": 500, "op": "fault", "device": "wrist",
 "mode": "drop_frames", "until_tick": 1000,
 "visibility": "sensor_only"},
{"seq": 5, "tick": 600, "op": "cancel", "task": "B", "rev": 2,
 "expected_rev": 1, "text": "Cancel the drawer request."}
```

Copy the file, change the events and start a [worker](connect.md#run-a-pair) with your copy. Events at the same tick run in `seq` order, and a camera that recovers does so before a new fault starts. [How an episode is scored](tasks.md#score-an-episode) explains how to attach goals and rules.
