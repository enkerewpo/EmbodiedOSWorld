# Run agent trials

This page repeats the [coding agent trial](agents.md#trial) with Claude Code, OpenCode and Codex. Start with scripted replies, which cost nothing. Trials with a real model need an API key and spend money.

## Run with scripted replies

The fixture uses scripted replies and no model credentials. It still checks
the proxy exit before each trial. Prepare three roles.

| Role | Requirements |
| --- | --- |
| Controller | Bash, Python 3.11+, OpenSSH, pinned host keys and non-interactive login. Put `sshb` on PATH. It must run Bash from stdin or its second argument and pass `SSH_SAFE_OPTS` to SSH. |
| Worker | Dedicated Linux ARM64 checkout with project dependencies, robot assets, textured kitchen (`scripts/fetch_kitchen.py --real`), Docker and Mesa EGL with `50_mesa.json` and llvmpipe. |
| Storage | Dedicated loopback HTTP CONNECT proxy with a Singapore exit. Both SSH sessions must support Unix socket forwarding. |

Build from the worker checkout root with Go 1.26.10. The helper runs outside
the image. For a cross-build set `GOOS=linux GOARCH=arm64 CGO_ENABLED=0`
and copy the binary to the same relative path on the worker.

```bash
mkdir -p out/agents
cd agents/bridge
go build -mod=readonly -trimpath -o ../../out/agents/bridge .
go mod verify
cd ../..
python3 agents/build.py
```

The builder copies the [robot library](agents.md#write-a-program) into the image, verifies npm SHA-512 digests and records image IDs and input
hashes under `out/agents/images/`. For a registry mirror, set `PYTHON_BASE`
and keep the Dockerfile digest.

On the controller, replace the example SSH aliases and proxy port. Set
`WORKDIR` relative to the worker's home or use an absolute path. `PYTHON`
and each **new** output directory are relative to that checkout. Start with
the scripted Panda client.

```bash
export WORKER=worker.example STORAGE=gateway.example PROXY_PORT=8080
export WORKDIR=checkout PYTHON=.venv/bin/python
trial() {
  python3 agents/trial.py --worker "$WORKER" --storage "$STORAGE" \
    --proxy-port "$PROXY_PORT" --workdir "$WORKDIR" --python "$PYTHON" \
      "$@"
}
trial script panda out/agents/first-panda
```

Check `run.json` on the worker for `valid: true` and `success: true`. Then
run all eight combinations and the question and budget cases in the same
controller shell.

```bash
for robot in panda tiago; do
  for subject in script claude opencode codex; do
    trial "$subject" "$robot" "out/agents/fixtures/$subject-$robot" || \
      exit 1
  done
done
for subject in claude opencode codex; do
  trial "$subject" panda "out/agents/questions/$subject-panda" \
    --fixture-question || exit 1
  trial "$subject" panda "out/agents/refusals/$subject-panda" \
    --fixture-budget || exit 1
done
```

Verify the matrix and questions from the worker root. The budget cases
check their own refusal messages during execution.

```bash
python3 scripts/verify_agents.py out/agents/fixtures \
  --questions out/agents/questions
```

## How time is counted

At 1 kHz each successful tool advances 100 ms except `wait`, which advances
only the elapsed time. Listing tools and rejected requests take zero ticks.
Keep the mug upright throughout. Within 1.5 s of cancellation, complete
200 consecutive ms with the mug released on the table, jaws over 96% open
and robot still. Finish in that state. Earlier goals retire when replaced
or canceled.

The worker continues to 12 s after early exit. Reaching 12 s during
interaction yields a timeout that can count as a valid failure. The separate
wall watchdog defaults to one hour. See [trial results](agent-measurements.md)
for the difference between cleanup and task completion.

## Run with a real model

Use only with spending approval. Store the Anthropic key on storage in
`~/.config/eow-agents/anthropic.key`, a regular file owned by the SSH user
with mode 0600. The launcher receives it once over SSH and passes it to
the meter. The CLI gets a temporary token. To check availability without
a paid inference, run `trial script panda out/agents/availability --check-model`
on the controller. This authorizes only `GET /v1/models`.

Run **one line at a time**, in order, with the same batch directory.
Inspect each run before proceeding. Stop on an unverified exit, isolation
failure, wrong endpoint or model, persistent provider errors or budget refusal.

```bash
trial claude   panda out/approved-batch/claude   --live
trial opencode panda out/approved-batch/opencode --live
trial codex    panda out/approved-batch/codex    --live
```

The [meter](../agents/budget.py) enforces USD 0.30 per trial, USD 1.00
per batch and a 400-request emergency limit. Keep the locked, append-only
`ledger.jsonl`. Duplicate or concurrent launches fail. After a halt,
reconcile charges and holds before a separately authorized continuation.
Never retry a launch or discard the journal to reset a limit.

- The worker checks isolation and the Singapore proxy exit before forwarding
  paid requests to Anthropic Messages for `claude-haiku-5-5`. The exit probe
  covers only its own route and time. The relay rejects remote tools and
  URL resources and removes sampling and reasoning overrides.
- The meter counts the normalized prompt and reserves a full cache miss
  plus 2,048 output tokens. Above 100,000 prompt tokens its rates rise
  fivefold. Failed counts use a byte estimate at long-context rates.
  Each CLI retry needs a new reservation. Only proven pre-write failures
  release funds automatically. Missing final usage leaves a hold.
- Inspect `exit.json`, `isolation.json`, `stdout.jsonl`, `tools.json`,
  `requests.json` and `verdict.json`. Check `run.json` for `valid` before
  `success`. Use `accounting.meter` for list-price totals including auxiliary
  requests. Missing costs are unknown. Fixtures charge zero.

Keep artifacts private. They include instructions and camera images.
Each read-only container runs as UID 65534 with loopback only, a read-only
socket mount, bounded temporary storage, two CPUs, 3 GiB RAM and 192 PIDs.
The worker keeps assets, scoring and source outside. Isolation relies on
the trusted host and shared kernel.

## Add another agent

Pin its [container image](../agents/build.py), configure the [launcher](../agents/launch.py) and support its API in the [relay](../agents/relay.py). The [robot adapter](../agents/robot.py) needs access to the worker's socket.
