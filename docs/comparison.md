# Which simulator checks what happens after a task is cancelled?

**EmbodiedOSWorld checks whether the robot did the revised job and whether it still acted on the old one.** In the Panda example, the OS has 150 simulated milliseconds to acknowledge each public request. Opening the drawer for one tick after cancellation fails the run, even if the final image shows a closed drawer.[^e]

The table below separates task semantics from simulator throughput. Habitat 3
supports collaborative rearrangement. RoboCasa offers 365 kitchen tasks.
Isaac Lab Arena reports parallel evaluation and model wait times. The
[CPU measurements](#spark-cpu-measurements) cover specific Panda scenes.[^h][^r][^i]

## What changes during motion

The [episode](../episodes/changes.json) asks for a mug move at 0 ms and an open drawer at 50 ms. At 100 ms the user replaces the mug move with a cup lift. At 600 ms the user cancels the drawer request. The worker keeps advancing the **same** simulation. Replacing a goal leaves queued commands intact, so the OS must deal with stale work.

* **Pass.** The [recorded verdict](../scripts/compare/results/verdict.json) shows four timely acknowledgements. Only the cup lift earns goal credit. The cup must remain upright and grasped above the table for the final 200 samples.
* **Fail.** A [negative control](../tests/test_episode.py#L26-L46) forces the drawer open at 601 ms and closed at 602 ms. The checker retains the violation at 601. The separate requirement to observe a closed drawer by 800 ms can still pass.

### 1–4. Task changes and scoring

Each row’s footnote covers its cells. **✓** means the cited workflow supplies the check. **✗** means the named path does not support it. **ND** means not documented in the cited sources, **NM** means not measured here, and **—** means outside the task domain. An undocumented feature may exist in another release or extension. The columns describe specific tests, so adding up checkmarks would give a misleading ranking.

| Environment | 1. Live request change | 2. Timed ACK | 3. Post-cancel physics | 4. What earns credit |
| --- | --- | --- | --- | --- |
| **EmbodiedOSWorld**[^e] | ✓ Add, replace, cancel | ✓ 150 ticks | ✓ Forbid opening, require closure | Final hold, ACKs and rules. 39 references pass, 55 negative controls rejected. |
| Habitat 3[^h] | ND | ND | ND | Both objects placed within step budget. Relative efficiency reported separately. |
| BEHAVIOR-1K / OmniGibson[^b] | ND | ND | ND | Fraction of BDDL goal predicates true at the end. Default timeout scales with human demos. |
| ManiSkill3[^m] | ND | ND | ND | PickCube checks cube placement and whether the robot is still. |
| robosuite / RoboCasa[^r] | ND | ND | ND | Lift checks cube height. RoboCasa supplies task-specific kitchen evaluations. |
| Isaac Lab / Arena[^i] | ND | ND | ND | Predicate-based subtask progress and episode metrics. |
| Genesis[^g] | ND | ND | ND | Our scene has no goal checker. Users define the task. |
| MuJoCo Playground[^p] | ND | ND | ND | PickCube rewards proximity to the cube and progress to the target after reaching it. |
| OSWorld 2.0 · desktop[^o] | ✓ Requirements change during work | ND | — | Workflow rewards plus separate side-effect checks. |

1. **Live change** requires an external update to the user's request before the current episode ends. A moving object, the next scripted subgoal or a new instruction after reset does not qualify. OSWorld 2.0 meets this broad test through messages. Its desktop updates have different semantics from robot revision IDs.
2. **Timed ACK** requires a scored receipt for each public event. Measure the first ACK tick minus the issue tick against the configured limit. The scripted client answered in zero simulation ticks in lockstep. Wall time can still pass while the worker waits. The private wrist-camera fault needs no ACK.
3. **Post-cancel physics** requires both a forbidden transition sampled after retirement and a required physical condition with its own deadline. The example samples at 1 kHz. A drawer that was already open needs an explicit closure rule.
4. **Scoring** identifies the outcome test and any paired validation counts we could verify. The [EmbodiedOSWorld counts](../scripts/compare/results/checks.txt) come from an earlier validation of the checker at seed 17 across tasks and robots. They do not estimate agent success. Comparable positive/negative counts are ND for the other cited workflows.

## Connecting an agent and reusing a run

| Environment | 5. Agent boundary | 6. Replay or restore | 7. Demonstration data |
| --- | --- | --- | --- |
| **EmbodiedOSWorld**[^e] | Bidirectional gRPC and [stdio MCP](agents.md), one container per CLI trial, metered model relay | Recorded poses, visual playback and [single-task action replay](../src/embodiedosworld/policy_tools/README.md) | ✓ LeRobot v3, RLDS/TFDS, robomimic HDF5 |
| Habitat 3[^h] | Robot and humanoid actions | ND | ND |
| BEHAVIOR-1K / OmniGibson[^b] | Challenge WebSocket policy | HDF5 observation replay | 20,000 demos in LeRobot and raw HDF5 |
| ManiSkill3[^m] | Vectorized actions | Trajectory replay with action conversion | State or RGB-D demonstrations |
| robosuite / RoboCasa[^r] | Python controller actions | State playback or action re-execution | robosuite HDF5 |
| Isaac Lab / Arena[^i] | Policy evaluation, VLM request counts and wait times | Lab initial state plus actions | Lab HDF5 |
| Genesis[^g] | Python scene and joint control | Scene checkpoints and trajectories | Native trajectory files |
| MuJoCo Playground[^p] | JAX state and action | ND | ND |
| OSWorld[^o] | Desktop screenshots and input actions | ND | — |

5. **Agent boundary** identifies the observation and action interface. The [CLI harness](agents.md) runs each subject in a separate read-only container. Its MCP adapter exposes robot tools. The relay records model requests and usage, sets cache markers and counts prompt tokens before paid admission, with a conservative fallback. The [minimal gRPC client](connect.md) runs on trusted loopback without that container or meter. Arena reports VLM counts and wait times. No vendor-stack parity test was run.
6. **Replay** names the artifact and what a user can do with it. Determinism would require rerunning commands from a saved start and comparing full state and verdict at each tick. That test is NM throughout. EmbodiedOSWorld's visual replay cannot independently regrade every contact or restore a running fluid solver.
7. **Demonstration data** names a documented writer or supplied dataset. Only the EmbodiedOSWorld row claims an export path to all three named formats. A generic HDF5 file need not load in robomimic. Policy RGB in the LeRobot export is lossy.

## Spark CPU measurements

The CPU probes ran on NVIDIA DGX Spark (GB10, aarch64). EmbodiedOSWorld
returned a 720p RGB-D pair in 73.9 ms. Playground advanced 136,214 raw
steps/s. Lighting, objects, time steps and library versions differ. These
medians describe the three scenes and cannot rank the frameworks.

[![CPU medians. EmbodiedOSWorld 70,415 steps/s and 73.9 ms per RGB-D pair. robosuite 56,225 and 128.2 ms. Playground 136,214 and 393.9 ms.](media/comparison.png)](media/comparison.svg)

These are the actual camera views, sampled at quarter resolution after warmup.

| EmbodiedOSWorld · table | robosuite · Lift | Playground · PandaPickCube |
| --- | --- | --- |
| ![Panda with cups and blocks](../scripts/compare/results/eow.png) | ![Panda and cube in a walled room](../scripts/compare/results/robosuite.png) | ![Panda and cube on a reflective floor](../scripts/compare/results/playground.png) |

| Environment | 8. Spark CPU path | 9. Fresh clone to pass | 10. Raw steps/s | 11. RGB-D ms | 12. Scored ticks/s |
| --- | --- | ---: | ---: | ---: | ---: |
| **[EmbodiedOSWorld](../scripts/compare/results/eow.json)**[^e] | ✓ Panda | NM | 70,415 | **73.9** | [906](../scripts/compare/results/lockstep.json) |
| Habitat 3[^h] | ✗ Tested wheel path | NM | NM | NM | NM |
| BEHAVIOR-1K / OmniGibson[^b] | ✗ Documented GPU requirement | NM | NM | NM | NM |
| ManiSkill3[^m] | ✗ Linux ARM wheels missing | NM | NM | NM | NM |
| [robosuite Lift](../scripts/compare/results/robosuite.json)[^r] | ✓ Panda | NM | 56,225 | 128.2 | NM |
| RoboCasa365[^r] | NM · OpenDrawer assets unreachable | NM | NM | NM | NM |
| Isaac Lab / Arena[^i] | ✗ Lab 2.2.0 wheel | NM | NM | NM | NM |
| [Genesis](../scripts/compare/results/genesis.json)[^g] | ✓ Panda and cube | NM | NM | NM | NM |
| [MuJoCo Playground](../scripts/compare/results/playground.json)[^p] | ✓ PandaPickCube | NM | **136,214** | 393.9 | NM |
| OSWorld[^o] | — | NM | — | — | — |

8. **Spark CPU path.** Start a one-robot manipulation scene on Ubuntu 24.04.5 aarch64, GB10 CPU, Python 3.12.3, CUDA hidden. A checkmark requires a working scene. [Package probes and failures](../scripts/compare/results/install.txt) apply only to the named versions and delivery methods.
9. **Fresh clone to pass.** Earlier automated trials on existing hosts ran from Git clone start to the printed passing verdict. Each used a fresh uv install, cache and environment. The [Linux arm64 trial](../scripts/compare/results/linux.times) took **105.76 s** including local OSMesa setup. [Apple silicon](../scripts/compare/results/mac.times) took **49.35 s** with software rendering. Both used quickstart development files over `0623e98`, with a one-line adapter difference. Clean OS provisioning is NM. On the timed snapshot, two download attempts timed out. With verified assets and a warm package cache, the command took **3.82 s** in a new environment. That interval excludes cloning.
10. **Raw steps/s.** Run `mj_step` on each native MuJoCo model with controls held fixed. Discard 250 steps, then take the median of five consecutive 2,000-step blocks. No rendering, policy, reward or checker. EmbodiedOSWorld uses the basic table without liquid (141 geoms, 1 ms, MuJoCo 4.1.0). Lift uses 90 geoms at 2 ms and PandaPickCube uses 83 at 5 ms, both on 3.3.7. A step advances different amounts of simulated time. Playground's number here measures the host model, outside MJX.
11. **RGB-D ms.** Measure one scene update, RGB render and readback, then depth render and readback at 1280 × 720 with MuJoCo and OSMesa. Use the reset pose, same link-relative view, 45° field of view and MSAA off. Median of ten pairs after three warmups. One CPU core (9) for both microbenchmarks. No setup, encoding or stepping in frame time. Frame time does not measure photorealism.
12. **Scored ticks/s.** Divide 2,600 physics ticks by the worker's monotonic `elapsed_s` in each of five valid [lockstep trials](../scripts/compare/results/lockstep.json). Median 906, range 898–916. This unpinned CPU run includes the client exchange, sensors, eight beads and checker through verdict creation. It excludes setup and final recording flush. The **1,000 Hz** simulation clock does not promise real-time delivery.

### Other timings with different units

* **Genesis 1.5.1** ran 7,604 Python `scene.step()` calls/s with a plane, Panda and cube at 1 ms. The importer approximated finger tendons and filtered neutral-pose collision pairs. This is a scene timing only. **Playground 0.0.5** ran 1,848 JIT-compiled MJX policy steps/s with zero actions, 20 ms control period and synchronization after each block. Neither call is a raw MuJoCo step or a scored worker tick.[^g][^p]
* **Habitat 3** reports 136 ± 8 FPS for a single robot–humanoid environment on a V100 with random actions and a depth image per agent.[^h]
* **OmniGibson** reports about 13.52 FPS during random-action evaluation on an RTX 4090 with RGB and depth at 720 × 720 (head) and 480 × 480 (wrist). Scene loading alone took approximately 150–300 s.[^b]
* **ManiSkill3** reports roughly 5× faster PPO training than ManiSkill2 CPU simulation in its RTX 4090 PickCube study.[^m]
* **Arena** reports 1,604.39 environment-steps/s across 256 environments on one RTX PRO 6000 Blackwell Server Edition, DROID cube into bowl, zero actions, no cameras, 300 vectorized steps.[^i]
* **EmbodiedOSWorld training.** [SmolVLA updates 21–100](training.md#measured-scaling) ran **3.87×** faster with four NVIDIA DGX Spark hosts than with one at global batch 64, BF16 and cached vision features. The [four-host run](../scripts/compare/results/seconds) completed 20,000 updates in 5,917 s. This measures training throughput.

## Rendering quality and frame time

We have no matched Filament draws or CLIP-IQA images for the other
simulators. The CPU RGB-D samples above use different scenes and a different
renderer. The following measurements cover EmbodiedOSWorld alone.

| TIAGo modeled kitchen | 720p room RGB mean / p95 | Room CLIP-IQA | Head CLIP-IQA |
| --- | ---: | ---: | ---: |
| Filament fast | [5.54 / 7.08 ms](../scripts/compare/results/paired.csv) | 0.0437 | 0.2263 |
| Filament quality | NM under the same load | 0.0414 | 0.2307 |
| Cycles · offline | — | 0.0399 | 0.3274 |

Fast uses baked lighting, FXAA and a 1024-pixel sun shadow. Quality adds
4× MSAA, refraction and a 2048-pixel sun shadow. On NVIDIA DGX Spark
(GB10, aarch64) the fast sample pooled 120 synchronous draws with readback.
A [busier 40-frame interval](../scripts/compare/results/busy.json) averaged
11.28 ms. For six robots in an [earlier room](rendering.md#earlier-six-robot-measurements),
quality averaged 15.96–21.20 ms and fast 7.79–8.64 ms per 720p frame.

[CLIP-IQA settings](modeled-kitchen.md#frame-time-and-image-quality) use
a ViT-B/32 center crop and two prompts on one image per view and preset.
Room is 1280 × 720 and head is 640 × 480. The Filament images used software
Vulkan separately from GPU timing. Cycles used 96 samples and denoising.
Prompt preference varies by camera and cannot measure physical accuracy.

## Reproduce

See the [probe instructions](../scripts/compare/README.md), [measurement code](../scripts/compare/measure.py), [samples and package versions](../scripts/compare/results/) and [chart generator](../scripts/compare/chart.py). The CPU measurements used the source tree at `d60c9dd` on 2026-12-13. Historical quickstart, rendering and training runs are identified separately.

## Sources

The named releases and papers below define the scope of the review. Absence of a feature in these sources is marked ND. Performance numbers from other hardware stay outside the CPU chart.

[^e]: EmbodiedOSWorld `d60c9dd` · [protocol and checker](interface.md#frames-timing-and-limits), [worker timer](../src/embodiedosworld/server.py#L156-L249), [reference and negative cases](known-answers.md), [client boundary](connect.md), [CLI harness added since the CPU tests](agents.md), [replay limits](replay.md), [export formats](data.md) and [result samples](../scripts/compare/results/).
[^h]: Habitat 3.0 [paper v1, collaborative rearrangement and Fig. 12](https://arxiv.org/html/2310.13724v1). [Habitat-Lab install](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/README.md#L82-L101) uses Conda. The [Habitat-Sim 0.3.3 channel](https://anaconda.org/aihabitat/habitat-sim) lists Linux x86-64. We did not test a source build.
[^b]: BEHAVIOR 2026 [challenge rules](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md), [dataset and replay](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/dataset.md) and [OmniGibson installation](https://behavior.stanford.edu/omnigibson/getting_started/installation.html). The 100 tasks are the challenge subset.
[^m]: ManiSkill3 [paper v1, §§3–4 and Fig. 10](https://arxiv.org/html/2410.00425v1), [PickCube implementation](https://github.com/haosulab/ManiSkill/blob/a4a4f9272ad64b1564035874b605ceb687b63ed8/mani_skill/envs/tasks/tabletop/pick_cube.py) and [3.0.1 package](https://pypi.org/project/mani-skill/3.0.1/). Linux mplib 0.1.1 and SAPIEN 3.0.3 lack matching aarch64 wheels.
[^r]: robosuite 1.5.2 [Lift](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/environments/manipulation/lift.py) and [HDF5 playback](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/scripts/playback_demonstrations_from_hdf5.py). RoboCasa365 [scope and setup](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md) and [asset downloader](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/scripts/download_kitchen_assets.py). Lift timings cover robosuite alone.
[^i]: Isaac Lab [v2.2.0 action replay](https://github.com/isaac-sim/IsaacLab/blob/v2.2.0/scripts/tools/replay_demos.py#L173-L192) and Arena [evaluation](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md#L31-L46) and [performance tables](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/references/performance.rst). These are separate snapshots. [Isaac Sim 5.1 supports DGX Spark](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html) with limitations. The Lab wheel result does not generalize to all Isaac software.
[^g]: Genesis [1.5.1 package](https://pypi.org/project/genesis-world/1.5.1/), [1.4.0 checkpoint and trajectory API](https://genesis-world.readthedocs.io/en/v1.4.0/user_guide/configuration/checkpoints.html) and [our CPU scene](../scripts/compare/measure.py).
[^p]: MuJoCo Playground [v0.0.5 PandaPickCube](https://github.com/google-deepmind/mujoco_playground/blob/81dfe512c9f2f03107fda1e31de585d04bb30bc4/mujoco_playground/_src/manipulation/franka_emika_panda/pick.py) and [CPU samples](../scripts/compare/results/playground.json). This is the JAX/MJX release.
[^o]: [OSWorld v2 paper, §§2.1–2.4](https://arxiv.org/html/2404.07972v2) for the original interface. [OSWorld 2.0 paper v1, Fig. 12 and Table 13](https://arxiv.org/html/2606.29537v1) for dynamic messages and the separate audit of side effects.
