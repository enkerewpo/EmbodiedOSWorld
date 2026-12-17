# 由模型构建测试

Codex、Claude Code 等编程智能体可以在此构建完整的场所：街道，多层建筑及其出入口、电梯和楼梯，以及各房间内的陈设。智能体编写一个文本文件，检查命令以平实的语言指出错误，智能体据此修改。用户只需用一句话说明需求，无需打开 3D 编辑器。

```text
Read https://embodiedos.world/AGENTS.md.
Build a library on two stories beside a street, with steps and a ramp
at the entrance, an elevator and stairs. Write a task in which the
robot goes from the street to the kids' room upstairs.
Check the scene, solve the task once and show me the video.
```

<Plate photo="library" alt="街边一座两层的红砖图书馆，门口有台阶和坡道，TIAGo 停在门前" caption="示例中的图书馆。墙、窗、台阶、坡道和楼梯均由房间和门的列表生成" />

在任意文件夹中均可进行。智能体通过一条命令安装 EmbodiedOSWorld，并将文件保存在用户指定的位置。所需的全部信息见 [AGENTS.md](../../AGENTS.md)。本页面向读者说明同样的步骤。

## 从一句话到一个场所 {#from-a-sentence}

| 步骤 | 智能体的操作 | 命令 | 返回内容 |
| --- | --- | --- | --- |
| 选择 | 查询可用的内容 | `assets` | 房间和 [64 个积木](blocks.md)，小至杯子，大至整栋建筑，附尺寸和选项 |
| 描述 | 将用户的一句话转换为 JSON 文件中的房间、门和家具 | | |
| 检查 | 阅读问题，查看图片，修改文件 | `check` | 以平实语言写出的问题、图片，以及每层楼中机器人可到达位置的地图 |
| 验证 | 编写任务和解法并运行 | `try` | 目标是否达成，并附视频 |
| 使用 | 为被测系统编写测试 | `episode` | 测试文件 |

每条命令均输出 JSON。使用时在命令前添加 `uv run eow`。智能体在文件和检查之间反复修改，直至没有需要修正的问题。

## 逐层描述建筑 {#a-building}

积木 `building` 依据文字生成建筑。描述中写明每层有哪些房间，以及哪些门将它们相连。以下为一家小型诊所，一楼为大堂和药房，楼上有两间诊室。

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

墙、窗、楼板、屋顶、灯、外墙及其门框均由此生成。电梯和楼梯在楼板上的开口、开口周围的护栏，以及入口处的台阶和坡道也同样生成。

### 房间 {#rooms}

房间为矩形，`x` 和 `y` 写作 `[低, 高]`，单位为米。同一栋建筑的所有房间共用一个零点，该零点由 `at` 确定在场景中的位置。共用一条边的房间共用一面墙，因此大堂止于 `x` 为 3 处，药房自该处开始。

- `floor` 可取 `wood`、`tile`、`paving`、`terrazzo`、`concrete` 或 `carpet`。
- `windows` 列出开窗的外墙：`north`（+y）、`south`、`east`（+x）和 `west`。
- 各层的轮廓可以不同。上方无房间之处为屋顶。
- `rise` 使房间比本层其他部分更高或更低，单位为米。通过写有 `width` 的 `open` 门进入该房间，门的较低一侧生成台阶和坡道。
- L 形房间由两个房间构成，二者之间以不写 `width` 的 `open` 门相连，此时两者之间没有墙。

### 门与出入口 {#doors}

一扇门连接两个房间，或连接 `outside` 与一个房间。不写 `at` 时，门位于两个房间共用的墙的正中。`at` 为沿该墙的一个数值，即 `x` 或 `y`。

| `kind` | 说明 |
| --- | --- |
| `open` | 完全没有墙，写有 `width` 时为带门框的门洞。这是默认值 |
| `hinged_door` | 通过把手开启，向 `to` 所指的房间内摆动。除非另行指定，`width` 为 0.94 m |
| `sliding_door` | 玻璃门，手动拉开 |
| `automatic_door` | 玻璃门，机器人或物体靠近时开启。写有 `"badge": true` 时配有读卡器，从 `from` 一侧仅按下其绿色按钮才能开门。离开的人无需刷卡 |

如果房间有多面外墙，通向室外的门还须写明 `side`。一栋建筑可有任意数量的出入口。`rise` 使一楼地面高出街道，本例中为 0.34 m。此时每个出入口均生成一个平台，带台阶和坡度为 1:12 的坡道。`"ramp": "west"` 指定坡道方向，`"ramp": "none"` 表示不生成坡道。

### 电梯、楼梯和扶梯 {#elevators-and-stairs}

`elevators`、`stairs` 和 `escalators` 属于整栋建筑，因为它们连接各楼层。`at` 为中心，`turn` 为人进入的一侧：0 为南侧，90 为东侧。电梯占地 2.1 × 2.1 m。层高 3.4 m 时，中间带休息平台的楼梯占地 2.35 × 3.95 m，扶梯占地 1.4 × 7.9 m。它们在经过的每一层均须完全位于一个房间内，且前方至少留有 1 m 的空间。

