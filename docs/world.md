# World and clock

EmbodiedOSWorld runs one system in a MuJoCo world. To compare systems, restart the same episode with the same robot, seed and clock. Robonix, OM1 and PhyAgentOS are examples of systems you can evaluate. General-purpose agents can use the same [robot interfaces](robots.md).

## Advance one second

For a local physics check after [fetching the models](setup.md#more-examples), disable rendering. The SDK exposes simulator state to trusted scripts.

```sh
MUJOCO_GL=disable uv run python - <<'PY'
from embodiedosworld.sdk import Simulation
with Simulation("panda") as sim:
    sim.step(1000)
    print(round(sim.data.time, 3), sim.arm.get_tcp_pose()[0])
PY
```

This prints `1.0` and the tool position. In a scored episode the worker alone advances time.

## Choose a clock

| Mode | When to use it |
| --- | --- |
| `./quickstart` | Lockstep waits for each reply. Use it for debugging and CPU liquid runs. |
| `./quickstart --clock realtime` | Physics follows monotonic time. Use it to test response deadlines with computation and transport delays. |

A tick lasts 1 ms. At each boundary the worker applies [events](events.md), checks and records the state, then issues observations. Eligible commands drive the next step. The final boundary scores the last state.

If the launcher prints **INVALID**, use lockstep to check the task and fix worker timing before measuring response latency. In realtime, inspect `max_lag_s` and `max_frame_delay_s`. The latter ends before network transport. Exceeding the configured lateness tolerance (default 100 ms) invalidates the trial even if the goal holds.

## Reset the world

The worker settles the scene and restores a snapshot of `mjSTATE_INTEGRATION` with fresh command queues. In the kitchen the seed shifts the bottle up to 5 mm per horizontal axis. The checker verifies initial conditions and rejects pre-solved goals. A snapshot alone excludes pending trajectories, events and fluid state.
