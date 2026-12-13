# Simulated time

Physics advances in steps of one millisecond, called ticks. You choose what happens to the clock while your system is thinking.

| Mode | While your system thinks | Use it to |
| --- | --- | --- |
| Lockstep (default) | The simulation waits for your reply. | Develop, debug and compare answers regardless of computer speed. |
| Realtime | The simulation continues at real speed. | Find out whether your system is fast enough. |

```sh
./quickstart --clock realtime
```

In realtime mode a slow plan has consequences. The cup may have moved, or the deadline may have passed.

## What happens in a tick

1. Scheduled [instructions and faults](events.md) take effect.
2. The worker checks every rule and records the state.
3. Sensor data goes out when it is due.
4. Commands whose time has come are applied, and physics moves forward by one step.

## When a run is INVALID

A realtime run only means something if the simulator itself kept up. If the worker falls more than 100 ms behind, it marks the run `INVALID` instead of blaming your system. Look at `max_lag_s` and `max_frame_delay_s` in `result.json`. A machine that is too slow for realtime can still run lockstep.

## Starting again

Each episode starts from the same settled scene. In the kitchens, the `seed` shifts the bottle by up to 5 mm. To compare two systems, give them the same episode file, robot, seed and clock.

The worker also checks the starting state. It refuses to run a task whose goal is already met.