电梯和楼梯默认通往所有楼层，`stories` 可限定范围：写有 `"stories": [1, 3]` 的电梯经过二楼时不设门。扶梯始终连接相邻两层，例如 `"stories": [1, 2]`。扶梯向上运行，写 `"up": false` 则向下运行。

```json
{"elevators": [{"at": [-2, 4.5], "stories": [1, 3]}],
 "stairs": [{"at": [2, 3.5], "stories": [2, 3]}],
 "escalators": [{"at": [-5.4, 0], "stories": [1, 2]},
                {"at": [-7, 0], "stories": [1, 2], "up": false}]}
```

<Plate photo="station" alt="大厅中有两部扶梯，其中一部载着机器狗，另有电梯、带读卡器的玻璃门，以及通向较高房间的台阶和坡道" caption="扶梯、电梯、带读卡器的门，以及地面较高的房间" />

`story` 设定层高。对电梯而言，`start` 为其等候的楼层，`hold` 为门保持开启的时间，单位为秒。

### 从街道到每个房间的路线 {#routes}

将建筑放在 `road` 旁，出入口朝向人行道。`check` 随即分别针对轮式机器人和腿式机器人，查找从机器人起点到每个房间的路线。轮式机器人需要坡道和电梯，腿式机器人还可使用台阶、楼梯和扶梯。带读卡器的门视为可通过，因为机器人可以按下按钮。无人可达的房间视为问题。仅腿式机器人可达的房间列为提示，因为这可能正是设计意图。

<Plate photo="library-map" alt="图书馆二楼的地图。轮式和腿式机器人均可到达的区域为绿色，楼梯上为黄色，图中有墙、房间名称和沿边缘的米制刻度" caption="检查命令绘制的地图之一，图书馆二楼" />

### 家具 {#furniture}

房间是带名称的位置，例如 `clinic:lobby`。写有 `"on": "clinic:lobby"` 时，`at` 自该房间的中心起算。任务中使用同样的名称：`(in_region ?agent.n.01_1 ?clinic:exam_1)`。

<div class="catalog pair">

<Plate photo="library-1" alt="去掉上层的图书馆：阅览室、大堂、咖啡厅、门厅、楼梯间和工作室，各自标有名称" caption="示例的一楼" />

<Plate photo="library-2" alt="图书馆的上层：儿童室、楼梯平台、走廊、两间自习室和一间会议室，各自标有名称" caption="二楼" />

</div>

[`examples/town_library`](../../examples/town_library) 包含完整的场景，有街道、树木和家具，以及一个任务及其解法。如不需要自行设计房间，可使用 `office`，这是一栋带家具的现成建筑。

## 单个房间 {#the-scene}

在桌面上操作时，机器人周围有一个房间即可。`room` 的键与建筑中房间的键相同。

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

- 机器人位于 `[0, 0]`，沿 `+x` 方向面向东墙。其工作台 `table.n.02_1` 始终存在。
- 长度单位为米，`turn` 的单位为度。0 度时积木朝南，即沿 `-y` 方向。
- 写有 `on` 时，`at` 自该表面的中心起算。
- 以 `"base": "apartment"` 代替 `room`，可从 EmbodiedOSWorld 自带的房间开始。`patio`、`connected` 和 `kitchen` 同样可用。

<div class="catalog pair">

<Plate clip="build" alt="书房逐步搭建完成：墙、沙发、书架和物品依次出现，一把贴墙的扶手椅变红并被移开" caption="examples/studio 的场景文件逐条生成的过程。扶手椅原先离墙过近" />

<Plate clip="solve" alt="Panda 将一个蓝色方块和一个黄色方块放入木盒，旁边是红色马克杯，同时三项目标的列表逐项完成" caption="该任务的解法，2.4 倍速，目标随达成逐项显示" />

</div>

## 检查 {#the-check}

`check` 先读取文件，一次性列出其中的全部错误。随后构建场景，使其静置一秒后再次检查。每条提示均说明错误所在位置，并在可能时给出应写入的内容。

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

它还会报告以下问题：物体在开始时相互嵌入或翻倒，门无法开启，名称不存在，初始条件不成立，以及目标已经达成。对于固定机械臂，它会说明手可以从上方到达哪些物体。

## 任务 {#the-task}

