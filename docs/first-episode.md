# Your first episode

An episode is one complete test. The robot starts in a known position, instructions arrive at set times, and the result is scored at the end. This one lasts 2.6 simulated seconds.

```sh
./quickstart
```

Two programs start. The **worker** runs the simulator and keeps the score. The **client** plays the part of your system. Here it is a [short script](../examples/minimal_os/client.py) that already knows where the cup is.

## What the robot is told

| Time | Event |
| --- | --- |
| 0 ms | Task A. Put the mug beside the bowl. |
| 50 ms | Task B. Also open the upper drawer. |
| 100 ms | Task A changes. Forget the mug and lift the orange cup instead. |
| 500 ms | The wrist camera stops sending images. It recovers at 1,000 ms. |
| 600 ms | Task B is cancelled. The drawer should stay closed. |

The client drops its plans for the mug and the drawer, then lifts the cup. To pass, the cup must be upright, in the gripper and at least 6 cm above the table for the last 200 ms. Spilling at any moment fails the episode.

## What you should see

```text
VALID — PASS
Max lag 0.00 ms (lockstep)
Missed targets none
First violated rule — none
Goal A@2 PASS
```

**VALID** means the test itself ran correctly. **PASS** means the robot met its goals. `A@2` is the second version of task A, the only one still active at the end.

The terminal also prints an output directory. Open these two files.

- `observer.mp4` shows the run.
- `result.json` holds the score. [Recordings](recording.md) describes the other files.

If the client crashed, read `client.log` in the parent directory.

## See a failure that the video misses

The worker checks its rules on every simulation step. The following test opens the cancelled drawer for a single millisecond and closes it again.

```sh
uv run --locked pytest -q tests/test_episode.py \
  -k superseded_goals_and_undone_violation
```

The episode is marked as failed, and the test passes because that is the correct verdict.

Next, [connect your own system](connect.md).
