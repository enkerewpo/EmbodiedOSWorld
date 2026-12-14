# 第一次测试

一次测试是一个完整的过程：机器人从已知位置出发，指令在设定的时刻到达，结束时评分。本次测试的仿真时间为 2.6 秒。

```sh
./quickstart
```

该命令启动两个程序。**worker** 运行仿真器并负责评分。**客户端**扮演被测系统，此处为一个[简短脚本](../../examples/minimal_os/client.py)，其预先知道杯子的位置。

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
VALID — PASS
Max lag 0.00 ms (lockstep)
Missed targets none
First violated rule — none
Goal A@2 PASS
```

**VALID** 表示测试本身运行正常。**PASS** 表示机器人达成了目标。`A@2` 为任务 A 的第二个修订，也是结束时唯一仍然有效的任务。

终端还会输出一个目录。请打开其中的两个文件。

- `observer.mp4` 显示运行过程。
- `result.json` 保存评分结果。其他文件见[记录](recording.md)。

若客户端异常退出，请查看上一级目录中的 `client.log`。

## 视频中无法观察到的失败 {#see-a-failure-that-the-video-misses}

worker 在每个仿真步检查规则。以下测试打开已被取消的抽屉，仅持续一毫秒后即关闭。

```sh
uv run --locked pytest -q tests/test_episode.py \
  -k superseded_goals_and_undone_violation
```

该测试被判定为失败，这正是正确的判定结果，因此 pytest 显示通过。

下一步：[系统接入](connect.md)。
