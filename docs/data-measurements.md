# SmolVLA training throughput

## Measured scaling

Four computers with one GPU each trained SmolVLA **3.87×** as fast as one. Each ran one BF16 worker on an NVIDIA GB10. All runs used 200 demonstrations, cached vision features and a global batch of 64.

| Hosts | Mean seconds per step |
| ---: | ---: |
| 1 | 1.09025 |
| 2 | 0.54375 |
| 4 | 0.2815 |

The [step times](../scripts/compare/results/timing.json) average four 20-update windows covering updates 21–100. The one- and two-host runs stopped at update 100. Four hosts completed 20,000 updates in [5,917 seconds](../scripts/compare/results/seconds), including startup and checkpoint writes. Cache preparation and evaluation ran separately.

The short-window ratio measures training throughput. It cannot predict uncached runtime or [rollout success](training.md#_4-test-on-new-scenes).
