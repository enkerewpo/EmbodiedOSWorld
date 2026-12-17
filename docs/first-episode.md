# Your first episode

An episode is one complete test. The robot starts in a known position, instructions arrive at set times, and the result is scored at the end. This one lasts 2.6 simulated seconds.

```sh
eosworld quickstart
```

Two programs start. The **worker** runs the simulator and keeps the score. The **client** plays the part of your system. Here it is a [short script](../examples/minimal_os/client.py) that already knows where the cup is.

While they run, a window shows the robot at work, with its latest instruction and command. Pause with the space bar, or close it with Esc at any time, and the episode goes on. At the end, it stays open for 20 seconds. `--no-window` starts without it.

<Plate photo="window-watch" alt="The window during a test: Panda beside a kitchen, its wrist camera, curves of the gripper and the joints, and the instructions and commands" caption="The window at the end of the first episode" />

## What the robot is told

| Time | Event |
| --- | --- |
| 0 ms | Task A. Put the mug beside the bowl. |
| 50 ms | Task B. Also open the upper drawer. |
| 100 ms | Task A changes. Forget the mug and lift the orange cup instead. |
| 500 ms | The wrist camera stops sending images. It recovers at 1,000 ms. |
| 600 ms | Task B is canceled. The drawer should stay closed. |

The client drops its plans for the mug and the drawer, then lifts the cup. To pass, the cup must be upright, in the gripper and at least 6 cm above the table for the last 200 ms. Spilling at any moment fails the episode.

## What you should see

```text
Result
  met    Task A, as given at 0.10 s
  rules  None was broken

PASSED  The robot met every goal and broke no rule.
```

| Word | Meaning | Exit code |
| --- | --- | --- |
| `PASSED` | The robot met its goals and broke no rule | 0 |
| `FAILED` | The test ran correctly, but the robot did not do what was asked | 1 |
| `INVALID` or `ERROR` | The test itself went wrong. There is no score | 2 |

Above the result, the terminal lists what the robot was told and when. Below it, it lists every file of the run with its content, and commands to try next. Start with `observer.mp4`, the video. [Recordings](recording.md) describes the other files.

`eosworld quickstart --json` prints the same as one JSON object, for programs and agents.

## See a failure that the video misses

The worker checks its rules on every simulation step. The following test opens the canceled drawer for a single millisecond and closes it again.

```sh
uv run --locked pytest -q tests/test_episode.py \
  -k superseded_goals_and_undone_violation
```

The episode is marked as failed, and the test passes because that is the correct verdict.

Next, [connect your own system](connect.md).
