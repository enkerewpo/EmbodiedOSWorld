# Environment comparison

Use this comparison to choose an evaluation workflow. For example, [Panda](first-episode.md) must lift the cup and avoid opening a cancelled drawer. The [verdict](../scripts/compare/results/verdict.json) records both checks. A [one-tick violation](../tests/test_episode.py#L26-L46) fails even if the drawer ends closed.

## Evaluation and data

| Workflow | What earns credit | Interface and data |
| --- | --- |
| **EmbodiedOSWorld** | Final hold, acknowledgments and temporal rules. | [gRPC](interface.md) or [MCP](agents.md). [Action replay](../src/embodiedosworld/policy_tools/README.md), LeRobot v3, RLDS/TFDS and robomimic HDF5. |
| Habitat 3 | Both objects placed within step budget. Relative efficiency reported separately. | Robot and humanoid actions. |
| BEHAVIOR-1K / OmniGibson | Fraction of BDDL goal predicates true at the end. Default timeout scales with human demos. | WebSocket policy, HDF5 replay and 20,000 demos. |
| ManiSkill3 | PickCube checks cube placement and whether the robot is still. | Vectorized actions, trajectory conversion and RGB-D demos. |
| robosuite / RoboCasa | Lift checks cube height. RoboCasa supplies task-specific kitchen evaluations. | Controller actions, state playback and HDF5. |
| Isaac Lab / Arena | Predicate-based subtask progress and episode metrics. | Policy evaluation, request timings and Lab action replay. |
| Genesis | Our scene has no goal checker. Users define the task. | Python control, checkpoints and trajectories. |
| MuJoCo Playground | PickCube rewards proximity to the cube and progress to the target after reaching it. | JAX state and actions. |
| OSWorld 2.0 · desktop | Workflow rewards plus separate side-effect checks. | Desktop screenshots and input actions. |

An external instruction can change during an episode in EmbodiedOSWorld and OSWorld 2.0. In the Panda example, the first acknowledgment must arrive within 150 ticks. The checker samples forbidden transitions and required cleanup at 1 kHz. The other cited workflows do not document this combination. Their extensibility is outside this comparison.

[39 positive and 55 negative cases](../scripts/compare/results/checks.txt) check scoring at one seed. [Agent trials](agent-measurements.md) measure individual attempts. [Replay](replay.md) reconstructs motion but cannot regrade every contact.

## Spark CPU measurements

[![Panda scenes, median raw physics steps per second and RGB-D time](media/comparison.png)](media/comparison.svg)

| EmbodiedOSWorld · table | robosuite · Lift | Playground · PandaPickCube |
| --- | --- | --- |
| ![Panda with cups and blocks](../scripts/compare/results/eow.png) | ![Panda and cube in a walled room](../scripts/compare/results/robosuite.png) | ![Panda and cube on a reflective floor](../scripts/compare/results/playground.png) |

The probes used Ubuntu 24.04.5 on NVIDIA DGX Spark (GB10, aarch64), Python 3.12.3 and no GPU. Different models and step sizes prevent a direct ranking.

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

See [scene and image measurements](scene-measurements.md), [training throughput](data-measurements.md#measured-scaling) and [reproduction instructions](../scripts/compare/README.md) with the [measurement script](../scripts/compare/measure.py), [samples](../scripts/compare/results/) and [chart generator](../scripts/compare/chart.py).

## Sources

- Habitat 3 · [paper v1, collaborative rearrangement and Fig. 12](https://arxiv.org/html/2310.13724v1) · [Habitat-Lab install](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/README.md#L82-L101) · [Habitat-Sim 0.3.3 channel](https://anaconda.org/aihabitat/habitat-sim)
- BEHAVIOR-1K · [challenge rules](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md) · [dataset and replay](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/dataset.md) · [OmniGibson installation](https://behavior.stanford.edu/omnigibson/getting_started/installation.html)
- ManiSkill3 · [paper v1, §§3–4 and Fig. 10](https://arxiv.org/html/2410.00425v1) · [PickCube implementation](https://github.com/haosulab/ManiSkill/blob/a4a4f9272ad64b1564035874b605ceb687b63ed8/mani_skill/envs/tasks/tabletop/pick_cube.py) · [3.0.1 package](https://pypi.org/project/mani-skill/3.0.1/)
- robosuite and RoboCasa · [Lift](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/environments/manipulation/lift.py) · [HDF5 playback](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/scripts/playback_demonstrations_from_hdf5.py) · [scope and setup](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md) · [asset downloader](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/scripts/download_kitchen_assets.py)
- Isaac Lab and Arena · [v2.2.0 action replay](https://github.com/isaac-sim/IsaacLab/blob/v2.2.0/scripts/tools/replay_demos.py#L173-L192) · [evaluation](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md#L31-L46) · [performance tables](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/references/performance.rst) · [Isaac Sim 5.1 supports DGX Spark](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
- Genesis · [1.5.1 package](https://pypi.org/project/genesis-world/1.5.1/) · [1.4.0 checkpoint and trajectory API](https://genesis-world.readthedocs.io/en/v1.4.0/user_guide/configuration/checkpoints.html)
- Playground · [v0.0.5 PandaPickCube](https://github.com/google-deepmind/mujoco_playground/blob/81dfe512c9f2f03107fda1e31de585d04bb30bc4/mujoco_playground/_src/manipulation/franka_emika_panda/pick.py)
- OSWorld · [OSWorld v2 paper, §§2.1–2.4](https://arxiv.org/html/2404.07972v2) · [OSWorld 2.0 paper v1, Fig. 12 and Table 13](https://arxiv.org/html/2606.29537v1)
