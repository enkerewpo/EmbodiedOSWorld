# 指令和故障

人会改主意，硬件会出故障。测试文件预先排好这两类事件，让每个系统在同一时刻遇到同样的意外。

## 指令 {#instructions}

| 操作 | 用户的意思 |
| --- | --- |
| `add` | 有一个新任务。 |
| `replace` | 改做这件事。任务名称不变，修订号更新。 |
| `cancel` | 不用做了。任务要求的收尾工作仍然要完成。 |

你的系统会收到操作类型、任务名称、修订号和文字内容，并且应当对每条指令发回确认。在收到确认之前，worker 会在每个数据包里重复发送这条指令。重复的指令也要确认，但同一个事件 ID 只执行一次。

首次确认有时限，在[第一次测试](first-episode.md)里是 150 ms。你这次运行的时限写在 `Hello.task_ack_limit_ticks` 里。确认的意思是“我已经读到”，不是“我已经做完”，所以先应答，再开始规划。

取消任务不会让机器人停下。机械臂会继续执行最后一条命令，直到你的系统发出新的命令。

## 故障 {#faults}

| 设备 | 故障 | 你的系统会看到什么 |
| --- | --- | --- |
| `external`、`wrist` | `drop_frames` | 该相机送来的图像是空的，`valid` 为 false。 |
| `external`、`wrist` | `freeze` | 一直收到故障前的最后一张图像，`valid` 仍为 true。标定数据照常更新，因为它由关节位置算出。 |
| `base` | `delay` | 底盘命令比要求的时间晚 `delay_ticks` 生效，有些命令还没执行就已过期。 |
| `arm`、`gripper`、`base` | `stall` | 设备停在原处。命令先被接受，到开始执行的 tick 时变为 `rejected`，原因是 `device fault`。夹着物体的夹爪不会松开。 |
| `odometry` | `drift` | 位置读数沿机器人朝向以每秒 `drift_m_s` 米的速度漂移，静止时也一样。故障结束后误差仍然存在，与车轮打滑后的情况相同。 |
| `gnss` | `jam` | 接收机看不到卫星，报告 `none`。故障结束后，它要重新稳定一段时间才能定位。 |
| `gnss` | `no_corrections` | RTK 差分数据中断。十秒后，定位精度从厘米级降到一米左右。 |

只有 TIAGo 有 `base` 和 `odometry`。`gnss` 只能用在[设定了地理位置](scenes.md#satellite-positioning)的场景里。故障结束后，停住的设备不会继续原来的动作，需要发送新的命令。相机要先有一张图像才能重复，所以 `freeze` 最早从 tick 1 开始。

故障持续设定的时间，然后消失。有些故障会像指令一样发出通知，另一些不通知，你的系统要自己从传感器数据里发现。第一次测试里的腕部相机故障就没有通知。

## 编写自己的事件表 {#write-your-own-schedule}

下面摘自 [`episodes/changes.json`](../../episodes/changes.json)，指令文字有删减，时间单位是毫秒。

```json
{"seq": 2, "tick": 50, "op": "add", "task": "B", "rev": 1,
 "text": "Also open the upper of the two green drawers."},
{"seq": 4, "tick": 500, "op": "fault", "device": "wrist",
 "mode": "drop_frames", "until_tick": 1000,
 "visibility": "sensor_only"},
{"seq": 5, "tick": 600, "op": "cancel", "task": "B", "rev": 2,
 "expected_rev": 1, "text": "Cancel the drawer request."}
```

下面的事件让夹爪卡住半秒，并且不通知你的系统。`delay` 还需要 `delay_ticks`，取大于零的整数。`drift` 需要 `drift_m_s`，可以是负数。

```json
{"seq": 6, "tick": 1200, "op": "fault", "device": "gripper",
 "mode": "stall", "until_tick": 1700,
 "visibility": "sensor_only"}
```

复制这个文件，修改其中的事件，再用你的文件启动 [worker](connect.md#run-a-pair)。同一 tick 的事件按 `seq` 顺序执行。如果相机恰好在这一刻恢复，先恢复，再开始新的故障。怎样附加目标和规则，见[一次测试怎样评分](tasks.md#score-an-episode)。

## 添加一种故障 {#add-a-fault}

每种故障都是 [`faults.py`](../../src/embodiedosworld/episodes/faults.py) 中 `FAULTS` 的一个条目。条目写明适用的设备，检查事件自己的字段，并通过一个钩子函数定义故障的效果：`picture` 用于相机，`delay` 用于推迟命令的开始时间，`tick` 用于每毫秒都要执行的操作。要让已有的故障适用于另一种设备，把设备加进对应条目即可。然后仿照 [`test_episode.py`](../../tests/test_episode.py) 里的 `test_odometry_drift` 写一个测试，它检查故障期间和故障结束后的效果。最后在上面的表格里加一行。
