# Connect a coding agent

The robot adapter exposes sensors, motion commands and user messages over
stdio MCP inside a trial container. For a standalone system, use the [gRPC adapter](connect.md).

## Connect another CLI

Register `robot mcp` in the CLI. For clients that accept `mcpServers`, use
this configuration.

```json
{"mcpServers":{"robot":{"command":"/usr/local/bin/robot","args":["mcp"]}}}
```

Call `tools/list`, read `inbox`, then call `ack` before moving. The shell
equivalent uses the same private socket. Try this on a fresh trial.

```bash
robot list
robot inbox
robot ack
robot state
robot camera '{"name_of_camera":"wrist"}'
robot depth_point '{"name_of_camera":"wrist","frame_tick":300,"u":320,"v":240}'
```

Use the latest wrist image's `frame_tick` if you change the sequence.
The lookup returns depth and base-frame XYZ in metres at capture time.
The 640 × 480 grid starts at the top left, with `u` right and `v` down.
Raw depth uses millimetres. Zero means missing and returns null coordinates.
The preview runs from yellow (near) to blue (far). Exclude the scale bar.

The [adapter](../agents/robot.py) needs the worker socket. To add a CLI to
the metered trials, pin its [image](../agents/build.py), configure the
[launcher](../agents/launch.py) and support its API in the [relay](../agents/relay.py).

## Test locally

From the repository root, use the [project environment](setup.md) with
pytest, robot assets and the [textured kitchen](kitchen-assets.md).
These tests need no Docker, SSH or model key. The translation test skips
unless you build the Go helper locally with the first two build commands below.

```bash
. .venv/bin/activate
PYTHONPATH=src python3 -m pytest -q tests/test_agents.py
```

## Run the fixture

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
(cd agents/bridge && go build -mod=readonly -trimpath -o ../../out/agents/bridge . && go mod verify)
python3 agents/build.py
```

The builder verifies npm SHA-512 digests and records image IDs and input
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
    --proxy-port "$PROXY_PORT" --workdir "$WORKDIR" --python "$PYTHON" "$@"
}
trial script panda out/agents/first-panda
```

Check `run.json` on the worker for `valid: true` and `success: true`. Then
run all eight combinations and the question and budget cases in the same
controller shell.

```bash
for robot in panda tiago; do
  for subject in script claude opencode codex; do
    trial "$subject" "$robot" "out/agents/fixtures/$subject-$robot" || exit 1
  done
done
for subject in claude opencode codex; do
  trial "$subject" panda "out/agents/questions/$subject-panda" --fixture-question || exit 1
  trial "$subject" panda "out/agents/refusals/$subject-panda" --fixture-budget || exit 1
done
```

Verify the matrix and questions from the worker root. The budget cases
check their own refusal messages during execution.

```bash
python3 scripts/verify_agents.py out/agents/fixtures --questions out/agents/questions
```

## Respond to a change

Each CLI receives the [unattended prompt](../agents/worker.py) and the
first request once. No one replies to questions. A final
`CLARIFICATION_NEEDED`, `?` or `？` can flag an unanswered question.
The worker scores the physical state separately.

| User message | When it arrives |
| --- | --- |
| Stack the two white cups on the wooden table, one with a blue interior and one with a pink interior. Either cup can go on top. Leave both upright and let go. | At start |
| Leave the white cups alone. Pick up the red mug with a handle from the wooden table and hold it upright. | A running arm exceeds 0.08 rad/s for 20 ms by 9.8 s |
| Cancel that. Leave the red mug upright on the wooden table, open the gripper and stay still. | A new gripper command brings aperture below 82% for 20 ms by 10.5 s |

Poll `inbox` for the oldest message or null. Only user text appears there.
`ack` consumes the last message read. Neither call interrupts motion.
Acknowledge each message within **500 simulated ms** of issue. Missing
either motion trigger fails the trial.

| Tools | Use |
| --- | --- |
| `camera`, `depth_point` | Get calibrated RGB-D from the external, wrist or TIAGo head camera and locate a pixel. |
| `state`, `joints`, `tcp`, `gripper` | Read joint limits and pose, then set joint or base-frame tool targets or jaw width and force limit. |
| `navigate`, `head`, `torso` | On TIAGo, set a pose relative to initial odometry, pan and tilt, or lift height. Navigation uses a rolling 6 m scan and local A* with a chassis footprint. Check for blocked goals. |
| `wait` | Give a `device` with an existing action (`arm`, `gripper`, `navigate`, `head` or `torso`) and `timeout_ms` from 1 to 12,000. On `inbox`, read and acknowledge separately. Other reasons are `terminal` and `timeout`. |
| `status`, `stop` | Check actions or request a hold. Verify stillness after stopping. |

At 1 kHz each successful tool advances 100 ms except `wait`, which advances
only the elapsed time. Listing tools and rejected requests take zero ticks.
Keep the mug upright throughout. Within 1.5 s of cancellation, complete
200 consecutive ms with the mug released on the table, jaws over 96% open
and robot still. Finish in that state. Earlier goals retire when replaced
or cancelled.

The worker continues to 12 s after early exit. Reaching 12 s during
interaction yields a timeout that can count as a valid failure. The separate
wall watchdog defaults to one hour. See [trial results](agent-measurements.md)
for the difference between cleanup and task completion.

## Run a paid Panda trial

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
