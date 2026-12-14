# 让模型搭建测试

Codex、Claude Code 这样的编程智能体可以在这里搭出一个完整的地方：一条街，一栋多层建筑，它的出入口、电梯和楼梯，以及各个房间里的东西。智能体写一个文本文件，检查命令用日常语言指出错误，智能体再改正。你只要用一句话说明想要什么，不需要打开 3D 编辑器。

```text
Read https://embodiedos.world/AGENTS.md.
Build a library on two stories beside a street, with steps and a ramp
at the entrance, an elevator and stairs. Write a task in which the
robot goes from the street to the kids' room upstairs.
Check the scene, solve the task once and show me the video.
```

<Plate photo="library" alt="街边一座两层的红砖图书馆，门口有台阶和坡道，TIAGo 停在门前" caption="示例中的图书馆。墙、窗、台阶、坡道和楼梯都由房间和门的列表生成" />

在任何文件夹里都可以这样说。智能体用一条命令装好 EmbodiedOSWorld，文件就放在你提问的文件夹里。它需要知道的内容都在 [AGENTS.md](../../AGENTS.md) 里。本页向读者说明同样的步骤。

## 从一句话到一个场景 {#from-a-sentence}

| 步骤 | 智能体做什么 | 命令 | 返回内容 |
| --- | --- | --- | --- |
| 挑选 | 查看有哪些东西可用 | `assets` | 房间和 [64 个积木](blocks.md)，小到杯子，大到整栋建筑，附尺寸和选项 |
| 描述 | 把你的话写成 JSON 文件里的房间、门和家具 | | |
| 检查 | 阅读问题，查看图片，修改文件 | `check` | 用日常语言写出的问题、图片，以及每层楼机器人能走到哪里的地图 |
| 验证 | 写出任务和解法，并实际运行 | `try` | 目标是否达成，附视频 |
| 使用 | 为你的系统写出测试 | `episode` | 测试文件 |

每条命令都输出 JSON。使用时在命令前加上 `uv run eow`。智能体在文件和检查之间反复修改，直到没有问题为止。

## 逐层描述一栋建筑 {#a-building}

积木 `building` 按文字生成建筑。你写明每层有哪些房间，哪些门把它们连起来。下面是一家小诊所，一楼是大堂和药房，楼上有两间诊室。

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "name": "street", "at": [0, 0]},
    {"block": "building", "name": "clinic", "at": [0, 13],
     "options": {
      "rise": 0.34,
      "floors": [
       {"rooms": {
         "lobby": {"x": [-4, 3], "y": [-4, 4.6],
                   "floor": "terrazzo", "windows": ["south"]},
         "pharmacy": {"x": [3, 8], "y": [-4, 4.6],
                      "floor": "tile", "windows": ["east"]}},
        "doors": [
         {"from": "outside", "to": "lobby",
          "kind": "automatic_door", "side": "south"},
         {"from": "lobby", "to": "pharmacy",
          "kind": "hinged_door", "at": -2}]},
       {"rooms": {
         "waiting_room": {"x": [-4, 3], "y": [-1, 4.6],
                          "windows": ["west"]},
         "exam_1": {"x": [-4, 0], "y": [-4, -1],
                    "windows": ["south"]},
         "exam_2": {"x": [0, 3], "y": [-4, -1],
                    "windows": ["south"]}},
        "doors": [
         {"from": "waiting_room", "to": "exam_1",
          "kind": "hinged_door"},
         {"from": "waiting_room", "to": "exam_2",
          "width": 1.2}]}
      ],
      "elevators": [{"at": [-2.7, 3.4]}],
      "stairs": [{"at": [1.6, 2.5]}]
    }},
    {"block": "counter", "name": "reception",
     "on": "clinic:lobby", "at": [-2.4, -1.2]},
    {"block": "desk", "name": "desk",
     "on": "clinic:exam_1", "at": [-1.1, 0], "turn": 90}
  ]
}
```

墙、窗、楼板、屋顶、灯、外墙和门框都由此生成。电梯和楼梯在楼板上的开口、开口周围的护栏，以及门口的台阶和坡道也是。

### 房间 {#rooms}

房间是一个矩形，`x` 和 `y` 写成 `[低, 高]`，单位是米。一栋建筑的所有房间共用一个零点，场景里的 `at` 决定这个零点放在哪里。两个房间共用一条边，就共用一面墙，所以大堂到 `x` 为 3 处结束，药房从那里开始。

- `floor` 可以是 `wood`、`tile`、`paving`、`terrazzo`、`concrete` 或 `carpet`。
- `windows` 列出哪几面外墙有窗：`north`（+y）、`south`、`east`（+x）和 `west`。
- 各层的轮廓可以不同。上面没有房间的地方就是屋顶。
- `rise` 让一个房间比本层其他地方高或低，单位是米。用写了 `width` 的 `open` 门通向它，门较低的一侧会自动生成台阶和坡道。
- L 形房间写成两个房间，中间用一个不写 `width` 的 `open` 门连接，这样两者之间就没有墙。

### 门和出入口 {#doors}

一扇门连接两个房间，或者连接 `outside` 和一个房间。不写 `at` 时，门在两者共用的那面墙的正中。`at` 是沿着这面墙的一个数，也就是 `x` 或 `y`。

| `kind` | 说明 |
| --- | --- |
| `open` | 中间没有墙。写了 `width` 就是一个带门框的门洞。这是默认值 |
| `hinged_door` | 用把手打开，朝 `to` 写的房间里开。`width` 默认为 0.94 m |
| `sliding_door` | 玻璃门，用手拉开 |
| `automatic_door` | 玻璃门，机器人或物体靠近时打开。写了 `"badge": true` 就带读卡器，从 `from` 一侧只有按下读卡器的绿色按钮才会开门，出来的人不需要刷卡 |

如果房间有好几面外墙，通向室外的门还要写 `side`。一栋建筑可以有任意多个出入口。`rise` 让一楼地面高出街道，这个例子里是 0.34 m。这样每个出入口都会有一个平台，带台阶和坡度为 1:12 的坡道。`"ramp": "west"` 指定坡道的方向，`"ramp": "none"` 表示不要坡道。

### 电梯、楼梯和扶梯 {#elevators-and-stairs}

`elevators`、`stairs` 和 `escalators` 属于整栋建筑，因为它们连接不同的楼层。`at` 是它们的中心，`turn` 决定人从哪一侧进入：0 是南侧，90 是东侧。电梯占 2.1 × 2.1 m。层高 3.4 m 时，中间带休息平台的楼梯占 2.35 × 3.95 m。同样层高的扶梯占 1.4 × 7.9 m。它们在经过的每一层都必须完整地位于一个房间内，前方至少留 1 m 空间。

电梯和楼梯默认通往所有楼层，`stories` 可以限定范围：写了 `"stories": [1, 3]` 的电梯经过二楼时不停，那里也没有门。扶梯总是连接相邻的两层，例如 `"stories": [1, 2]`。它默认向上运行，写 `"up": false` 则向下。

```json
{"elevators": [{"at": [-2, 4.5], "stories": [1, 3]}],
 "stairs": [{"at": [2, 3.5], "stories": [2, 3]}],
 "escalators": [{"at": [-5.4, 0], "stories": [1, 2]},
                {"at": [-7, 0], "stories": [1, 2], "up": false}]}
