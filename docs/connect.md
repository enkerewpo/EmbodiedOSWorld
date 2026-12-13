# Connect a system

Run your system as a client of the simulator. A worker hosts one robot and accepts one bidirectional gRPC stream per episode.

## Run a pair

Run [the first episode](first-episode.md) once for assets. In **terminal A**, start a worker with a fresh output directory. On Ubuntu, keep the [OSMesa library path](setup.md) if installed locally.

```sh
export EOW_RENDERER=classic
if [ "$(uname)" = Linux ]; then
  export MUJOCO_GL=osmesa
fi
uv run python -m embodiedosworld.server \
  episodes/changes.json out/my-first-run
```

Wait for `Listening`. In **terminal B**, run the [example adapter](../examples/minimal_os/client.py) from the same checkout.

```sh
uv run examples/minimal_os/client.py \
  localhost:50051
```

Read `out/my-first-run/result.json` after the worker exits. Expect a pass. If the port is busy, add `--port 0` to the worker and use the printed endpoint.

For a negative control, restart the worker with a different output directory and run `uv run scripts/client.py --noop` on the default port. This client acknowledges requests but never moves. Expect a valid failure.

## Replace the adapter

1. Give the client the [schema](../src/embodiedosworld/world.proto) and worker address. Keep scene state, task files, SDK and [evidence](recording.md) on the worker.
2. Map the [robot profile](robots.md) to your device drivers. Follow the [gRPC exchange](interface.md) for every packet.
3. Acknowledge events immediately. Run inference separately so the reader stays responsive. Cancel obsolete jobs, discard stale replies and replace outstanding motion when necessary.

The example knows the cup location and reads the tool orientation. It cancels two simulated planning jobs. The drawer starts closed. Try the [cleanup control](known-answers.md) to test closure after opening.

The worker uses plaintext loopback for trusted local processes. Isolate untrusted clients from the worker filesystem and restrict network access with authenticated transport. See the [agent guide](agents.md) for a container example.
