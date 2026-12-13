# Is the scoring right?

A benchmark is only useful if its scores are right. We test the scoring with runs whose outcome is known in advance. 39 scripted runs do the task correctly and must pass. 55 others make a deliberate mistake, such as moving the wrong cup or spilling briefly, and must fail.

## Run one check

After [installing the models](setup.md#more-examples), run the CPU subset or isolate one pour.

```sh
uv run pytest -q tests/test_known_answers.py
uv run scripts/check_tasks.py --robot panda --task pour_water \
  --output out/pour-check
```

Expect one reference pass and two failed controls. In `nested_cup`, lowering a full cup into the bowl transfers zero beads. Only the narrowest containing vessel gets credit.

## Run all of them

Install [textured assets](setup.md#more-examples) and an RGB-D renderer. On macOS use `uv run scripts/check_tasks.py`. On headless Linux with NVIDIA EGL and CUDA use

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=classic uv run \
  scripts/check_tasks.py
```

To reuse all goals and deadlines in the [modeled kitchen](modeled-kitchen.md), run

```sh
uv run scripts/check_tasks.py --kitchen modeled --no-video \
  --output out/known-modeled
```

`--modeled` aliases `--kitchen modeled`. The default follows each episode. `--no-video` skips encoding but camera faults still exercise RGB-D.

Open `results.md` under `out/known-answers/` or the selected output directory. Each row links to a verdict and optional video. Exceptions, unexpected verdicts and controls that miss their intended condition return nonzero.

## Coverage

Panda and TIAGo use the worker's settle and restore procedure. Events precede checks every millisecond. Generated positive goals require 200 final samples. No object poses change by assignment during a trial.

- **Manipulation** covers the [kitchen goals](tasks.md#the-tasks), both stack orders, eight beads and [80 mL with 5,000 particles](../episodes/pour.json).
- **Changes** include cancellation at tick 50, replacement and a cleanup case that cancels at 9,000 and requires closure by 12,000 inclusive.
- **Faults** drop each camera over `[100, 300)` and check recovery. TIAGo's delayed base command must apply at 150 after submission at 100 and produce odometry.
- **Controls** include wrong objects, retired goals, missed cleanup, a 199-sample hold, transient tipping and acknowledgment at tick 151 against a 150-tick limit. See [boundary tests](../tests/test_episode.py).

## Reach limits

The runner repositions [drawers](../scripts/reference_drawer.py) and the [refrigerator](../scripts/reference_fridge.py) before settling. Use its setup functions to reproduce the stations. The original drawer handle is about 0.99 m from Panda's base.

The fridge script moves the table for clearance and uses TCP speeds up to 1.85 m/s. TIAGo also uses a torso actuator unavailable through gRPC. A scripted pass establishes reach at this start under SDK controls. Public commands cap TCP speed at 1 m/s.
