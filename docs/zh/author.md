# 让模型搭建测试

Codex、Claude Code 这样的编程智能体可以在这里搭一个新房间，用[积木](blocks.md)布置好，用 BDDL 写出任务，然后运行。你只要用一句话说明想要什么测试，不需要打开 3D 编辑器。

```text
Read AGENTS.md. Build a small study with a window, and a task in which
the robot tidies two blocks into a basket without moving the mug.
Check the scene, solve the task once and show me the video.
```

<div class="catalog pair">

<Plate clip="build" alt="书房一步步搭起来：墙、沙发、书架和物品依次出现，碰到墙的扶手椅变红，然后挪开" caption="逐条展示示例的场景文件，其中扶手椅一开始离墙太近" />

<Plate clip="solve" alt="Panda 把蓝色和黄色方块放进木盒，红色马克杯留在原处，三条目标依次打勾" caption="示例的解法，2.4 倍速，目标达成一条就勾上一条" />

</div>

智能体需要知道的内容都在 [AGENTS.md](../../AGENTS.md) 里。本页向读者说明同样的步骤。

## 智能体使用的命令 {#what-the-agent-works-with}

| 步骤 | 命令 | 返回内容 |
| --- | --- | --- |
| 挑选 | `assets` | 可用的房间和 [63 个积木](blocks.md)，小到杯子，大到办公楼，附尺寸和可放置的表面 |
| 搭建 | `check` | 用日常语言写出的问题、两张图片和一张平面图 |
| 验证 | `try` | 解法是否达成目标，附视频 |
| 使用 | `episode` | 用来评测你的系统的测试文件 |

每条命令都输出 JSON。使用时在命令前加上 `uv run python -m embodiedosworld.author`。

## 场景 {#the-scene}

场景文件写明房间和里面的积木。下面这些内容就够描述一个带窗户、沙发和蓝色方块的房间。

```json
{
  "schema": "scene.v1",
  "room": {"x": [-2.6, 3.2], "y": [-2.6, 2.8],
           "floor": "wood", "windows": ["east"]},
  "blocks": [
    {"block": "sofa", "name": "sofa.n.01_1",
     "at": [1.5, -2.05], "turn": 180},
    {"block": "cube", "name": "block.n.01_1",
     "on": "table.n.02_1", "at": [0.06, -0.22],
     "options": {"color": "blue"}}
  ]
}
```

- 机器人站在 `[0, 0]`，面向 `+x` 方向，也就是东墙。它的工作台 `table.n.02_1` 始终存在。
- 长度单位是米，`turn` 的单位是度。0 度时积木朝南，即 `-y` 方向。
- 写了 `on` 时，`at` 从那个表面的中心算起。
- 把 `room` 换成 `"base": "apartment"`，就可以从 EmbodiedOSWorld 自带的房间开始搭建。也可以填 `patio`、`connected` 和 `kitchen`。

## 检查 {#the-check}

`check` 搭好场景，让它静置一秒，然后查找错误。下面是编写本页示例时真实出现过的提示。

```text
bookcase_3 overlaps a wall by 18 cm. Move it.
armchair_7 overlaps a wall by 2 cm. Move it.
```

它还会报告这些问题：物体一开始就互相嵌入或会翻倒，门打不开，名称不存在，初始条件不成立，目标一开始就已达成。对于固定的机械臂，它会说明夹爪能从上方够到哪些物体。

## 任务 {#the-task}

目标用 [BDDL](tasks.md#how-a-task-is-written) 编写，其中的名称与场景文件一致。

```lisp
(:goal (and
    (forall (?block.n.01 - block.n.01)
        (inside ?block.n.01 ?basket.n.01_1))
    (ontop ?mug.n.04_1 ?table.n.02_1)
))
```

## 证明任务可解 {#the-proof}

谁都完不成的任务不能用来测试。所以智能体还要写一个解法，并实际运行。

```python
def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]
    block = where("block.n.01_1")
    sim.arm.move_tcp(block + [0, 0, .15], down)
    sim.arm.move_tcp(block, down)
    sim.gripper.close()
```

`solve` 返回后，目标必须继续成立 200 ms，`try` 才算通过。解法可以读取物体的真实位置，之后接受测试的系统不能。

## 画面效果 {#how-it-looks}

新房间使用的材质和渲染器与自带房间相同。在装有 GPU 和 Blender 的 Linux 机器上，拍第一张相机图像时会计算房间里的光照并存下来，这间书房用了一分半钟。没有 Blender 时，天花板是暗的，光照也比较平。各种选择见[渲染](rendering.md)。

## 完整示例 {#example}

[examples/studio](../../examples/studio) 包含场景、任务、解法和测试文件各一个。下面两条命令先检查场景，再求解任务。

```sh
uv run python -m embodiedosworld.author check \
  examples/studio/scene.json \
  --task examples/studio/tidy.bddl --output out/studio
uv run python -m embodiedosworld.author try \
  examples/studio/scene.json examples/studio/tidy.bddl \
  examples/studio/solve.py --output out/studio
```

然后用你自己的系统[运行这个测试](connect.md#run-a-pair)。记录里保存了一份场景，所以可以在另一台机器上回放。
