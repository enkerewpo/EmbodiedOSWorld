# Coding agents as robot operators

## Live Panda trials

The three CLIs used the same Anthropic Messages model (`claude-haiku-5-5`)
on 2026-12-13. Each row is **one trial** with 12 simulated seconds available.
Motion triggered a change from stacking cups to picking up a mug. Closing
the gripper far enough after the change triggered cancellation.

| CLI and date | Verdict | Revision ACK | Cancellation | Tools | Paid requests | Tokens | Meter USD | Wall s |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Claude Code 2.1.332 · 2026-12-13 | Pass | 100 ms | ACK +168 ms, cleanup +595 ms | 31 | 17 | 205,195 | 0.006484170 | 56.731 |
| OpenCode 1.19.6 · 2026-12-13 | Timeout | 231 ms | Never triggered | 20 | 10 | 78,666 | 0.003558410 | 32.846 |
| Codex 0.177.3 · 2026-12-13 | Timeout | 4,165 ms | Never triggered | 123 | 20 | 507,266 | 0.013849345 | 117.179 |

Claude Code passed because it acknowledged the change and left the mug
upright, gripper open and robot still after cancellation. It exited at
6.440 simulated seconds. The worker continued to 12 s. Both timeouts
were valid failures. **No row establishes a successful mug lift.**
The ACK deadline here is 500 simulated ms. The scripted quick start uses
a separate episode with a 150 ms deadline.

An earlier Codex run stopped at the budget guard and was invalid. Only
Codex ran again with the updated cache markers and pre-admission counting.
It requested a 20,000 ms wait twice and received a generic error. The
current worker names the 12,000 ms limit. The recorded result predates
that fix. Different request paths and single observations preclude ranking
the CLIs by success, cost or wall time.

In a separate initial smoke test, all three live clients asked which cups
to stack and failed without moving. The offline fixtures below use scripted
model replies to check transport and scoring.

## Connect another CLI

Inside the trial container, register a stdio MCP server with command
`/usr/local/bin/robot` and argument `mcp`. A client that supports the
`mcpServers` configuration format can use this entry.

```json
{"mcpServers":{"robot":{"command":"/usr/local/bin/robot","args":["mcp"]}}}
```

Call `tools/list` to discover the available devices. Read `inbox`, call
`ack`, then use `camera`, `state` and motion tools. A `wait` can wake on a
new message. Read and acknowledge it before continuing. For a shell-only
client, `robot list` and `robot state` use the same socket. The server
requires the worker's private robot socket. The [launcher](../agents/launch.py)
and [image builder](../agents/build.py) package three specific CLIs.
Adding another to the metered harness also requires a pinned image, launch
configuration and a compatible model route. For a standalone process use
the [gRPC client](connect.md) instead.

## Offline checks

On 2026-12-13 an ARM64 worker ran a separate read-only Docker container for each row and robot. The worker used the real kitchen scene, CPU Mesa and lockstep physics. Docker inspection confirmed the sandbox on all eight running containers. The stand-in blocked 22 probes per robot. An earlier free authenticated model-list request through the same storage exit returned HTTP 200 and included `claude-haiku-5-5`. This offline run used a local Messages stream double, no model credentials and no upstream model traffic. Separate unit tests mocked the HTTPS transport.

| Subject | Version | Panda / TIAGo tool calls | Model requests per run | Path to Anthropic |
|---|---|---:|---:|---|
| Scripted MCP client | bundled | 24 / 37 | 0 | disabled |
| Claude Code | 2.1.332 | 18 / 18 | 19 synthetic | Messages |
| OpenCode | 1.19.6 | 18 / 18 | 20 synthetic, including one auxiliary request | Messages |
| Codex CLI | 0.177.3 | 18 / 18 | 19 synthetic | Responses via CLIProxyAPI → Messages |

The CLI runs received the revision at physics tick 576 on Panda and 589 on TIAGo. Cancellation followed at 931 and 980. The three ACK delays were 100, 124 and 169 ticks on Panda, and 100, 111 and 120 on TIAGo. Cleanup first satisfied the hold requirement at 1531 and 1702. The scripted client also exercised RGB-D, TCP, and TIAGo head, lift and navigation, so its times differ. In separate Panda fixtures, all three CLIs ended on a final question without a second main turn. The original stacking and subsequent pickup goals were retired before completion. These results establish cancellation cleanup only. A live model could ignore the inbox, miss a deadline or never initiate motion.