目标以 [BDDL](tasks.md#how-a-task-is-written) 编写，使用场景文件中的名称。

```lisp
(:goal (and
    (forall (?block.n.01 - block.n.01)
        (inside ?block.n.01 ?basket.n.01_1))
    (ontop ?mug.n.04_1 ?table.n.02_1)
))
```

## 验证 {#the-proof}

无人能够完成的任务不能用作测试。因此智能体须编写一个解法并运行。

```python
def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]
    block = where("block.n.01_1")
    sim.arm.move_tcp(block + [0, 0, .15], down)
    sim.arm.move_tcp(block, down)
    sim.gripper.close()
```

`solve` 返回后目标须继续成立 200 ms，`try` 才算通过。解法可以读取物体的真实位置，之后接受测试的系统则不能。

## 画面效果 {#how-it-looks}

新房间使用与自带房间相同的材质和渲染器。在配有 GPU 和 Blender 的 Linux 机器上，拍摄第一张相机图像时会计算房间内的光照并存储。没有 Blender 时，天花板保持暗色，光照也更平。各选项见[渲染](rendering.md)。

## 完整示例 {#example}

[examples/studio](../../examples/studio) 包含一个场景、一个任务、一个解法和一个测试文件。以下两条命令分别检查并求解该任务。

```sh
uv run eow check \
  examples/studio/scene.json \
  --task examples/studio/tidy.bddl --output out/studio
uv run eow try \
  examples/studio/scene.json examples/studio/tidy.bddl \
  examples/studio/solve.py --output out/studio
```

随后针对被测系统[运行该测试](connect.md#run-a-pair)。记录中保存了场景的副本，因此可在另一台机器上回放。

## 昼夜光照 {#day-and-night}

<Plate clip="day-night" alt="街道从上午到夜晚：日影移动，窗内与招牌的灯光依次亮起，一台机器人正在过街" caption="9:00 至 21:12 的街道，由 Cycles 路径追踪渲染" />

在使用 `room`、`ground` 或 `base` 的场景中添加 `light`。所有字段均可省略。
省略 `light` 时，场景保留原有光照，直至程序或事件修改光照。

```json
"light": {"time": "21:30", "date": "2026-06-21", "speed": 0,
          "sky": "clear", "lamps": true, "exposure": 0}
```

| 字段 | 含义与默认值 |
| --- | --- |
| `time` | 当地太阳时，采用 `HH:MM` 或大于等于 0、小于 24 的小时数；默认为正午。 |
| `date` | `YYYY-MM-DD` 格式的日期，默认为 `2026-06-21`。 |
| `speed` | 每模拟秒推进的太阳时秒数，为非负数，默认为 0（时间保持不变）。例如，60 表示每模拟秒推进一个太阳时分钟。 |
| `sky` | `clear`（晴天，默认值）、`cloudy`（多云）或 `overcast`（阴天）。 |
| `lamps` | 布尔值，控制房间、建筑和路灯。省略时，每盏灯在太阳高度角低于自身阈值时自动开启。阈值在 5° 至 7° 之间，由灯具名称确定，使各灯按可复现的顺序略微错开。带独立开关的设备保留自身控制。 |
| `exposure` | 相机测光后的曝光补偿，以档为单位，必须为有限数，默认为 0。 |

`gnss.latitude` 设置纬度，默认为北纬 40°。`gnss.north` 设置正北方向相对
+y 方向逆时针旋转的角度，默认为 0°。经度不影响当地太阳时。太阳时随模拟步进
推进，跨越午夜时更新日期；暂停模拟也会暂停太阳时钟。太阳低于地平线后不再
提供直射光，天空则经过曙暮光阶段进入夜间。

世界程序可修改上述任意字段，未指定的字段保留当前值。这些调用修改世界状态，
不属于机器人工具。

```python
sim.light.set(time="18:00", speed=60)
sim.step(1000)
state = sim.light.state
sim.light.set(speed=0, lamps=True)
```

`state` 包含当前配置、以度为单位的太阳高度角 `sun_height`、阶段 `phase`
和当前亮灯名称列表 `lamps_on`。`phase` 在太阳高度角不低于 6° 时为 `day`，
在 −6° 至 6°（不含 6°）时为 `twilight`，其余为 `night`。启用光照前，
`state` 为 `None`。直射阳光连续跟随太阳时变化；天空与间接光照每五个太阳时
分钟按固定间隔更新。

[事件表](events.md#light-changes)中的 `light` 事件在指定 tick 应用相同字段，
不发送任务指令，也不要求确认：

```json
{"seq": 7, "tick": 2000, "op": "light",
 "light": {"time": "21:30", "speed": 0, "lamps": true}}
```

无需修改场景文件即可预览光照覆盖或多个时刻：

```sh
uv run eow check examples/night_room.json --light '{"time":"12:00"}' --output out/noon
uv run eow check examples/night_room.json --times 06:00,12:00,18:00,23:00 --output out/day-night
```

`--times` 在每个指定时刻保持太阳时不变并拍摄，将图片写入
`out/day-night/06-00` 等目录，并在 JSON 报告中列出各时刻、光照状态和图片路径。
`--light` 先覆盖文件中的配置，`--times` 再替换时间并暂停太阳时钟。
`uv run eow assets` 列出全部光照字段及其默认值。

Classic 根据太阳方向和日间亮度调整光照。其他渲染器从 USD 场景读取灯光和天空。
Filament 中距离相机最近的八盏灯投射阴影。设备开关更新直接光照；间接光照保留
缓存，直至环境光照变化。光通量、色温和开关的设置见[灯具](blocks.md#lamps)。

相机自动测光，`exposure` 在此基础上添加指定的曝光补偿。
