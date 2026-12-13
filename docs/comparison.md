# Compared with other simulators

Most robot simulators ask one question: did the policy reach the goal? EmbodiedOSWorld asks how the whole system behaves on the way there. Instructions change, cameras fail, time keeps running and every moment is checked.

## What each project supports

1. **New orders midway.** Instructions change or are canceled during the episode, and the score follows the new ones.
2. **Planned faults.** A camera goes dark or the wheels respond late, at a set time.
3. **Clock never waits.** The world keeps moving while the model thinks.
4. **Rules at every step.** A forbidden act fails the run, even if it is undone later.
5. **Network access.** Your system stays a separate program and connects to the simulator.
6. **No GPU needed.** Physics, camera images and scoring run on an ordinary computer.

Each "Partly" is explained below the table. A dash means we found nothing about it in that project's code or documentation on December 13, 2026. It does not mean the project cannot be extended to do it.

| | New orders midway | Planned faults | Clock never waits | Rules at every step | Network access | No GPU needed |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**Yes**](events.md) | [**Yes**](events.md) | [**Yes**](world.md) | [**Yes**](tasks.md) | [**Yes**](interface.md) | [**Yes**](setup.md) |
| BEHAVIOR-1K | – | – | [Partly](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L115) | – | [Yes](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L37) | [No](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/getting_started/installation.md?plain=1#L7-L10) |
| Habitat 3 | – | – | – | [Partly](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/tasks/rearrange/multi_agent_sensors.py#L236-L238) | [Partly](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/core/benchmark.py#L44-L77) | – |
| robosuite and RoboCasa | – | [Partly](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/algorithms/sim2real.md?plain=1#L92) | – | [Partly](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/robosuite/environments/manipulation/wipe.py#L707-L741) | [Partly](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/docs/benchmarking/policy_learning_algorithms.md?plain=1#L61-L78) | [Yes](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/installation.md?plain=1#L2) |
| LIBERO-Pro2.0 | [Partly](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L74) | [Yes](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L62) | – | – | [Yes](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/README.md?plain=1#L113-L140) | [No](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/docs/remote-evaluation-guide.md) |
| ManiSkill3 | – | – | – | [Partly](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/mani_skill/envs/tasks/quadruped/quadruped_reach.py#L107) | – | [Partly](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/docs/source/user_guide/getting_started/installation.md?plain=1#L19) |
| Isaac Lab-Arena | – | – | – | [Partly](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/isaaclab_arena/tasks/pick_and_place_task.py#L152-L184) | [Yes](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/concepts/policy/server_client_policies.rst?plain=1#L4-L8) | [No](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md?plain=1#L80-L81) |
| Genesis | – | [Partly](https://github.com/Genesis-Embodied-AI/Genesis/blob/1091d8891b08b5e9c3cf450429ffa000391ca69c/genesis/options/sensors/options.py#L121-L133) | – | – | – | [Yes](https://genesis-world.readthedocs.io/en/latest/user_guide/overview/installation.html) |
| MuJoCo Playground | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/reset.py#L139-L165) | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/so101/task.py#L138-L143) | – | – | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md?plain=1#L62-L65) | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/README.md?plain=1#L182-L186) |

Notes on the entries:

- **BEHAVIOR-1K** stops the world while the policy computes and charges that time to the episode.
- **Habitat 3** ends an episode when the robot hits a person. Its network path is for the Habitat Challenge.
- **robosuite** can delay and blur images, and its wiping task ends when the arm touches the table. One RoboCasa task fails if the stove is turned off too early. RoboCasa's policy training fork has a network client.
- **LIBERO-Pro2.0** restates the instruction during a run. The goal stays the same. Its reference setup uses an NVIDIA GPU.
- **ManiSkill3** fails a walking task when the robot falls. Physics runs on a CPU, but its documentation asks for a GPU to draw images.
- **Isaac Lab-Arena** fails a run when the object is dropped.
- **Genesis** can delay some sensors, but not cameras.
- **MuJoCo Playground** moves the target position during one task and adds up to 4 ms of control delay. It installs on a CPU, with no statement about drawing images without a GPU.

## Coding agents

Two of the other projects also work with coding agents, each from one side. EmbodiedOSWorld covers both.

- **MuJoCo Playground** lets an agent control a tabletop arm. The agent [reads a wrist picture and answers with a Python plan](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md), in simulation or on a real arm.
- **Isaac Lab-Arena** lets an agent [turn a task description into an environment](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/example_workflows/agentic_authoring/index.rst) and check that the task can be completed.
- **EmbodiedOSWorld** does both. An agent can [control the robot](agents.md) and [build the scene and the task](author.md).

We found nothing about either in the documentation of the other projects in the table.

## Newer benchmarks

Several recent benchmarks study one or more of these questions in depth.

| Benchmark | What it tests |
| --- | --- |
| [DTU-Bench](https://arxiv.org/abs/2611.34538) | 40 tasks whose goal is revised while the robot is working |
| [RoboARCade](https://arxiv.org/abs/2611.08209) | LLM agents acting as robot policies in long manipulation tasks, also on MuJoCo |
| [EmbodiedWorldBench](https://arxiv.org/abs/2607.10350) | Agent operating systems in 16 indoor, outdoor and mixed scenes, with dialogue and dynamic events |
| [vla-eval](https://arxiv.org/abs/2603.13966) | A live mode where the world does not wait for the model |
| [VLALagBench](https://arxiv.org/abs/2611.03103) | Moving targets under measured model delay |
| [SafeVLA-Bench](https://arxiv.org/abs/2606.00773) | Safety rules over the whole recorded path |
| [ForesightSafety-VLA](https://arxiv.org/abs/2606.27079) | Safe and unsafe successes, checked at every step |

We did not find another benchmark that documents scored instruction changes, scheduled faults, a running clock and rules checked throughout the episode together. The search was not exhaustive. [Open an issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues) if we missed one.

## Indoors and outdoors in one run

Several benchmarks join buildings and streets for navigation. In EmbodiedOSWorld the robot also operates what it meets on the way.

| Benchmark | What it covers |
| --- | --- |
| [NavVerse](https://arxiv.org/abs/2607.19695) | Finding objects and places in 100 indoor, 50 outdoor and 50 connected scenes, on Isaac Sim |
| [I2O2I-Nav](https://arxiv.org/abs/2610.18307) | Long routes that leave one building and enter another. Moving objects is outside its scope |
| [SimWorld-Robotics](https://arxiv.org/abs/2512.10046) | Navigation and teamwork in generated cities, on Unreal Engine 5 |
| **EmbodiedOSWorld** | [One street with an office](scenes.md#street-and-office). The robot presses the elevator button with its finger, doors and lights run their own programs, and [satellite positioning](positioning.md) fades near walls |

They have many more scenes and scored routes. EmbodiedOSWorld has few scenes, and anyone, or any coding agent, can [build more from blocks](blocks.md) without a GPU.

## When to use something else

- **Training with reinforcement learning at scale:** ManiSkill3, Isaac Lab and MuJoCo Playground run thousands of worlds in parallel on a GPU.
- **Many household activities and demonstrations:** BEHAVIOR-1K and RoboCasa have far more tasks and recorded data.
- **Ranking LLM agents on precise manipulation:** RoboARCade publishes scores for leading models.
- **People in the scene:** Habitat 3 simulates humans working beside the robot.

EmbodiedOSWorld fits when you want to know whether a complete system, with its model, planner and drivers, copes with a day that does not go to plan.

## How we checked

We read each project's code and documentation at the version linked in the table. We did not run the other projects for it. [Scene measurements](scene-measurements.md#speed-beside-other-simulators) compares physics and camera speed with two of them.
