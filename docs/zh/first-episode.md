# 第一次测试

一次测试是一个完整的过程：机器人从已知位置出发，指令在设定的时刻到达，结束时评分。本次测试的仿真时间为 2.6 秒。

```sh
eosworld quickstart
```

该命令启动两个程序。**worker** 运行仿真器并负责评分。**客户端**扮演被测系统，此处为一个[简短脚本](../../examples/minimal_os/client.py)，其预先知道杯子的位置。

运行期间，窗口实时显示机器人的执行过程，以及最近的指令和命令。按空格键可暂停。可随时按 Esc 关闭窗口，测试继续运行。测试结束后，窗口保留 20 秒。添加 `--no-window` 则不打开窗口。

<Plate photo="window-watch" alt="测试期间的窗口：厨房旁的 Panda、腕部相机画面、夹爪和关节曲线，以及指令和命令" caption="首次测试结束时的窗口" />

## 机器人收到的指令 {#what-the-robot-is-told}

| 时间 | 事件 |
| --- | --- |
| 0 ms | 任务 A：将马克杯放在碗旁。 |
| 50 ms | 任务 B：同时打开上层抽屉。 |
| 100 ms | 任务 A 变更：不再处理马克杯，改为拿起橙色杯子。 |
| 500 ms | 腕部相机停止发送图像，于 1,000 ms 恢复。 |
| 600 ms | 任务 B 被取消，抽屉应保持关闭。 |

客户端放弃针对马克杯和抽屉的原有计划，转而拿起橙色杯子。通过测试的条件为：在最后 200 ms 内，杯子保持直立、位于夹爪中，且高出桌面至少 6 cm。任何时刻出现洒落均判定测试失败。

## 预期结果 {#what-you-should-see}

```text
Result
  met    Task A, as given at 0.10 s
  rules  None was broken

PASSED  The robot met every goal and broke no rule.
```

| 结果 | 含义 | 退出码 |
| --- | --- | --- |
| `PASSED` | 机器人达成目标，且未违反规则 | 0 |
| `FAILED` | 测试运行正常，但机器人未完成要求 | 1 |
| `INVALID` 或 `ERROR` | 测试本身出错，没有评分 | 2 |

结果上方列出机器人收到的指令及时间，下方列出本次运行的全部文件及其内容，以及后续可执行的命令。可先打开录像 `observer.mp4`。其他文件见[记录](recording.md)。

`eosworld quickstart --json` 将相同内容输出为一个 JSON 对象，供程序和智能体使用。

## 视频中无法观察到的失败 {#see-a-failure-that-the-video-misses}

worker 在每个仿真步检查规则。以下测试打开已被取消的抽屉，仅持续一毫秒后即关闭。

```sh
uv run --locked pytest -q tests/test_episode.py \
  -k superseded_goals_and_undone_violation
```

该测试被判定为失败，这正是正确的判定结果，因此 pytest 显示通过。

下一步：[系统接入](connect.md)。
