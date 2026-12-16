---
pageClass: compare
---

# Compared with other simulators

EmbodiedOSWorld is a whole place for a robot: streets, buildings and the floors above. A coding agent builds it from a sentence, and the day in it does not go to plan.

## What is new here {#what-is-new}

<div class="catalog">

<Plate title="One world, from the street to the top floor" clip="press" alt="TIAGo pressing the elevator button, which lights up" caption="The robot crosses the street, takes the ramp, presses the elevator button with its own finger and gets out upstairs. Nothing is reloaded, nobody is teleported." link="/scenes.html#street-and-office" />

<Plate title="Say it, and an agent builds it" clip="build" alt="A study is put together block by block" caption="A whole building is a short text file. The agent writes it, a check answers in plain words, and you get a place, a task and a scored test. No GPU, no 3D editor." link="/author.html" />

<Plate title="A day that does not go to plan" clip="stop" alt="TIAGo presses the stop button of a conveyor" caption="Orders change halfway, cameras go dark, and the clock keeps running while the model thinks. A broken rule counts, even if it is put right later." link="/events.html" />

</div>

## The field at a glance {#newer-benchmarks}

Many projects now work on one of these questions. This table puts them side by side, from connected worlds and generated scenes to agents that control robots and tests that change midway.

| | Indoors and outdoors joined | Several stories | Robot handles things | Agents drive the robot | Agents build the place | Orders or faults midway | Clock never waits | People |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**Yes**](scenes.md#street-and-office) | [**Yes**](author.md#a-building) | [**Yes**](robots.md) | [**Yes**](agents.md) | [**Yes**](author.md) | [**Yes**](events.md) | [**Yes**](world.md) | – |
| [SpatialWorld](https://arxiv.org/abs/2612.14607) | Yes | Yes | Yes | – | – | – | – | – |
| [EmbodiedWorldBench](https://arxiv.org/abs/2607.10350) | Yes | – | – | Yes | – | Partly | – | Yes |
| [EmbodiedExploreGym](https://arxiv.org/abs/2611.36464) | Yes | – | – | Yes | – | Yes | – | Yes |
| [Virtual Community](https://arxiv.org/abs/2508.14893) | Yes | – | Yes | Yes | – | – | – | Yes |
| [TongSIM](https://arxiv.org/abs/2512.20206) | Partly | – | Yes | Yes | – | – | – | Yes |
| [GRUtopia](https://arxiv.org/abs/2407.10943) | Partly | – | Yes | Yes | – | – | – | Yes |
| [NavVerse](https://arxiv.org/abs/2607.19695) | Yes | – | – | – | – | – | – | – |
| [I2O2I-Nav](https://arxiv.org/abs/2610.18307) | Yes | Yes | – | Yes | – | – | – | – |
| [SimWorld-Robotics](https://arxiv.org/abs/2512.10046) | – | – | – | Yes | – | – | – | Yes |
| [ODYSSEY](https://arxiv.org/abs/2508.08240) | Partly | – | Yes | Yes | – | – | – | – |
| [MetaUrban](https://arxiv.org/abs/2407.08725) | – | – | – | – | – | – | – | Yes |
| [MANSION](https://arxiv.org/abs/2603.11554) | – | Partly | Partly | Yes | Yes | – | – | – |
| [SimWorld Studio](https://arxiv.org/abs/2605.09423) | – | – | – | – | Yes | – | – | – |
| [Holodeck](https://arxiv.org/abs/2312.09067) | – | – | – | – | Yes | – | – | – |
| [Code2Worlds-2](https://arxiv.org/abs/2610.17651) | – | – | Yes | – | Yes | – | – | – |
| [RoboSimReady](https://arxiv.org/abs/2612.00957) | – | – | Yes | – | Yes | – | – | – |
| [RoboARCade](https://arxiv.org/abs/2611.08209) | – | – | Yes | Yes | – | – | – | – |
| [RobotWorld](https://arxiv.org/abs/2610.10409) | – | – | Yes | Yes | – | – | – | – |
| [CaP-X](https://arxiv.org/abs/2603.22435) | – | – | Yes | Yes | – | – | – | – |
| [RoboMite](https://arxiv.org/abs/2611.37041) | – | – | Yes | Yes | – | – | – | – |
| [DTU-Bench](https://arxiv.org/abs/2611.34538) | – | – | Yes | – | – | Yes | – | – |
| [MAGMA-Bench](https://arxiv.org/abs/2610.13534) | – | – | – | Yes | – | Yes | – | – |
| [RT-Safe](https://arxiv.org/abs/2610.09294) | – | – | – | Yes | – | – | Yes | Yes |
| [VLALagBench](https://arxiv.org/abs/2611.03103) | – | – | Yes | – | – | – | Yes | – |
| [vla-eval](https://arxiv.org/abs/2603.13966) | – | – | Yes | – | – | – | Yes | – |

- **SpatialWorld** has two-story interiors. **MANSION** loads one story at a time, and its robots act through commands such as `UseElevator`.
- **TongSIM**, **GRUtopia** and **ODYSSEY** have indoor and outdoor scenes. We did not find that they join them in one run.
- **EmbodiedWorldBench** announces people and objects that change during a task. It is not released yet.

A dash means that we did not find it in the paper. The list is not complete. [Tell us](https://github.com/enkerewpo/EmbodiedOSWorld/issues) if a project is missing or an entry is wrong.

## Widely used simulators {#what-each-project-supports}

1. **New orders midway.** Instructions change or are canceled during the episode, and the score follows the new ones.
2. **Planned faults.** A camera goes dark or the wheels respond late, at a set time.
3. **Clock never waits.** The world keeps moving while the model thinks.
4. **Rules at every step.** A forbidden act fails the run, even if it is undone later.
5. **Network access.** Your system stays a separate program and connects to the simulator.
6. **No GPU needed.** Physics, camera images and scoring run on an ordinary computer.
7. **ROS 2.** The project publishes the robot's sensors and takes its commands through ROS 2.

Each "Partly" is explained below the table. A dash means we found nothing about it in that project's code or documentation on December 13, 2026, and on December 15 for ROS 2. It does not mean the project cannot be extended to do it.

| | New orders midway | Planned faults | Clock never waits | Rules at every step | Network access | No GPU needed | ROS 2 |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**Yes**](events.md) | [**Yes**](events.md) | [**Yes**](world.md) | [**Yes**](tasks.md) | [**Yes**](interface.md) | [**Yes**](setup.md) | [**Yes**](ros2.md) |
| BEHAVIOR-1K | – | – | [Partly](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L115) | – | [Yes](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/challenge/evaluation.md?plain=1#L37) | [No](https://github.com/StanfordVL/BEHAVIOR-1K/blob/149a118cf88613513c212cd89814d6bb71b898c2/docs/getting_started/installation.md?plain=1#L7-L10) | Partly |
| Habitat 3 | – | – | – | [Partly](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/tasks/rearrange/multi_agent_sensors.py#L236-L238) | [Partly](https://github.com/facebookresearch/habitat-lab/blob/0fb6f43ffe806a8088a171b036336c093bcf604e/habitat-lab/habitat/core/benchmark.py#L44-L77) | – | – |
| robosuite and RoboCasa | – | [Partly](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/algorithms/sim2real.md?plain=1#L92) | – | [Partly](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/robosuite/environments/manipulation/wipe.py#L707-L741) | [Partly](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/docs/benchmarking/policy_learning_algorithms.md?plain=1#L61-L78) | [Yes](https://github.com/ARISE-Initiative/robosuite/blob/5ce6643f3092639d08f7b0f90ed1c6a84f50552c/docs/installation.md?plain=1#L2) | – |
| LIBERO-Pro2.0 | [Partly](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L74) | [Yes](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/PERTURBATIONS.md?plain=1#L62) | – | – | [Yes](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/README.md?plain=1#L113-L140) | [No](https://github.com/LIBERO-Pro-Team/LIBERO-Pro2.0/blob/4e77e7649b9b946fe6e1c15603fc2e6b502da259/docs/remote-evaluation-guide.md) | – |
| ManiSkill3 | – | – | – | [Partly](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/mani_skill/envs/tasks/quadruped/quadruped_reach.py#L107) | – | [Partly](https://github.com/haosulab/ManiSkill/blob/62ff3a5896b4d5b4cf0ac4c8d79afe600c9404a3/docs/source/user_guide/getting_started/installation.md?plain=1#L19) | – |
| Isaac Lab-Arena | – | – | – | [Partly](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/isaaclab_arena/tasks/pick_and_place_task.py#L152-L184) | [Yes](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/docs/pages/concepts/policy/server_client_policies.rst?plain=1#L4-L8) | [No](https://github.com/isaac-sim/IsaacLab-Arena/blob/c0538a1b4195e6d989e8ff0037b11ed9c7b0d249/README.md?plain=1#L80-L81) | Partly |
| Genesis | – | [Partly](https://github.com/Genesis-Embodied-AI/Genesis/blob/1091d8891b08b5e9c3cf450429ffa000391ca69c/genesis/options/sensors/options.py#L121-L133) | – | – | – | [Yes](https://genesis-world.readthedocs.io/en/latest/user_guide/overview/installation.html) | – |
| MuJoCo Playground | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/reset.py#L139-L165) | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/manipulation/pick_cube/so101/task.py#L138-L143) | – | – | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/mujoco_playground/tasks/agentic/tabletop_v0/README.md?plain=1#L62-L65) | [Partly](https://github.com/google-deepmind/mujoco_playground/blob/5b407ae3cf9c84d77ff4fac4503ef0e1c1846c8f/README.md?plain=1#L182-L186) | – |

Notes on the entries:

- **BEHAVIOR-1K** stops the world while the policy computes and charges that time to the episode. It runs on Isaac Sim, which has a ROS 2 bridge, but its own documentation shows only [ROS 1 with the older iGibson](https://github.com/StanfordVL/BEHAVIOR-1K/blob/a1f5846d61530c7344a1d4fe33bfcb8916de8258/bddl3/docs/ros_integration.md).
- **Habitat 3** ends an episode when the robot hits a person. Its network path is for the Habitat Challenge.
- **robosuite** can delay and blur images, and its wiping task ends when the arm touches the table. One RoboCasa task fails if the stove is turned off too early. RoboCasa's policy training fork has a network client.
- **LIBERO-Pro2.0** restates the instruction during a run. The goal stays the same. Its reference setup uses an NVIDIA GPU.
- **ManiSkill3** fails a walking task when the robot falls. Physics runs on a CPU, but its documentation asks for a GPU to draw images.
- **Isaac Lab-Arena** fails a run when the object is dropped. It runs on Isaac Sim, which has a ROS 2 bridge. We found no mention of ROS 2 in its own code.
- **Genesis** can delay some sensors, but not cameras.
- **MuJoCo Playground** moves the target position during one task and adds up to 4 ms of control delay. It installs on a CPU, with no statement about drawing images without a GPU.

## Day and night {#day-and-night}

One line in the scene file sets the hour. The sun and the sky follow it, and lamps and windows light up at dusk, on the street and in the rooms. A program or an event can change the hour while the robot works.

1. **Sun follows a clock.** You give a time and a date, and the simulator places the sun.
2. **Lamps turn on at dusk.** Nobody has to switch them.
3. **Rooms too.** The light changes in rooms as well as outdoors.
4. **During a run.** A program can change the light while the robot works.
5. **In the scene file.** The light is stored with the scene or its settings.

| | Sun follows a clock | Lamps turn on at dusk | Rooms too | During a run | In the scene file |
| --- | :---: | :---: | :---: | :---: | :---: |
| **EmbodiedOSWorld** | [**Yes**](author.md#day-and-night) | [**Yes**](author.md#day-and-night) | [**Yes**](author.md#day-and-night) | [**Yes**](events.md#light-changes) | [**Yes**](author.md#day-and-night) |
| CARLA | [Partly](https://carla.readthedocs.io/en/latest/core_world/) | [Yes](https://carla.readthedocs.io/en/latest/core_world/) | – | [Yes](https://carla.readthedocs.io/en/latest/core_world/) | – |
| AirSim | [Yes](https://microsoft.github.io/AirSim/apis/) | – | – | [Yes](https://microsoft.github.io/AirSim/apis/) | [Yes](https://microsoft.github.io/AirSim/settings/) |
| Isaac Sim | [Yes](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) | – | – | [Yes](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) | [Yes](https://forums.developer.nvidia.com/t/randomize-time-of-day-in-dynamic-sky/273833) |
| ProcTHOR and AI2-THOR | [Partly](https://arxiv.org/abs/2206.06994) | – | [Yes](https://arxiv.org/abs/2206.06994) | [Partly](https://ai2thor.allenai.org/ithor/documentation/object-state-changes) | [Yes](https://arxiv.org/abs/2206.06994) |
| Habitat | – | – | [Partly](https://aihabitat.org/docs/habitat-sim/lighting-setups.html) | [Partly](https://aihabitat.org/docs/habitat-sim/lighting-setups.html) | – |

- **CARLA** takes the height of the sun rather than a time. Its street lights [turn on below the horizon](https://carla.readthedocs.io/en/latest/core_world/), and a program can [set each lamp in lumens](https://carla.readthedocs.io/en/latest/python_api/).
- **Isaac Sim** has a sky with a time of day. The entry comes from its developer forum.
- **ProcTHOR** generates houses with morning, dusk or night light. In AI2-THOR, the robot can switch lamps on and off.
- **Habitat** lets you place your own lights. We found no sun or clock.

A dash means that we did not find it in the linked documentation on December 16, 2026. We did not run these simulators for this table.

## Where it runs {#where-it-runs}

| | EmbodiedOSWorld | [Isaac Sim 6.0](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/requirements.html) |
| --- | --- | --- |
| **Windows** | Yes | Windows 11 |
| **macOS** | Yes | – |
| **Linux on x86** | Yes | Ubuntu 22.04 and 24.04 |
| **Linux on Arm** | Yes | DGX Spark |
| **Smallest graphics card** | None | GeForce RTX 4080 with 16 GB |
| **Disk** | About 400 MB for the quick start | 50 GB |

The quick start of EmbodiedOSWorld [runs on all four](https://github.com/enkerewpo/EmbodiedOSWorld/actions/workflows/quickstart.yml) after every change of the code, on computers without a graphics card. On Windows, the tests cover the classic renderer only. The numbers for Isaac Sim are the minimum in its documentation on December 14, 2026.

Isaac Sim is made for other strengths. It traces rays in real time, simulates lidar and radar, and trains many robots at once with Isaac Lab.

## ROS 2 {#ros2}

Isaac Sim, Gazebo, Webots, O3DE, CARLA and MuJoCo with `ros2_control` connect to ROS 2 too. [The ROS 2 page](ros2.md#compare) puts their connections, sensors and versions side by side.

## When to use something else

- **A whole city, or pictures close to photographs:** SpatialWorld has thousands of shops and offices on real streets.
- **Scored routes indoors and outdoors:** NavVerse and I2O2I-Nav.
- **People around the robot:** Virtual Community, GRUtopia and Habitat 3.
- **A leaderboard of language models that control robots:** RoboARCade, RobotWorld, which also drives and flies, and CaP-X.
- **Reinforcement learning on thousands of worlds at once:** ManiSkill3, Isaac Lab and MuJoCo Playground.
- **Household activities with recorded demonstrations:** BEHAVIOR-1K and RoboCasa.
- **Safety rules examined in depth:** [SafeVLA-Bench](https://arxiv.org/abs/2606.00773), [ForesightSafety-VLA](https://arxiv.org/abs/2606.27079) and RT-Safe.

EmbodiedOSWorld fits when you want to know whether a complete system, with its model, planner and drivers, copes with a real day.

## How we checked

For the simulators in the second table we read the code and documentation at the linked version. For the projects in the first table we read the papers on December 14, 2026. We did not run them.
