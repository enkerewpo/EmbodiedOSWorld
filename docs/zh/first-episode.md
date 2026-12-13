# 第一次测试

一次测试有完整的开始和结束：机器人从已知位置出发，指令在设定的时刻到达，结束时评分。这次测试的仿真时间是 2.6 秒。

```sh
./quickstart
```

这条命令启动两个程序。**worker** 运行仿真器并负责评分。**客户端**扮演你的系统，这里用的是一个[短脚本](../../examples/minimal_os/client.py)，它事先知道杯子在哪里。

## 机器人会收到什么 {#what-the-robot-is-told}

| 时间 | 事件 |
| --- | --- |
| 0 ms | 任务 A：把马克杯放到碗旁边。 |
| 50 ms | 任务 B：另外，打开上层抽屉。 |
| 100 ms | 任务 A 变更：不用管马克杯了，改为拿起橙色杯子。 |
| 500 ms | 腕部相机停止发送图像，1,000 ms 时恢复。 |
| 600 ms | 任务 B 取消，抽屉应保持关闭。 |

客户端放弃原来对马克杯和抽屉的安排，转而拿起橙色杯子。要通过测试，杯子在最后 200 ms 内必须保持直立、夹在夹爪里，并且离桌面至少 6 cm。任何时刻洒水都算失败。

## 应该看到的结果 {#what-you-should-see}

```text
VALID — PASS
Max lag 0.00 ms (lockstep)
Missed targets none
First violated rule — none
Goal A@2 PASS
```

**VALID** 表示测试本身运行正常。**PASS** 表示机器人达成了目标。`A@2` 是任务 A 的第二个版本，也是结束时唯一仍然有效的任务。

终端还会打印输出目录。先看这两个文件。

- `observer.mp4` 是运行过程的视频。
- `result.json` 是评分结果。其他文件见[记录](recording.md)。

如果客户端崩溃了，查看上一级目录里的 `client.log`。

## 视频里看不到的失败 {#see-a-failure-that-the-video-misses}

worker 在每个仿真步都检查规则。下面的测试把已经取消的抽屉打开，只开一毫秒就关上。

```sh
uv run --locked pytest -q tests/test_episode.py \
  -k superseded_goals_and_undone_violation
```

这次运行会被判为失败。这正是应有的判定，所以 pytest 显示测试通过。

下一步，[接入你自己的系统](connect.md)。
