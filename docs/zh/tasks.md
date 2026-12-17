# 任务和评分

任务说明结束时应当成立的条件，例如瓶子直立在冰箱中且冰箱门已关闭。被测系统收到的指令为普通文本。worker 依据仿真器中的真实位置检查结果，被测系统无法获得这些位置。

**任务由用户编写。** 场景、机器人和条件均可任意组合。以下为附带可行解法的示例，用以说明这些任务可以完成。

## 示例任务 {#the-tasks}

<div class="catalog">

<Plate title="上到三楼" clip="exit" alt="电梯门打开，TIAGo 驶出" caption="从街道出发。对轮式机器人而言，只有电梯可以到达三楼" />

<Plate title="打开 7 号快递柜" clip="locker" alt="TIAGo 按下按键，快递柜的 7 号柜门弹开" caption="等待绿灯，过马路，按下正确的按键" />

<Plate title="及时停下传送带" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="在任何物体从传送带上掉落之前" />

<Plate title="叠放两个杯子" clip="stack" alt="UR5e 将一个杯子叠放在另一个杯子上" caption="两个杯子均直立，夹爪已松开，一个叠在另一个上" />

<Plate title="倒水" clip="pour" alt="Panda 倾斜橙色马克杯，水流入蓝色的碗" caption="至少 80% 的水进入碗中" />

<Plate title="存放瓶子" clip="fridge" alt="Panda 将瓶子放入打开的冰箱" caption="瓶子直立在冰箱中，门已关闭" />

</div>

| 任务文件 | 机器人需要完成的操作 |
| --- | --- |
| [lift_cup](../../tasks/lift_cup.bddl) | 夹持杯子并保持直立，距桌面至少 6 cm。 |
| [move_mug](../../tasks/move_mug.bddl) | 将马克杯直立放置在桌面上，位于碗旁边。 |
| [open_drawer](../../tasks/open_drawer.bddl) | 将上层抽屉拉开至行程的至少 80%。 |
| [open_fridge](../../tasks/open_fridge.bddl) | 将冰箱门打开至行程的至少 80%。 |
| [in_bowl](../../tasks/in_bowl.bddl) | 将杯子直立放入碗中并松开。 |
| [contain_block](../../tasks/contain_block.bddl) | 将方块放入碗中，任何部分均不露出。 |
| [stow_bottle](../../tasks/stow_bottle.bddl) | 将瓶子直立放入冰箱并关门。 |
| [pour_water](../../tasks/pour_water.bddl) | 将至少 80% 的水倒入碗中，并将碗留在桌面上。 |
| [showcase_stack](../../tasks/showcase_stack.bddl) | 叠放两个杯子，上下顺序不限。 |
| [deliver_block](../../tasks/scenes/deliver_block.bddl) | 将方块送到室外的桌子上，然后返回室内。 |
| [third_floor](../../examples/street/third_floor.bddl) | 从街道前往三楼。 |
| [parcel](../../examples/street/parcel.bddl) | 在绿灯时过马路，并打开快递柜的 7 号门。 |
| [stop_line](../../examples/factory/stop_line.bddl) | 在三个方块中的任何一个掉落之前停下传送带。 |

## 任务的编写方法 {#how-a-task-is-written}

目标使用 [BDDL](https://pypi.org/project/bddl/3.6.0/) 编写，该语言来自 BEHAVIOR 基准。以下为 `open_drawer` 的目标。

```lisp
(:goal (and
    (open ?cabinet.n.01_1)
))
```

`cabinet.n.01_1` 为一个抽屉的名称。与 BEHAVIOR 相同，名称取自 WordNet，末尾带有编号。

可运行的对象会报告自身状态，因此任务也可以对状态提出要求。以下为 `stop_line` 的目标。

```lisp
(:goal (and
    (state ?line running false)
    (ontop ?block.n.01_1 ?line:belt)
    (ontop ?block.n.01_2 ?line:belt)
    (ontop ?block.n.01_3 ?line:belt)
))
```

连同其解法一并运行：

```sh
eosworld try examples/factory/scene.json examples/factory/stop_line.bddl examples/factory/stop_line.py
```

条件可使用 `and`、`or`、`not` 和量词组合。`open`、`ontop`、`upright` 等谓词按多少毫米、多少度判定，见[谓词列表](predicates.md)。

目标也可以在 Python 中检查。抽屉初始为关闭状态，因此以下程序输出 `False`。该程序需要[精简厨房](setup.md#more-examples)。

```python
from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True, particles=8) as sim:
    sim.step(400)
    goal = load_task("tasks/open_drawer.bddl")
    print(goal(Predicates(sim)))
```

如需编写自己的任务，可[由模型构建测试](author.md)。

## 测试的评分方法 {#score-an-episode}

测试文件将每条指令对应到一个目标，并可添加过程中必须遵守的规则。以下条件全部满足时，测试通过。

1. 结束时仍然有效的每个任务均达成其目标。目标须持续成立一段时间，通常为 200 ms，因此正在倾倒的杯子不计入。
2. 每个仿真步均未违反规则。
3. 每条指令均按时得到确认。

| 规则 | 含义 | 示例 |
| --- | --- | --- |
| `always` | 每一步都必须成立 | 不得洒出杯中的水。 |
| `forbid` | 某事件之后不得成立 | 抽屉任务被取消后，不得打开抽屉。 |
| `require` | 截止时间前（含截止时刻）至少成立一次 | 在 200 ms 内关上抽屉。 |

在 `require` 规则中添加 `"maintain": true`，可在首次满足后继续检查，直至最后一个 tick。例如，[第一个测试](../../episodes/changes.json)要求抽屉在任务取消后 200 ms 内关上并保持关闭。若取消时抽屉已经关闭，即使短暂半开也判为失败：此时抽屉虽未达到 `open` 的阈值，但已不再处于 `closed` 状态。不加 `maintain` 时，在截止时间前满足一次即可。

声称任务已完成不会得分，评分仅依据房间的实际状态。失败原因的查找方法见[记录](recording.md)。

评分本身通过脚本机器人进行测试：一部分机器人正确完成任务，另一部分故意犯一个错误，例如短暂洒水。使用 `eosworld run scripts/check_tasks.py` 运行这些测试。

::: details 来源和 BDDL 许可证
`move_mug`、`stow_bottle` 和 `pour_water` 改编自 BEHAVIOR 活动 `setting_the_table`、`putting_food_in_fridge` 和 `pouring_water_in_a_glass` 中的关系。布局和阈值为本项目自行设定。

BDDL 活动定义按 [MIT 许可证](https://github.com/StanfordVL/bddl/blob/master/LICENSE)发布。

MIT License

Copyright (c) 2021 Stanford Vision and Learning Lab

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
:::