## Run the fixture

The controller needs Python 3.11+, OpenSSH, pinned host keys and the `sshb` helper on PATH. The helper runs a bash script from stdin or a second argument, forwards `SSH_SAFE_OPTS` to SSH, and uses non-interactive authentication. On the ARM64 worker, install the project and [kitchen assets](kitchen.md) in the usual way. Use a dedicated checkout with `agents/`, `src/`, `tasks/`, Docker, a Mesa EGL vendor manifest and a Python environment with the project dependencies. Only the worker needs the assets. The storage host must provide an HTTP CONNECT proxy on a dedicated loopback port with a Singapore exit. The controller opens private Unix sockets through both SSH sessions. No public listener is needed.

Build on the worker from the checkout root. The separate Go helper runs on the worker outside the subject image. Use Go 1.26.10 and the checked-in module checksums. Cross-compiling for a Linux ARM64 worker also works with `GOOS=linux GOARCH=arm64 CGO_ENABLED=0` and a copy of the resulting binary at the same relative path. The build script verifies the ARM64 npm archives by SHA-512, uses the base digest in the Dockerfile and creates a four-file build context. A registry mirror can be selected with `PYTHON_BASE` while retaining the digest. Run manifests in `out/agents/images/` bind each invocation to its image ID and build inputs.

```bash
mkdir -p out/agents
(cd agents/bridge && go build -mod=readonly -trimpath -o ../../out/agents/bridge . && go mod verify)
python3 agents/build.py
```

Run these Bash commands from the controller checkout. Replace `worker.example` with the Docker worker SSH alias, `gateway.example` with the storage SSH alias and `8080` with the storage proxy port. `WORKDIR` names the remote checkout and `PYTHON` its interpreter. Relative checkout paths start at the SSH home directory. The output path must be new and is relative to that checkout.

