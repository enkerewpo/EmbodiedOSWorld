# 任务和评分

任务写明结束时应当成立的条件，例如瓶子直立在冰箱里，冰箱门关着。你的系统收到的指令是普通文字。worker 用仿真器里的真实位置检查结果，你的系统看不到这些位置。

**任务由你来写。** 场景、机器人和条件都可以任意组合。下面是几个示例，每个都附带能跑通的解法，证明任务确实做得到。

## 示例任务 {#the-tasks}

<div class="catalog">

<Plate title="上到三楼" clip="exit" alt="电梯门打开，TIAGo 开出来" caption="从街上出发，轮式机器人只能坐电梯上去" />

<Plate title="打开 7 号快递柜" clip="locker" alt="TIAGo 按下按键，7 号柜门弹开" caption="等绿灯，过马路，按对按键" />

<Plate title="及时停下传送带" clip="stop" alt="TIAGo 按下传送带的停止按钮" caption="赶在东西掉下去之前" />

<Plate title="叠放两个杯子" clip="stack" alt="UR5e 把一个杯子叠到另一个上" caption="一个叠在另一个上，都直立，夹爪已松开" />

<Plate title="倒水" clip="pour" alt="Panda 倾斜橙色马克杯，水流进蓝色的碗" caption="至少 80% 的水进入碗中" />

<Plate title="存放瓶子" clip="fridge" alt="Panda 把瓶子放进打开的冰箱" caption="直立在冰箱里，门关好" />

</div>

| 任务文件 | 机器人要做什么 |
| --- | --- |
| [lift_cup](../../tasks/lift_cup.bddl) | 拿住杯子，保持直立，离桌面至少 6 cm。 |
| [move_mug](../../tasks/move_mug.bddl) | 把马克杯直立放在桌上，位于碗旁边。 |
| [open_drawer](../../tasks/open_drawer.bddl) | 把上层抽屉拉开到行程的至少 80%。 |
| [open_fridge](../../tasks/open_fridge.bddl) | 把冰箱门打开到行程的至少 80%。 |
| [in_bowl](../../tasks/in_bowl.bddl) | 把杯子直立放进碗里，然后松手。 |
| [contain_block](../../tasks/contain_block.bddl) | 把方块放进碗里，任何部分都不露出来。 |
| [stow_bottle](../../tasks/stow_bottle.bddl) | 把瓶子直立放进冰箱，然后关门。 |
| [pour_water](../../tasks/pour_water.bddl) | 把至少 80% 的水倒进碗里，碗留在桌上。 |
| [showcase_stack](../../tasks/showcase_stack.bddl) | 叠放两个杯子，上下顺序不限。 |
| [deliver_block](../../tasks/scenes/deliver_block.bddl) | 把方块送到室外的桌子上，然后回到室内。 |
| [third_floor](../../examples/street/third_floor.bddl) | 从街上走到三楼。 |
| [parcel](../../examples/street/parcel.bddl) | 绿灯时过马路，打开快递柜的 7 号门。 |
| [stop_line](../../examples/factory/stop_line.bddl) | 在三个方块掉下去之前停下传送带。 |

## 任务怎样编写 {#how-a-task-is-written}

目标用 [BDDL](https://pypi.org/project/bddl/3.6.0/) 编写，这是 BEHAVIOR 基准使用的语言。下面是 `open_drawer` 的目标。

```lisp
(:goal (and
    (open ?cabinet.n.01_1)
))
```

`cabinet.n.01_1` 是一个抽屉的名称。与 BEHAVIOR 一样，名称取自 WordNet，末尾带编号。

能运行的东西会报告自己的状态，任务也可以对状态提要求。下面是 `stop_line` 的目标。

```lisp
(:goal (and
    (state ?line running false)
    (ontop ?block.n.01_1 ?line:belt)
    (ontop ?block.n.01_2 ?line:belt)
    (ontop ?block.n.01_3 ?line:belt)
))
```

连同解法一起试一下：

```sh
uv run eow try examples/factory/scene.json examples/factory/stop_line.bddl examples/factory/stop_line.py
```

条件可以用 `and`、`or`、`not` 和量词组合。`open`、`ontop`、`upright` 等谓词具体按多少毫米、多少度判断，见[谓词列表](predicates.md)。

你可以用 Python 检查一个目标。抽屉一开始是关着的，所以下面的程序打印 `False`。它需要[精简厨房](setup.md#more-examples)。

```python
from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True, particles=8) as sim:
    sim.step(400)
    goal = load_task("tasks/open_drawer.bddl")
    print(goal(Predicates(sim)))
```

要编写自己的任务，可以[让模型搭建测试](author.md)。

## 一次测试怎样评分 {#score-an-episode}

测试文件把每条指令对应到一个目标，还可以加上过程中必须遵守的规则。以下条件全部满足，测试才算通过。

1. 结束时仍然有效的每个任务都达成目标。目标要持续成立一段时间，通常是 200 ms，所以正在倒下的杯子不算。
2. 每一个仿真步都没有违反规则。
3. 每条指令都按时得到确认。

| 规则 | 含义 | 例子 |
| --- | --- | --- |
| `always` | 每一步都必须成立 | 杯子里的水不能洒出来。 |
| `forbid` | 某个事件之后不得成立 | 取消开抽屉的任务后，不得打开抽屉。 |
| `require` | 必须在截止时间前成立 | 在 200 ms 内关上抽屉。 |

声称任务已经完成不会得分，评分只看房间的实际状态。失败原因在哪里查，见[记录](recording.md)。

评分本身也有测试：一些脚本机器人正确完成任务，另一些故意犯一个错误，例如短暂洒水。用 `uv run scripts/check_tasks.py` 运行它们。

::: details 来源和 BDDL 许可证
`move_mug`、`stow_bottle` 和 `pour_water` 改编自 BEHAVIOR 活动 `setting_the_table`、`putting_food_in_fridge` 和 `pouring_water_in_a_glass` 中的关系。布局和阈值由我们设定。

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
