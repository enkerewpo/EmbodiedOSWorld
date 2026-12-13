# Scene measurements

Lockstep rates cover a scored episode. Frame times cover one RGB draw.
Tables without another note are from one 20-core Arm Linux computer (NVIDIA GB10).
Expect other numbers on your x86 Linux or macOS machine.

## Lockstep

[Five successful runs per cell](../scripts/compare/results/scenes-lockstep.csv)
used MuJoCo 4.1.0 and 2,600 ticks of the eight-bead changes episode.
The initial cup position depends on the robot. Values are median ticks/s.

| Scene | Robot | Earlier build | Serial (default) | Video overlap |
| --- | --- | ---: | ---: | ---: |
| Apartment | Panda | 408 | 895 | 1,231 |
| Apartment | TIAGo | 437 | 944 | 1,315 |
| Patio | Panda | 504 | 845 | 1,136 |
| Patio | TIAGo | 535 | 872 | 1,231 |
| Connected | Panda | 382 | 737 | 976 |
| Connected | TIAGo | 405 | 764 | 1,026 |
| Modeled kitchen | Panda | 506 | 510 | 646 |
| Modeled kitchen | TIAGo | 510 | 517 | 667 |

The [CPU interval](#speed-beside-other-simulators) includes gRPC, device
exchange, classic RGB-D, physics, checking and video writes. It excludes
setup and final encoder flush. Each OSMesa context uses one thread.
`--pipeline-video` overlaps one observer frame in a second context and
drains it before scoring. Commands, traces, sensor hashes and videos
matched serial runs. Up to three trials ran concurrently. Connected TIAGo
ranged from 994 to 1,047 ticks/s with overlap. A median cannot guarantee
deadlines.

[Scene checks](scenes.md) separately tested one start per layout on macOS
and Linux aarch64. All references passed and negative cases failed as
expected. [Tests](../tests/test_environments.py) also cover joints and passage.

## Filament frame time

[Draws](../scripts/compare/results/scenes.csv) used TIAGo at tick 250,
a baked fast observer and 1280 × 720 RGB with synchronous readback.
Each scene pools three runs of 40 draws after five warmups per run.
Timing excludes setup, baking, stepping, depth and encoding.

| Scene | Mean, ms | p95, ms |
| --- | ---: | ---: |
| Apartment | 6.74 | 9.44 |
| Patio | 6.18 | 8.41 |
| Connected | 6.99 | 9.83 |

## Modeled kitchen

For the [room](media/modeled-kitchen.jpg), the same protocol gave
[5.54 ms mean and 7.08 ms p95](../scripts/compare/results/paired.csv)
(`optimized`). A [separate run](../scripts/compare/results/busy.json)
averaged 11.28 ms across 40 draws.

Single TIAGo views at tick 250 used software Vulkan for Filament and
96 samples, seed 23 and Open Image Denoise for Cycles. Only the room
was timed above. The table gives CLIP-IQA scores.

| Camera | Filament quality | Filament fast | Offline Cycles |
| --- | ---: | ---: | ---: |
| Room · 1280 × 720 | 0.0414 | 0.0437 | 0.0399 |
| Head · 640 × 480 | 0.2307 | 0.2263 | 0.3274 |

CLIP-IQA uses ViT-B/32 on a 224-pixel centre crop. Scores give the softmax
probability of “Natural photo.” against “Synthetic photo.” using cosine
similarities × 100. The room crop misses much of the window. Scores vary
with framing and wording and cannot assess depth or grasping.

## Textured kitchen

Across six robots, 1280 × 720 room RGB averaged 15.96–21.20 ms in quality
and 7.79–8.64 ms in fast. At 640 × 480, quality external/wrist means were
12.05/9.67 ms for Panda and 12.63/9.90 ms for TIAGo. Each mean covers
40 synchronous draws after five warmups, excluding setup, baking and encoding.

TIAGo baking including preparation took 29 s on Apple silicon CPU
(Blender 4.2.0, headless wrapper) and 148 s on GB10 CUDA (Blender 4.0.2,
adjusted launch bounds, initial kernel compilation). Five subsequent
layouts took 6.5–6.8 s each.

## Compact kitchen

On shared arm64 with Python 3.12.13 and MuJoCo 4.1.0, all six robots
advanced 500 dry 1 ms steps at home without warnings or rendering.
Single runs took 0.235–1.590 s to build and 0.193–0.482 s to step.
A separate 14 N grasp and 100 mm lift held for 200 steps raised
the cup 99.78–99.91 mm. Applying 9 N directly to a drawer for 0.4 s
moved it and a block about 88 mm. Handle manipulation remains untested
in these checks.

## Demonstrations

[Recorded pours](showcase.md) used 5,000 CPU samples, 80 mL and software Vulkan.
Panda delivered 80 mL. TIAGo delivered 79.984 mL and spilled 0.016 mL.

## Reproduce

For lockstep, use [Linux OSMesa](setup.md#more-examples) and fetch the
[kitchen assets](kitchen-assets.md).

```sh
scene=connected
uv run python -m scripts.compare.measure lockstep "out/$scene.json" \
  --scene "$scene" --robot tiago
uv run python -m scripts.compare.measure lockstep \
  "out/$scene-overlap.json" --scene "$scene" --robot tiago \
  --pipeline-video
uv run python -m scripts.compare.measure lockstep out/modeled.json \
  --kitchen modeled --robot tiago
```

For Filament, [bake each scene](scenes.md) and the
[modeled kitchen](modeled-kitchen.md#render) first. Use a fresh directory
per run. Set `GPU_UUID` from `nvidia-smi -L` on a single-GPU machine.

```sh
. .venv/bin/activate
scene=connected
for run in 1 2 3
do
    uv run python -m scripts.bench_modeled "out/$scene-$run" \
      --scene "$scene" \
        --room-only --presets fast --uuid "$GPU_UUID"
done
python -m scripts.bench_modeled out/modeled/bench --uuid "$GPU_UUID" \
  --wait 1800
python -m scripts.render_rates episodes/changes.json out/rates.json \
  --kitchen modeled
```

The benchmark waits for two readings of GPU load below 30% before setup and each
ten-draw burst. Use `--burst 40` for one interval. The rates command
measures the full camera schedule.

## Speed beside other simulators

[![Panda scenes, median raw physics steps per second and RGB-D time](media/comparison.png)](media/comparison.svg)

| EmbodiedOSWorld · table | robosuite · Lift | Playground · PandaPickCube |
| --- | --- | --- |
| ![Panda with cups and blocks](../scripts/compare/results/eow.png) | ![Panda and cube in a walled room](../scripts/compare/results/robosuite.png) | ![Panda and cube on a reflective floor](../scripts/compare/results/playground.png) |

One CPU core, no GPU. Different models and step sizes prevent a direct ranking.

| Scene | Geoms | Step | Raw steps/s | RGB-D ms |
| --- | ---: | ---: | ---: | ---: |
| [EmbodiedOSWorld table](../scripts/compare/results/eow.json) | 141 | 1 ms | 70,415 | 73.9 |
| [robosuite Lift](../scripts/compare/results/robosuite.json) | 90 | 2 ms | 56,225 | 128.2 |
| [Playground PandaPickCube](../scripts/compare/results/playground.json) | 83 | 5 ms | 136,214 | 393.9 |

- **Physics** uses native `mj_step` with fixed controls on one core. Median of five 2,000-step blocks after 250 warmups. MuJoCo 4.1.0 for EmbodiedOSWorld and 3.3.7 for the others.
- **RGB-D** uses OSMesa at 1280 × 720, reset pose, 45° field of view and MSAA off. Median of ten pairs after three warmups, including scene update and readback.
- **Scored episodes** reached [906 ticks/s](../scripts/compare/results/lockstep.json) (898–916) over five unpinned Panda lockstep runs. Each covered 2,600 ticks with eight beads, sensing, client exchange and checking. Setup and final flush are excluded.
- **Other units** include [Genesis](../scripts/compare/results/genesis.json) at 7,604 Python scene steps/s (1 ms, approximate finger tendons) and Playground at 1,848 JIT MJX policy steps/s (20 ms, zero actions).
- **Setup** took [105.76 s on Linux arm64](../scripts/compare/results/linux.times) and [49.35 s on Apple silicon](../scripts/compare/results/mac.times) from clone to pass in earlier fresh environments, including local OSMesa setup on Linux. Those trials used a development launcher. Current installation time is unmeasured. [Package probes](../scripts/compare/results/install.txt) document unavailable ARM wheels, GPU requirements and unreachable RoboCasa assets. These apply only to the tested installation paths.

Follow the [reproduction instructions](../scripts/compare/README.md) with the [measurement script](../scripts/compare/measure.py), [samples](../scripts/compare/results/) and [chart generator](../scripts/compare/chart.py).