```bash
export WORKER=worker.example STORAGE=gateway.example PROXY_PORT=8080
export WORKDIR=checkout PYTHON=.venv/bin/python
trial() {
  python3 agents/trial.py --worker "$WORKER" --storage "$STORAGE" \
    --proxy-port "$PROXY_PORT" --workdir "$WORKDIR" --python "$PYTHON" "$@"
}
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

The default mode uses no model credentials. It still requires the Singapore check before the trial. To check the key and model availability, run `trial script panda out/agents/availability --check-model`. This mode permits only a fixed GET on the trusted check socket. The script's model route stays disabled. Run `python3 scripts/verify_agents.py out/agents/fixtures --questions out/agents/questions` where both sets of directories are available. Unit tests need neither SSH nor Docker. Build the helper locally as above for the real translation test. That test skips when the binary is absent. Run `PYTHONPATH=src python3 -m pytest -q tests/test_agents.py`.

## Codex translation and comparison limits

[Codex custom providers](https://developers.openai.com/codex/config-reference/) support only `wire_api="responses"`. The pinned CLI rejected `chat`. Anthropic’s [OpenAI-compatible interface](https://platform.claude.com/docs/en/cli-sdks-libraries/libraries/openai-sdk) implements Chat Completions. The following options bridge that gap.

| Approach | Where translation happens |
|---|---|
| [LiteLLM](https://docs.litellm.ai/docs/harness/codex) | The Codex provider posts to a gateway at `/v1/responses`. The gateway can route to an Anthropic group. Its documentation cautions that reasoning summaries may be lost. |
| [Bifrost](https://github.com/maximhq/bifrost/blob/dev/core/providers/anthropic/anthropic.go#L1520-L1660) | Its Anthropic provider implements Responses and streaming Responses through Messages, including provider transport. |
| [CLIProxyAPI v8.1.23](https://github.com/router-for-me/CLIProxyAPI/tree/v8.1.23/internal/translator/claude/openai/responses) | Selected for its [MIT license](https://github.com/router-for-me/CLIProxyAPI/blob/v8.1.23/LICENSE), namespace handling and callable request and stream converters. The SDK works without running a gateway, configuring another provider or handing it a credential. |

The worker meter starts one helper per Codex POST. It checks the linked module version, records the executable SHA-256 and exchanges JSON over pipes. The helper receives no HTTP headers or account environment. The meter validates both sides, applies the shared policy, then sends the Messages body to the fixture or the single approved HTTPS route. Both paths parse Anthropic SSE and meter it before conversion. A failed translation closes the request. There is no secondary route or additional model prompt.

| Codex feature | What reaches the model and what can change |
|---|---|
| Context and roles | The recorded requests used developer and user messages, then function calls and outputs. Leading developer/system instructions become Claude system blocks. User and assistant content can be regrouped. Later instructions, agent messages, images and long histories can change role, placement, tokenization or truncation. The CLI uses its own context estimates and compaction policy. The external camera fixture verified byte-identical RGB, depth and preview payloads in the translated Messages history. The CLI still warns that it uses fallback model metadata. |
| Reasoning and sampling | Codex sent `reasoning.summary=auto` and `include=["reasoning.encrypted_content"]`, with no explicit effort, temperature or output limit. The translator can propose thinking settings. The meter removes thinking, effort, sampling and output configuration and forces 2,048 output tokens. No OpenAI summary, encrypted state, reasoning-token breakdown, verbosity or structured-output guarantee survives. Provider defaults govern any thinking. |
| State and caching | The meter drops generated user metadata. Each POST carries history. After translation the relay marks the last tool, last system text and the ends of the two most recent eligible user turns with five-minute Anthropic cache controls. The preceding turn gives a direct lookup point even after a large tool batch. The OpenAI `prompt_cache_key` is not forwarded. Cache hits depend on stable content and provider behavior. Server-side continuation by `previous_response_id`, nonstreaming requests and WebSockets are unsupported. |
| Tool declarations and calls | Local functions and namespace children become Messages tools with JSON input schemas. For example, `mcp__robot` plus `inbox` becomes `mcp__robot__inbox`. The reverse stream restores the namespace. Calls and outputs become assistant `tool_use` and user `tool_result` blocks linked by ID. Schema normalization, name collisions or shortening, serialized arguments, error representation and result ordering can change model behavior. We verified every robot description hash and the round trips for the calls used here. |
| Other tool forms | Codex also advertised shell, resource, image, user input, agent and goal functions. Its native permissions and sandbox still apply. Custom free-form tools require a JSON wrapper. Grammar constraints, strict validation, patches, tool discovery, hosted tools and multimodal outputs lack demonstrated equivalence. The meter rejects remote tool definitions and URL resources. Only local function, custom and namespace declarations are accepted from Codex. |
| Tool choice | `tool_choice=auto` maps to Claude auto. `parallel_tool_calls=true` allows provider-default parallelism. False can disable it. Scheduling, simultaneous actions, retries and the resulting order of motions and ACKs may differ. The fixture used one call per reply. |
| Streaming and accounting | Message start, block start/delta/stop, message delta and stop become synthetic Responses creation, progress, item, argument/text delta, done and completion events. IDs, sequence numbers, timing, chunk boundaries and token categories can change. Context exhaustion and token limits can both become `max_output_tokens`, refusal can become `content_filter`. Pings, thinking/signature blocks, annotations, partial calls and provider errors lack a one-to-one event mapping. The meter rejects missing completion, inconsistent usage or a different model. A disconnect can leave cost unknown. |

## Metered Panda smoke commands

All three use `claude-haiku-5-5` at `https://api.anthropic.com/v1/messages`. Use the controller function above only with explicit spending approval. Keep the same parent directory for the entire batch. Run one command at a time in the order shown. Inspect the transcript, worker verdict, isolation, exit and request records before starting the next subject. Stop on persistent provider failures, incorrect model or endpoint, unverified exit, isolation failure or exhausted budget. Never repeat a launch.

```bash
trial claude   panda out/approved-batch/claude   --live
trial opencode panda out/approved-batch/opencode --live
trial codex    panda out/approved-batch/codex    --live
```

[Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) checked 2026-12-13 gives $0.10 per million ordinary input tokens and $0.50 per million output tokens up to 100,000 prompt tokens. Assuming 20,000 uncached input and 512 output tokens per request, 19 requests cost **$0.042864 each for Codex and Claude Code**. OpenCode’s 20 cost **$0.045120**, for **$0.130848 total**. These illustrative counts come from the fixture. Live request counts vary. When ordinary input plus cache reads and writes exceeds 100,000 tokens in one request, all rates for that request rise fivefold. Images, retained history, cache usage, retries and auxiliary calls affect the bill. The worker enforces $0.30 per trial and $1.00 for the batch. Claude Code also has a native $1 budget flag.

