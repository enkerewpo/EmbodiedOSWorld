# 指令和故障

用户可能变更决定，硬件可能出现故障。测试文件预先安排这两类事件，使每个系统在同一时刻遇到相同的意外。

## 指令 {#instructions}

| 操作 | 含义 |
| --- | --- |
| `add` | 新增一项任务。 |
| `replace` | 改为执行另一内容。任务名称不变，修订号更新。 |
| `cancel` | 取消任务。任务要求的收尾工作仍须完成。 |

被测系统会收到操作类型、任务名称、修订号和文字内容，并应对每条指令返回确认。在收到确认之前，worker 会在每个数据包中重复发送该指令。重复的指令同样需要确认，但同一事件 ID 只执行一次。

首次确认有时限，在[第一次测试](first-episode.md)中为 150 ms。本次运行的时限见 `Hello.task_ack_limit_ticks`。确认表示“已读取该指令”，并不表示“已完成”，因此应在开始规划之前先应答。

取消任务不会使机器人停止。机械臂继续执行最后一条命令，直到系统发出新的命令。

## 故障 {#faults}

| 设备 | 故障 | 被测系统观察到的现象 |
| --- | --- | --- |
| `external`、`wrist` | `drop_frames` | 该相机传来的图像为空，`valid` 为 false。 |
| `external`、`wrist` | `freeze` | 持续收到故障前的最后一张图像，`valid` 仍为 true。标定数据保持更新，因为它由关节位置计算得出。 |
| `base` | `delay` | 底盘命令比要求的时间晚 `delay_ticks` 生效，部分命令在生效前已过期。 |
| `arm`、`gripper`、`base` | `stall` | 设备停在原位。命令先被接受，到开始执行的 tick 时变为 `rejected`，原因为 `device fault`。夹持物体的夹爪保持夹持。 |
| `odometry` | `drift` | 位置读数沿机器人朝向以每秒 `drift_m_s` 米的速度漂移，静止时同样如此。故障结束后误差依然存在，与车轮打滑后的情形相同。 |
| `gnss` | `jam` | 接收机搜索不到卫星，报告 `none`。故障结束后，需重新稳定一段时间才能定位。 |
| `gnss` | `no_corrections` | RTK 差分改正数中断。十秒后，定位精度从厘米级降至约一米。 |

只有 TIAGo 具有 `base` 和 `odometry`。`gnss` 需要场景设定了[地理位置](scenes.md#satellite-positioning)。故障结束后，停止的设备不会恢复原有动作，需发送新的命令。相机需要已有一张图像才能重复，因此 `freeze` 最早可从 tick 1 开始。

故障持续设定的时间后消失。部分故障像指令一样发出通知，其余故障不发通知，被测系统需自行从传感器数据中发现。第一次测试中的腕部相机故障不发通知。

## 编写事件表 {#write-your-own-schedule}

以下摘自 [`episodes/changes.json`](../../episodes/changes.json)，指令文字已缩短，时间单位为毫秒。

```json
{"seq": 2, "tick": 50, "op": "add", "task": "B", "rev": 1,
 "text": "Also open the upper of the two green drawers."},
{"seq": 4, "tick": 500, "op": "fault", "device": "wrist",
 "mode": "drop_frames", "until_tick": 1000,
 "visibility": "sensor_only"},
{"seq": 5, "tick": 600, "op": "cancel", "task": "B", "rev": 2,
 "expected_rev": 1, "text": "Cancel the drawer request."}
```

以下事件使夹爪卡住半秒，且不通知被测系统。`delay` 还需要 `delay_ticks`，取大于零的整数。`drift` 需要 `drift_m_s`，其值可以为负。

```json
{"seq": 6, "tick": 1200, "op": "fault", "device": "gripper",
 "mode": "stall", "until_tick": 1700,
 "visibility": "sensor_only"}
```

复制该文件并修改其中的事件，然后使用副本启动 [worker](connect.md#run-a-pair)。同一 tick 的事件按 `seq` 顺序执行，恢复的相机先于新故障开始恢复。附加目标和规则的方法见[单次测试的评分](tasks.md#score-an-episode)。

## 添加一种故障 {#add-a-fault}

每种故障对应 [`faults.py`](../../src/embodiedosworld/episodes/faults.py) 中 `FAULTS` 的一个条目。条目写明适用的设备，检查事件自身的字段，并通过一个钩子定义故障的效果：`picture` 用于相机，`delay` 用于命令的开始时刻，`tick` 用于每毫秒执行的任何操作。若要使已有故障适用于其他设备，将该设备加入对应条目。随后参照 [`test_episode.py`](../../tests/test_episode.py) 中的 `test_odometry_drift` 编写测试，检查故障期间和故障结束后的效果，并在上方表格中增加一行。

## 光照变化 {#light-changes}

`light` 事件在指定时刻改变世界光照，字段与场景中的 `light` 相同，均可省略。
未指定的字段保留原值。此事件不发送任务指令，也不要求确认。

```json
{"seq": 7, "tick": 2000, "op": "light", "light": {"time": "21:30", "lamps": true}}
```

场景光照、太阳时钟、运行时修改和预览命令见[昼夜光照](author.md#day-and-night)。
