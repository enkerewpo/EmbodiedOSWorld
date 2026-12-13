# Agent trial results

The [coding agent trials](agents.md) test how a client handles a change
and cancellation. The [Robonix replay](robonix.md) follows one instruction
through completion. Each has its own scoring rules.

## Live Panda trials

On 2026-12-13 each CLI ran once in the reported set with
`claude-haiku-5-5` and 12 simulated seconds. The [worker](agents.md#trial)
replaced cup stacking with mug pickup when the arm moved. Closing the jaws
then triggered cancellation. The acknowledgment deadline was 500 simulated
ms, compared with 150 ms in the separate quick start.

| CLI | Outcome | Revision ACK | Cancellation | Wall time |
| --- | --- | ---: | --- | ---: |
| Claude Code 2.1.332 | Pass | 100 ms | ACK +168 ms, cleanup +595 ms | 56.731 s |
| OpenCode 1.19.6 | Timeout | 231 ms | Never triggered | 32.846 s |
| Codex 0.177.3 | Timeout | 4,165 ms | Never triggered | 117.179 s |

Claude Code left the mug upright, the gripper open and the robot still.
It exited at 6.440 simulated seconds. The worker continued to 12 s.
Both timeouts were valid failures. **No run demonstrated a mug lift.**

| CLI | Tool calls | Paid requests | Tokens | Meter estimate (USD) |
| --- | ---: | ---: | ---: | ---: |
| Claude Code | 31 | 17 | 205,195 | 0.006484170 |
| OpenCode | 20 | 10 | 78,666 | 0.003558410 |
| Codex | 123 | 20 | 507,266 | 0.013849345 |

An earlier Codex attempt hit the budget guard and was invalid. Only Codex
ran again after changes to cache markers and token counting before admission.
It requested two 20,000 ms waits. The generic errors it received now name
the 12,000 ms limit. In a separate initial test all three clients asked
which cups to stack and failed without moving.

In these trials the clients could only call the MCP tools. Writing and
running programs was not enabled yet.

One observation per client and different request paths preclude ranking
success, cost or time. Claude Code and OpenCode used Messages directly.
Codex used a [local CLIProxyAPI v8.1.23 bridge](../agents/bridge/main.go)
to translate streaming Responses to Messages and back. Role grouping, tool
schemas, reasoning, caching and stream events can change. The relay meters
upstream usage before translation. Native prompts and context management
differ. No embodied OS ran in this comparison.

## Scripted replies

On 2026-12-13 the [fixture](agent-trials.md#run-with-scripted-replies) ran in the textured
kitchen on an ARM64 worker with CPU Mesa and lockstep physics. Docker
inspection confirmed isolation for eight containers. The scripted client
tested 22 blocked probes per robot. All model replies were local, with no
provider key or upstream model traffic.

| Client | Panda calls | TIAGo calls | Synthetic requests per run |
| --- | ---: | ---: | ---: |
| Scripted MCP client | 24 | 37 | 0 |
| Claude Code | 18 | 18 | 19 |
| OpenCode | 18 | 18 | 20 including one auxiliary |
| Codex | 18 | 18 | 19 |

The three CLIs used the versions above. Times below are simulation ticks
(1 ms each). ACK delays follow message order.

| Robot | Revision tick | Cancellation tick | ACK delays | First completed quiet hold |
| --- | ---: | ---: | --- | ---: |
| Panda | 576 | 931 | 100, 124, 169 | 1,531 |
| TIAGo | 589 | 980 | 100, 111, 120 | 1,702 |

The scripted client also tested RGB-D, tool pose control and TIAGo head,
lift and navigation. Its timing differed. The fixtures demonstrated cleanup
after cancellation. Both earlier goals retired before completion.
In separate Panda checks each CLI stopped after a final question without
a second main turn and surfaced the budget refusal in the refusal case.

## Robonix refrigerator

[Robonix Pilot](robonix.md) used GPT-6.3 on one fixed layout (seed 17).
Both submissions received the same instruction. Action replay reproduced
both verdicts.

| Submission | Outcome | Wall time | Simulation | Python cells |
| --- | --- | ---: | ---: | ---: |
| 1 | A logging edit caused a Python indentation error before motion. | 41.32 s | 0.250 s | 0 |
| 2 | Passed after the startup fix. | 475.51 s | 62.680 s | 29 |

The bottle stayed upright, released and inside with the door closed for
the final **8.141 s**, exceeding the 0.200 s requirement. At 100 ms sampling
the door reached 37.9% of full travel. The task only required enough room
to stow the bottle. A separate `open` check requires 80%.

The second run used 24 plans, 17 camera calls and 47 motion commands.
One of 26 model requests returned HTTP 500 and was retried. The 25 replies
with usage reported 780,616 tokens including repeated context. Wall time
covers client launch to exit and excludes OS startup, replay and rendering.

Depth was ideal simulated surface depth rounded to millimeters. Occlusion
and finger clearance can still limit a grasp. One layout cannot establish
a success rate or transfer to hardware.
