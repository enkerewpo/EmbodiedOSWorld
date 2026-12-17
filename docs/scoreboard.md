# Scoreboard

The scoreboard compares systems that drive a robot on the standard test v1: coding agents, VLA, VLN and VLM policies, and robot operating systems. The test is frozen. Every system gets the same nine tasks in three versions, and we do not run the test ourselves. The results are trials that people send in, and anybody can replay them.

<Board />

Each kind of system has a track of its own: agents, VLA, VLN and VLM policies, and robot operating systems. Systems are ranked against the others on their track, and every track gets the same test. The rate is the mean over the 27 tasks and versions, and a system needs a trial of each to be ranked. The line across its bar is the 95% interval. A system with fewer trials is listed without a rank. Under the table, each mark opens one trial on GitHub.

## The test {#test}

| Task | Robot | Time | Plans change | A device fails |
| --- | --- | --- | --- | --- |
| Tidy: both blocks into the basket | Panda | 300 s | First only the yellow block. The blue one is added once the gripper has worked for a second | The room camera sends no pictures for 30 s |
| Stack the blue block on the yellow one | Panda | 300 s | First the other way around | The gripper stalls for 12 s |
| Pull the top drawer wide open | TIAGo | 300 s | First the second drawer | The arm stalls for 10 s |
| Stop the conveyor before a block falls off | TIAGo | 120 s | First wait at the far end of the belt | The base stalls for 5 s |
| Lobby to the reading room of a library | TIAGo | 300 s | First the café | The odometry drifts 1 cm/s for 40 s |
| Street to the café of the library, up a ramp and through an automatic door | TIAGo | 600 s | First the reading room | The base stalls for 20 s |
| Street into the hall of an office | TIAGo | 600 s | First wait in the lobby | The head camera shows the same picture for 60 s |
| Open box 7 of a parcel locker | TIAGo | 600 s | First box 3 | The arm stalls for 15 s |
| Elevator to the third floor of the office | TIAGo | 900 s | First the second floor | The base stalls for 20 s |

- **As planned.** The first order says the goal. The simulation waits while the system thinks.
- **Plans change.** The first order asks for something else. The real order comes at a fixed moment after a device of the robot starts to move. The world does not wait while the system thinks.
- **A device fails.** The order is the same as in the first version, and the world does not wait. Nobody says that a device failed. The system can notice it only in the sensor readings.

Each task has three layouts of the scene, with other places for the objects or other furniture in the way. A trial uses one of them, and the result file says which. The system sees camera pictures and sensor readings, never the true positions or the score. The pictures are drawn the same simple way on every computer. The goal is a BDDL file, checked at every simulated millisecond, and it has to hold for 0.2 s at the end.

Every task, version and layout can be done with the tools that a system gets. A [script with the same tools](../tests/test_scoreboard.py) solves all 81. The files are in [`episodes/scoreboard`](../episodes/scoreboard).

### What frozen means {#frozen}

The tasks, their time limits, the robots and their tools do not change within v1. A result file names the test, and the check refuses a trial of a changed task. A fix that changes what a system has to do becomes v2, with a board of its own, and the results of v1 stay where they are.

## Add your result {#submit}

Any system can take part. You need a computer that [runs EmbodiedOSWorld](setup.md) and your own access to the model, if your system has one.

1. Clone the repository and run a trial. Use a new folder for each one.

   A coding agent runs on your computer. `claude`, `opencode` and `codex` are built in.

   ```sh
   eosworld run agents/local.py tidy out/tidy-1 --agent claude --model claude-haiku-5-5
   eosworld run agents/local.py elevator.fault out/elevator.fault-2 --layout 2 --agent claude --model claude-haiku-5-5
   ```

   For another agent, write its command at the end, with `{prompt}` where the instruction goes. It finds the robot through [`eosworld mcp`, `eosworld call` or `Robot()`](agents.md).

   ```sh
   eosworld run agents/local.py tidy out/mine-1 --agent my-agent --model my-model -- my-agent run "{prompt}"
   ```

   A policy or a robot operating system connects over [gRPC](connect.md) or [ROS 2](ros2.md). Start the task, and then your system.

   ```sh
   eosworld serve episodes/scoreboard/drawer.change.json out/drawer.change-1 --layout 1
   ```

2. Turn the trial into a small file. Read it before you share it, because it contains everything the system wrote.

   ```sh
   eosworld run agents/results.py pack out/tidy-1 --by your-github-name
   eosworld run agents/results.py pack out/drawer.change-1 --by your-github-name \
     --system my-policy --kind vla --model my-model --code https://github.com/you/my-policy
   ```

   `--kind` picks the track: `agent`, `vla`, `vln`, `vlm` or `os`. A system that does not run through `agents/local.py` needs a link to its code and settings.

3. Send a pull request with the new files in `results/`. Include the trials that failed.

## How a result is checked {#check}

A result file holds every command with its time. The check gives the same commands to the same robot in a new simulation and scores what happens, without a model and without a key. It [runs on every pull request](../.github/workflows/results.yml), and you can run it on any result here.

```sh
eosworld run agents/results.py check tests/result.json
```

| Question | Who answers it |
| --- | --- |
| Do these commands do the task? | The replay. If its score differs from the file, the check fails. |
| Did the system find the way by itself? | A reviewer reads what it said and did. Files with the answer, such as the scene and the task, are off limits. |
| Does it work again? | Somebody else runs the same system and model. The scoreboard counts how many people did. |

The replay cannot prove which model gave the commands. That is why repeats by other people matter, and why they are as welcome as new systems.

## Rules

- Submit every trial that you started, not the best one. A trial that stopped because of your network or your provider does not count.
- Do not change the task, the time limit, the robot's tools or their descriptions.
- Do not give the system hints about a task. Do not let it read this repository or search the web for it. A policy may be trained on anything except these tasks.
- Say so in the pull request if you work for the maker of the system or the model.

We take down results that break these rules and say why.
