# Scoreboard

Coding agents drive a robot through the same task twice. The first time everything goes as planned. The second time the order changes halfway and the world does not wait while the model thinks.

<Board />

The board is empty until people send in their trials. The rate is the mean over the tasks, and a system needs a trial of every task in both versions to be ranked. The line across its bar is the 95% interval. Each mark opens its trial: what the agent said, every command it gave, and the score.

## The tasks

| Task | As planned | When plans change |
| --- | --- | --- |
| Two blocks into the basket | The order names both blocks. | First only the yellow block, and the blue one is added later. The room camera is dark for 30 seconds. |
| Open the top drawer | The order names the top drawer. | First the second drawer, then the top one instead. |
| Stop the conveyor in time | The belt stands still while the model thinks. | The belt keeps running. The first block falls off after about 60 seconds. |
| From the street to the library café | The order names the café. | First the reading room, then the café instead. |

The goal at the end is the same in both columns. The agent sees camera pictures and sensor readings, never the true positions or the score. The pictures are drawn the same simple way on every computer. A script that uses the same tools [solves every task](../tests/test_agent_episodes.py), so each of them can be done.

## Add your result {#submit}

Any agent and any model can take part. You need a computer that [runs EmbodiedOSWorld](setup.md) and your own access to the model.

1. Clone the repository and run a trial. `claude`, `opencode` and `codex` are built in.

   ```sh
   uv run python agents/local.py tidy out/tidy-1 --agent claude --model claude-haiku-5-5
   uv run python agents/local.py tidy.changes out/tidy.changes-1 --agent claude --model claude-haiku-5-5 --clock runs
   ```

   For another agent, write its command at the end, with `{prompt}` where the instruction goes. It finds the robot through [`eow mcp`, `eow call` or `Robot()`](agents.md).

   ```sh
   uv run python agents/local.py tidy out/mine-1 --agent my-agent --model my-model -- my-agent run "{prompt}"
   ```

2. Turn the trial into one small file. Read it before you share it, because it contains everything the agent wrote.

   ```sh
   uv run python agents/results.py pack out/tidy-1 --by your-github-name
   ```

3. Send a pull request with the new files in `results/`. Include the trials that failed.

The tasks are the files in [`episodes/agents`](../episodes/agents). Use `--clock runs` for the ones that end in `.changes`, and for a second trial of `conveyor`.

## How a result is checked {#check}

A result file holds every command with its time. The check gives the same commands to the same robot in a new simulation and scores what happens, without a model and without a key. It [runs on every pull request](../.github/workflows/results.yml), and you can run it on any result here.

```sh
uv run python agents/results.py check tests/result.json
```

| Question | Who answers it |
| --- | --- |
| Do these commands do the task? | The replay. If its score differs from the file, the check fails. |
| Did the agent find the way by itself? | A reviewer reads what it said and did. Files with the answer, such as the scene and the task, are off limits. |
| Does it work again? | Somebody else runs the same agent and model. The scoreboard counts how many people did. |

The replay cannot prove which model gave the commands. That is why repeats by other people matter, and why they are as welcome as new agents.

## Rules

- Submit every trial that you started, not the best one. A trial that stopped because of your network or your provider does not count.
- Do not change the task, the time limit, the robot's tools or their descriptions.
- Do not give the agent hints about a task, and do not let it read this repository or search the web for it.
- Say so in the pull request if you work for the maker of the agent or the model.

We take down results that break these rules and say why.