```

<Plate photo="station" alt="大厅里有两部扶梯，其中一部载着机器狗，还有电梯、带读卡器的玻璃门，以及通向较高房间的台阶和坡道" caption="扶梯、电梯、带读卡器的门，以及地面较高的房间" />

`story` 设定层高。对于电梯，`start` 是它等候的楼层，`hold` 是门保持打开的秒数。

### 从街道走到每个房间 {#routes}

把建筑放在 `road` 旁边，出入口朝向人行道。`check` 会分别为轮式机器人和腿式机器人寻找从起点到每个房间的路线。轮式机器人需要坡道和电梯，腿式机器人还可以走台阶、楼梯和扶梯。带读卡器的门按可以通过计算，因为机器人能按下按钮。谁都到不了的房间算作问题。只有腿式机器人能到的房间会写成提示，因为你可能就想这样设计。

<Plate photo="library-map" alt="图书馆二楼的地图，轮式和腿式机器人都能到的地方是绿色，楼梯上是黄色，图上有墙、房间名称和以米为单位的刻度" caption="检查命令画出的地图之一，图书馆二楼" />

### 家具 {#furniture}

房间是有名称的位置，例如 `clinic:lobby`。写了 `"on": "clinic:lobby"`，`at` 就从这个房间的中心算起。任务里也用同样的名称：`(in_region ?agent.n.01_1 ?clinic:exam_1)`。

<div class="catalog pair">

<Plate photo="library-1" alt="去掉上层的图书馆：阅览室、大堂、咖啡厅、走廊、楼梯间和工作室，各自标着名称" caption="示例的一楼" />

<Plate photo="library-2" alt="图书馆的上层：儿童室、楼梯口、走廊、两间自习室和一间会议室，各自标着名称" caption="二楼" />

</div>

[`examples/town_library`](../../examples/town_library) 包含完整的场景，有街道、树和家具，还有一个任务和它的解法。如果不需要自己设计房间，可以直接用 `office`，这是一栋带家具的现成建筑。

## 单个房间 {#the-scene}

如果只在桌边操作，机器人周围有一个房间就够了。`room` 的写法与建筑里的房间相同。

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

<div class="catalog pair">

<Plate clip="build" alt="书房一步步搭起来：墙、沙发、书架和物品依次出现，碰到墙的扶手椅变红，然后挪开" caption="逐条展示 examples/studio 的场景文件，其中扶手椅一开始离墙太近" />

<Plate clip="solve" alt="Panda 把蓝色和黄色方块放进木盒，红色马克杯留在原处，三条目标依次打勾" caption="它的解法，2.4 倍速，目标达成一条就勾上一条" />

</div>

## 检查 {#the-check}

`check` 先读文件，一次列出里面的全部错误。然后搭好场景，让它静置一秒，再检查一遍。每条提示都说明错在哪里，能给出改法时也会写上。

```text
there is a gap of 0.20 m between lobby and pharmacy on story 1. Walls need
  no room of their own, so give both rooms the same coordinate there
elevator takes 2.10 by 2.10 m around [2.6, 3] on every story and must stand
  inside one room. On story 1 it cuts the walls of lobby and pharmacy.
  Try "at": [1.88, 3.00]
no robot can get from its start to clinic:pharmacy. The way ends near
  [3.0, 13.4]. Look for a missing door or for something that stands in the way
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
uv run eow check \
  examples/studio/scene.json \
  --task examples/studio/tidy.bddl --output out/studio
uv run eow try \
  examples/studio/scene.json examples/studio/tidy.bddl \
  examples/studio/solve.py --output out/studio
```

然后用你自己的系统[运行这个测试](connect.md#run-a-pair)。记录里保存了一份场景，所以可以在另一台机器上回放。