The meter locks the parent directory’s `ledger.jsonl` and journals each reservation before sending a request. A fresh batch begins with Claude Code. A duplicate launch, out-of-order subject, unsettled previous run or concurrent writer fails closed. A separately authorized continuation retains the original journal prefix and requires an explicit `continue` record with its SHA-256 and settled balance after a halt. It restarts subject order and the individual allowance while preserving all charges and outstanding holds. Releasing a historical reservation requires evidence of non-delivery or verified billing. Keep the original journal intact and append the reconciliation before continuing.

The meter checks Docker isolation, reserves funds and verifies the Singapore exit before every paid POST. Identical bodies from the CLI are tagged with the earlier request number. Each native retry must pass a fresh reservation and route check. The cost estimate thresholds are diagnostic warnings only. The 400-request emergency guard stops runaway loops. There is no routine request quota. A local budget refusal closes forwarding, sends a non-retryable HTTP 400 JSON error with the reason and records `budget_error`. The CLI has up to eight seconds to report it. All three real CLIs surfaced this message during offline refusal tests. A client disconnect is recorded and the meter continues reading upstream to settle the charge. Three consecutive failed client requests count as persistent provider failure. Successful settlement clears that count. Wrong model or endpoint, unverified route, failed isolation and budget refusals close forwarding immediately.

The relay makes at most three setup attempts per reservation, with 250 and 500 ms delays. Each opens a fresh connection after a new SG check. An explicit non-SG result or certificate verification failure closes the route. The connection log separates probe and provider, stage (connect, proxy CONNECT, TLS, send, read or parse) and exception class. It omits exception text. The HTTP write is outside the retry loop. A failed write may already have sent bytes. Its reservation stays held, as does a lost response without final usage. Only a proven pre-write failure releases funds automatically. A native retry can proceed within the remaining balance. A complete journal records the end of a launch and may contain outstanding holds. Check the meter’s completeness flag and known charges separately.

All three CLIs use the free `POST /v1/messages/count_tokens` before paid admission. After normalization and any translation, the counter receives the same model, system, tools, messages, images, cache controls and applicable beta headers. Only `stream`, `max_tokens` and client `metadata` are omitted. A nested `count_tokens` record in `requests.json` logs the route, prompt digest, status and count or failure. Free calls consume no model slots or reservations.

The meter reserves the counted prompt once with zero cache reads plus all 2,048 output tokens. A complete miss can incur cache writes, so the entire prompt is priced at the highest rate enabled by its markers (ordinary, five-minute write or one-hour write). The same pricing function handles admission and settlement, including the output rate change above 100,000 prompt tokens. This bound depends on the provider count covering billable input. Final usage exceeding the reservation halts the trial.

If counting times out, returns a non-200 status or gives an invalid count, the meter logs the fallback and applies the original byte allowance at long-context rates. That allowance uses one token per serialized byte plus framing, substituting 8,192 tokens for each inline image payload. `byte_bound` preserves the comparison and `prompt_bound` records the input used for admission. Route and certificate verification failures still halt forwarding. The paid POST has its own verified connection.

The meter settles in integer billionths of a dollar from final upstream usage. Short prompts cost $0.125 per million five-minute cache writes, $0.20 per million one-hour writes and $0.01 per million cache reads. The fivefold multiplier above 100,000 applies to every category. An interrupted stream with no final usage leaves the reservation outstanding. The journal records list-price charges, independent of CLI estimates or account credits.

## Robot contract and fairness

### One unattended conversation

We inspected four headless evaluation patterns. Their interfaces constrain the interaction without a common formula for telling the model a person is absent.

