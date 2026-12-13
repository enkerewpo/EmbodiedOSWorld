# First episode

Run a scripted Panda arm in a kitchen. The [episode](../episodes/changes.json) tests a cup lift, a change of plan and a missing camera frame.

```sh
./quickstart
```

After [installation](setup.md), each run uses a free port and a new directory under `out/`. A successful run prints these lines.

```text
VALID — PASS
Max lag 0.00 ms (lockstep)
Missed targets none
First violated rule — none
Goal A@2 PASS
```

## Follow the instructions

| Time | What happens |
| --- | --- |
| 0 ms | Task A asks Panda to place the mug beside the bowl. |
| 50 ms | Task B asks it to open the upper drawer. |
| 100 ms | A second revision of A replaces the mug request with a cup lift. |
| 500 ms | The wrist image is missing. The next sample at 1,000 ms is valid. |
| 600 ms | The user cancels B. The drawer stays closed. |

The [adapter](../examples/minimal_os/client.py) cancels pending plans and runs a fixed lift. Only **A@2** remains active. Panda must keep the upright cup grasped at least 6 cm above the table for the final 200 samples. A spill at any tick fails the episode.

## Check the verdict

Watch `observer.mp4` and open `result.json` in the printed trial directory. The [recording](recording.md) includes event and command logs. Find adapter errors in the parent directory's `client.log`.

Test a failure that video can miss.

```sh
uv run --locked pytest -q tests/test_episode.py::test_superseded_goals_and_undone_violation
```

The test opens the drawer at tick 601 and closes it at 602. It passes only if the checker remembers the violation. Next, [connect your own system](connect.md).