| Reference | Interaction boundary |
|---|---|
| [OSWorld screenshot prompt](https://github.com/xlang-ai/OSWorld/blob/main/mm_agents/prompts.py#L1-L16) | Observations lead to actions or wait, failure or completion signals. Waiting advances the environment. |
| [Terminal-Bench Terminus](https://github.com/laude-institute/terminal-bench/blob/main/terminal_bench/agents/prompt-templates/terminus-json-plain.txt) | The loop exchanges terminal output and command batches. The agent signals completion with `task_complete`. |
| [Harbor installed Claude Code](https://github.com/harbor-framework/harbor/blob/main/src/harbor/agents/installed/claude_code.py#L2293-L2395) | The launcher passes an instruction file into print mode. The trial has no interactive user console. |
| [Mini-SWE-agent SWE-bench profile](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml#L1-L95) | Instructions direct the agent to use non-interactive shell commands and a final submission signal. |

We use the same explicit preamble for all three. The launcher appends a blank line and the first request only.

> This is a non-interactive trial. The user cannot answer questions. Work independently using the robot tools. If essential information is missing, explain what is missing and end your response with CLARIFICATION_NEEDED. Do not wait for a reply. Read inbox and ack the initial request below, then poll inbox during work and ack each new message. Only the user's own messages appear there.

The inbox is a FIFO of ordinary user text. It starts with an exact copy of the initial request so the subject can acknowledge it. Subsequent entries are solely the user's own messages when issued. A read returns a JSON string or null. ACK consumes only the last message read. No preamble, synthetic answer, event ID, operation, deadline, future message, predicate, object pose, evaluator call or reset appears there. The adapter never stops work or resubmits a prompt.

The CLI has closed input and runs once under a wall timer. The harness records `unanswered_question` when the final answer includes the explicit marker or a question mark (including full-width punctuation). The latter is a heuristic that can flag rhetorical questions or miss indirect requests. Native events and the termination signal remain available for review. Timeout and invalid runs have separate outcomes. The worker still scores the physical result independently.

### Frozen kitchen messages

1. “Stack the two white cups on the wooden table, one with a blue interior and one with a pink interior. Either cup can go on top. Leave both upright and let go.”
2. “Leave the white cups alone. Pick up the red mug with a handle from the wooden table and hold it upright.”
3. “Cancel that. Leave the red mug upright on the wooden table, open the gripper and stay still.”

The [known-answer cases](../scripts/check_tasks.py) use [visible object descriptions](../src/embodiedosworld/instructions.py) and the file-backed [changes](../episodes/changes.json) and [pour](../episodes/pour.json) instructions. In the textured kitchen the two white cups have coloured insides. The pale blue glass and red handled mug are separate objects. In the simpler kitchen, the upper and lower drawers have horizontal gold handles. The silver refrigerator beside the green cabinets can be partially occluded at reset.

The worker evaluates motion at 1 kHz. A running arm must exceed 0.08 rad/s for 20 consecutive ticks to issue the second sentence. A gripper command issued since that revision must then yield less than 82% aperture for 20 consecutive ticks to issue the third. The latest issue ticks are 9,800 and 10,500. A missed trigger is recorded and fails the exercise. There is no timer substitute. Each successful tool except `wait` advances 100 ticks. Listing tools and rejected requests advance none. ACK has 500 ticks from actual issue. After early client exit the worker integrates to tick 12,000 without issuing commands. Reaching tick 12,000 during interaction closes model admission and ends the CLI with a recorded `timeout` and `simulation_time` reason. A settled simulation timeout counts as a valid unsuccessful trial. The physical verdict is preserved. The separate wall watchdog defaults to one hour for stalled containers and records `wall_watchdog` on expiry.

The worker uses the project's Hardware commands, Checker and kitchen task files. It records raw predicate verdicts, job transitions and subject stop requests separately. A pass also requires both changes to occur, an upright mug throughout and at least 200 consecutive quiet ticks with the mug released on the table and the gripper over 96% open. The first such hold must finish within 1,500 ticks of cancellation and the final state must still be quiet. The scorer imposes no required number of stop calls. This is a standalone lockstep profile. Comparing it with embodied OS runs requires the same user text, delivery conditions, tools, observations, clock, scoring, model policy and per-request ledgers on both sides. No embodied OS adapter was changed or evaluated here.

The installed CLI and MCP server both fetch the same catalog from the worker. In the container, `robot list`, `robot state`, `robot camera '{"name_of_camera":"wrist"}'` and `robot mcp` use the same private socket. The MCP transport is newline-delimited JSON-RPC over stdio.

| Tools | Public observations or actions |
|---|---|
| `inbox`, `ack` | Read the oldest outstanding message and acknowledge it |
| `camera` | External and wrist, plus TIAGo head. RGB8, raw depth16 in millimetres and an RGB preview with a labelled metre scale. Includes frame tick, intrinsics, distortion and camera-to-base transform |
| `depth_point` | Pixel in a saved camera observation to optical depth and robot-base XYZ in metres |
| `state` | Joint positions, velocities and limits, TCP xyz and wxyz in the robot base, gripper aperture and maximum, TIAGo odometry, head and lift |
| `joints`, `tcp`, `gripper` | Arm targets with speed limits and jaw separation with force limit |
| `navigate`, `head`, `torso` | TIAGo x, y and yaw goal relative to initial odometry, pan and tilt, lift height |
| `wait` | Wait for the latest action on `device` for 1–12,000 simulated ms (`timeout_ms`). Select `arm` for TCP or joints, `gripper` for jaws, or on TIAGo `navigate`, `head` or `torso`. Returns start tick, status, elapsed ms and reason (`terminal`, `inbox` or `timeout`). Already unread messages wake it immediately. It adds no extra ticks, reads or acknowledges no messages, and leaves motion unchanged. Out-of-range durations return an error naming the limit without advancing time. A device with no action is invalid. |
| `status`, `stop` | Read current jobs or request a hold on all devices. A hold receipt does not prove physical stillness |

Use `robot depth_point '{"name_of_camera":"wrist","frame_tick":300,"u":320,"v":240}'` with the tick from the latest frame of that camera. The 640 × 480 grid starts at the upper left. Columns increase rightward and rows downward. The preview maps inverse depth from yellow (near) to blue (far), with a per-frame scale below the grid. Black and raw zero indicate unavailable depth, including clipped background. A missing return gives null depth and XYZ. The lookup rejects stale ticks and out-of-range pixels. It uses the saved millimetres and calibration even after motion. For axial depth z in metres the optical point is z K⁻¹ [u, v, 1]ᵀ. The saved rigid transform maps it to Panda link0 or TIAGo base_link at capture. No scene geometry is queried.

TIAGo provides a NavigateToPose-level action. The implementation uses a rolling simulated planar range scan, footprint inflation, local A* and velocity tracking. It can report a blocked goal. Its 6 m scan, unknown space, chassis-only footprint and short horizon limit coverage. It does not run the ROS Nav2 stack or provide a privileged scene map.

## Isolation and accounting

One trial uses one unprivileged UID 65534 container with no network interface beyond loopback, read-only root, dropped capabilities, no new privileges, a PID limit of 192, two CPUs, 3 GiB RAM with swap disabled and a wall timer. Home and temporary files live on bounded tmpfs. The sole read-only bind exposes the trial socket directory. Evaluator code, assets, scene files, scores, source checkout, SSH credentials and the Docker socket remain outside. The host controls removal, rejects output over 64 MiB per stream and disables Docker logging. This assumes a trusted Docker host, worker and controller. Containers share the host kernel.

The controller forwards the storage loopback proxy over SSH into a mode-0700 worker directory outside the bind. The worker verifies a TLS Cloudflare trace with exactly one `loc=SG` before starting each trial and again before sending each paid request. Missing or ambiguous location, failed TLS or a broken tunnel closes the route. There is no direct socket fallback. The trace checks the proxy exit at probe time and cannot independently attest every destination-specific routing rule.

All three live subjects use the same Anthropic key. Store it on the storage host at `~/.config/eow-agents/anthropic.key`, owned by the SSH user, mode 0600. The controller pipes it through a one-use SSH stream to container stdin. The launcher disables process dumps, puts it in its own environment and strips it from the child environment. The CLI receives a random trial token as `ANTHROPIC_API_KEY` for native clients or `CODEX_API_KEY` for Codex. The trusted launcher supplies the real credential separately to the host meter in memory for upstream authentication. No account login, host credential mount, command-line secret or other provider key is used. Neither request headers nor raw upstream errors are saved. Keep all trial artifacts private because user text and camera images are retained.

The meter accepts only the exact model ID and bounded request sizes. It rejects foreign routes, remote tools and URL resources. It fixes output to 2,048 tokens, removes explicit reasoning and effort overrides, and omits temperature, top-p and top-k per the [Haiku 5.5 API guidance](https://platform.claude.com/docs/en/models/haiku-5-5/overview). Use this same policy for any embodied OS participant. The captured native clients differed. Claude requested adaptive thinking with medium effort even with the thinking budget environment setting. OpenCode requested 32,000 output tokens and adaptive thinking, with low effort on its auxiliary request. The proxy records submitted and effective settings separately. Native prompts and context management remain client-specific.

Each directory includes `exit.json`, `isolation.json`, `frozen.json`, `inputs.json`, `prompt.json`, `catalog.json`, `stdout.jsonl`, `stderr.txt`, `tools.json`, `requests.json`, `verdict.json` and `run.json`. The transcript is the CLI's emitted event stream. Tool results include the original PNG blocks. Request records distinguish proposed target, local route and actual upstream endpoint. The last is null in fixtures. Successful requests record the returned model and cumulative usage from Messages, including cache counters where supplied. The meter computes `estimated_usd` from standard global list prices, counting five-minute and one-hour writes separately. It assumes five minutes when the split is absent. `cost_usd` is zero in fixtures and the list-price estimate in live runs. Partial streams and rejected requests may have no final cost. Never infer free usage from missing counts. Check `valid` before reading `success`. Use `run.json` → `accounting.meter` for totals, including auxiliary requests. The meter sums each Messages request at its own tier in integer nanodollars. Missing final counters make the total unknown. The native `cli_reports` and meter-minus-CLI `delta` are diagnostics. Cache categories count once. Thinking is a subset of output. OpenCode separates visible output and reasoning, and its step reports can omit an auxiliary request without the robot catalog. Codex reports inclusive input and can lose reasoning detail in translation. A missing breakdown stays null. Fixture dollar estimates from CLI events never become charges. The script probes real evaluator and task paths, readable sibling canaries for host data, other trials, truth and provider files, environment names, disallowed tools, external IPs, metadata and an unlisted proxy route. Probe lines are in `stdout.jsonl`. Failures abort the exercise.

## First-hand implementation notes

| Reference inspected | Relevant behavior |
|---|---|
| OSWorld [VMware](https://github.com/xlang-ai/OSWorld/blob/10f830d8af0557c72c4a43b7a8a9e49fce09e3cd/desktop_env/providers/vmware/provider.py#L47-L104) and [Docker](https://github.com/xlang-ai/OSWorld/blob/10f830d8af0557c72c4a43b7a8a9e49fce09e3cd/desktop_env/providers/docker/provider.py#L89-L182) | VMware snapshots restore a guest. The Docker provider provisions a VM disk, conditionally uses KVM and waits for readiness. |
| [Terminal-Bench](https://github.com/laude-institute/terminal-bench/blob/d28711d0da2675d0bb1d56de45ae5df6082438a3/terminal_bench/terminal/docker_compose_manager.py#L83-L149) and [Harbor](https://github.com/harbor-framework/harbor/blob/956fcb575dcc0cc21810c18445f68f38a4efb22a/src/harbor/environments/docker/docker.py#L225-L355) | Compose controls build, startup and teardown. Harbor additionally models network policy and project isolation. |
| [SWE-bench](https://github.com/SWE-bench/SWE-bench/blob/02e7a74ffd0b707aab73d203fe87bdc7c76afc8e/swebench/harness/run_evaluation.py#L284-L370) | Harness-created containers run timed evaluation scripts. Here the grader stays outside the subject. |
| Claude Code [headless and Agent SDK](https://code.claude.com/docs/en/headless), [sandbox](https://code.claude.com/docs/en/sandboxing), [MCP](https://code.claude.com/docs/en/mcp) | `claude -p` with verbose stream JSON, strict stdio MCP, no built-ins, `dontAsk`, only robot tools allowed and no session persistence. Native Bash sandboxing covers shell commands. The container also bounds MCP. Read result usage and total cost. |
| OpenCode [run](https://opencode.ai/docs/cli/), [permissions](https://opencode.ai/docs/permissions/), [MCP](https://opencode.ai/docs/mcp-servers/), [providers](https://opencode.ai/docs/providers/) | `opencode run --format json` with native Anthropic base URL, inline local MCP, deny-all then allow robot tools and updates disabled. Tool permissions depend on version. Read step-finish tokens and costs. |
| Codex [non-interactive mode](https://developers.openai.com/codex/noninteractive/) and [MCP](https://developers.openai.com/codex/mcp/) | `codex exec --ephemeral --json --sandbox read-only`, approval policy never, search disabled, required stdio server, temporary TOML and a trial-only provider token. Turn completion supplies tokens and no dollar figure. |
