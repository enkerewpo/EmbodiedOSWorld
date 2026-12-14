# 用积木搭建

一个积木就是一个东西，连同它的工作方式。杯子能拿起来，抽屉能拉开，电梯有门、有会亮的按钮，还有让它们动起来的程序。场景里的一切都是积木，小到一本书，大到一栋办公楼。

把积木写进场景文件，就能得到一条街、一栋三层办公楼或一张餐桌。不用打开 3D 编辑器，也不用下载庞大的素材包。

```json
{
  "schema": "scene.v1",
  "ground": "paving",
  "blocks": [
    {"block": "road", "name": "street", "at": [0, 0]},
    {"block": "crosswalk", "name": "crossing", "at": [0, 0]},
    {"block": "traffic_light", "at": [2.4, -3.9]},
    {"block": "office", "name": "office", "at": [0, 16],
     "options": {"floors": [["lobby"], ["office", "meeting"]]}},
    {"block": "desk", "name": "desk",
     "on": "office:meeting", "at": [0, 1]},
    {"block": "mug", "on": "desk", "at": [0.2, 0]}
  ]
}
```

<Plate photo="blocks-home" :tall="2250" alt="家具和物品，各放在一个底座上：沙发、扶手椅、桌子、椅子、书架、冰箱、烤箱、植物、杯子、马克杯、玻璃杯、瓶子、碗、盘子、书、篮子和包裹" caption="家具和物品，各按底座大小缩放" />

<Plate photo="blocks" :tall="1700" alt="建筑、街道、门、电梯、设备和街道设施，各放在一个底座上，还有一个空底座留给你" caption="建筑、街道、设备和机器，各按底座大小缩放" />

`at` 的单位是米，`turn` 的单位是度。写了 `on`，积木就放在另一个积木上面，`at` 从那个表面的中心算起。积木默认朝南，即 `-y` 方向，需要时再转动。`options` 用来调整积木，例如大小、楼层或颜色。

`office` 是一栋带家具的现成建筑。想自己设计，就用 `building` [逐层描述](author.md#a-building)：房间、门、出入口、电梯和楼梯。

## 自带的积木 {#the-blocks-that-come-with-it}

现在有 64 个积木可以直接用。

| 类别 | 积木 |
| --- | --- |
| 家具 | `sofa` · `armchair` · `dining_table` · `dining_chair` · `desk` · `coffee_table` · `side_table` · `counter` · `sideboard` · `bookcase` · `open_shelf` · `fridge` · `oven` · `microwave` · `rug` · `plant` · `small_plant` · `planter_box` · `garden_table` · `garden_bench` |
| 物品 | `cup` · `mug` · `glass` · `bottle` · `small_bottle` · `bowl` · `plate` · `book` · `basket` · `cube` · `parcel` |
| 建筑 | `building`（按[房间和门的描述](author.md#a-building)生成） · `office`（含家具、楼梯和电梯） · `apartments` · `cafe` · `automatic_door` · `sliding_door` · `hinged_door` · `stairs` · `ramp` · `elevator` · `escalator` |
| 街道 | `intersection` · `road` · `crosswalk` · `traffic_light` · `street_lamp` · `parked_car` · `tree` · `hedge` · `bench` · `trash_can` · `bollard` · `hydrant` · `bike_rack` · `power_box` |
| 设备 | `coffee_machine` · `washing_machine` · `vending_machine` · `parcel_locker` · `access_gate` · `workstation` |
| 工业 | `conveyor` · `pallet_rack` |

运行 `uv run eow assets`，会列出每个积木的选项、大小、状态，以及各个按钮的作用。

## 写一个积木 {#write-a-block}

一个积木就是一个文件夹，里面有两个小文件。[积木的原理](inside-a-block.md)一步步说明它们怎样变成能用的东西。下面是一个完整的积木，[`examples/blocks/wall_lamp`](../../examples/blocks/wall_lamp)。

`block.py` 写它的外形和行为。

```python
from embodiedosworld.blocks import Block


class WallLamp(Block):
    """A lamp with a push button that turns itself off."""
    size = (.2, .12, 1.8)
    seconds = 30.  # how long the lamp stays on

    def build(self, a):
        a.box("iron", (0, 0, .9), (.2, .08, 1.8))
        self.lamp = a.light("lamp", (0, -.05, 1.6), (.16, .24))
        self.button = a.button("push", (0, -.05, 1.1))
        self.off_at = 0.

    def step(self):
        if self.button.pressed:
            self.off_at = self.time + self.seconds
        on = self.time < self.off_at
        self.lamp.on = self.button.light.on = on
        self.state = dict(lamp="on" if on else "off")
```

`build` 只运行一次。`step` 在仿真时间里每毫秒运行一次。`seconds` 这样的类属性，在场景文件里就是可以设置的选项。

`block.json` 把同样的内容写给人、智能体和检查程序看。

```json
{
  "schema": "block.v1",
  "description": "wall lamp with a push button and a timer",
  "author": "Yulong Han",
  "license": "Apache-2.0",
  "properties": {"lamp": {"enum": ["on", "off"]}},
  "actions": {
    "push": {"description": "turns the lamp on for a while",
             "result": {"lamp": "on"}, "within": 1}
  }
}
```

`properties` 和 `actions` 的含义与 W3C 的 [Thing Description](https://www.w3.org/TR/wot-thing-description/) 相同。每个动作写明按钮的名称、按下后达到的状态，以及最多需要多少秒。

### 积木里可以放什么 {#what-you-can-put-in-it}

| 调用 | 生成什么 |
| --- | --- |
| `box`、`disc`、`rod`、`oval`、`wall` | 实心形状，可选一种表面材质。`wall` 会留出门窗的开口 |
| `finish` | 你自己的材质，可以用一种颜色，也可以用照片提供颜色、凹凸和粗糙度 |
| `picture` | 贴在表面上的图片：标签、菜单或亮着的屏幕 |
| `scan` | 来自 glTF 文件的模型，连同贴图，也可以只取其中一个物体 |
| `joint` | 用手移动的部件，例如抽屉、门、盖子 |
| `motor` | 向目标位置滑动或转动的部件，有最高速度和最大力 |
| `belt` | 会带着上面的东西一起移动的表面 |
| `button` | 装在弹簧上的按钮，要用手指按下 |
| `light`、`display` | 灯，以及可以切换图片的屏幕 |
| `sensor` | 能感应到机器人的区域，例如自动门前面 |
| `block` | 嵌在这个积木里的另一个积木，例如楼里的电梯 |

[手机](../../examples/blocks/phone)是一个更长的例子，屏幕上有图片，会有来电，还有五个按钮。

### 从按下按钮到产生效果 {#functions}

这是积木的核心：一个按钮，几行逻辑，世界里就有东西随之改变。售货机里就是这几行。

```python
if key.pressed:
    self.chosen = n             # which drink
fall.target = self.drop[n]      # its can goes down into the tray
self.shown.show(self.chosen)    # the screen shows the number
```

[从按下按钮到饮料落下，完整走一遍](inside-a-block.md#function)

<Functions />

机器人要用手指按下真正的按钮，按偏了就什么也不会发生。说明表会告诉你的测试，本来应该发生什么。

### 检查 {#check-it}

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

检查程序会搭出这个积木，把它的大小和状态与说明表对照，确认没有按钮被挡住，用 4 N 的力按下每个按钮，等待说明的结果出现，并从三个方向保存图片。

```text
floor_3: sends the car to floor 3 (16.4 s)
```

这些事都可以交给编程智能体，具体做法写在 [AGENTS.md](../../AGENTS.md#blocks) 里。

## 使用别人的积木 {#use-somebody-else-s-block}

```sh
uv run eow add github.com/someone/their-blocks/revolving_door@v1.0
```

然后在场景里写 `"block": "revolving_door"`。积木里有会在你电脑上运行的 Python 代码，所以先读一遍。场景文件自己不会安装任何积木。

还在制作中的积木不需要安装，写出它相对于场景文件的文件夹路径即可：`"block": "./blocks/revolving_door"`。

## 模型和贴图放在哪里 {#large-files}

制作期间，把它们放在 `block.py` 旁边。具体步骤见[使用自己的模型和贴图](models.md)。

git 里只放文本。分享出来的积木用地址、校验和与许可证登记它的模型和贴图。这些文件可以放在 GitHub release、Hugging Face，或 Poly Haven 这样的素材库里。场景第一次用到某个文件时才下载，只下载一次；校验和不符就拒绝使用。

```json
"files": [
  {"path": "red_brick_03/Diffuse.jpg",
   "url": "https://dl.polyhaven.org/file/…/red_brick_03_diff_1k.jpg",
   "sha256": "9c58254c…", "license": "CC0-1.0", "author": "Poly Haven"}
]
```

所以克隆仓库一直很快，每个场景也只下载它要显示的东西。具体规则见[规范](block-spec.md#assets)。

## 分享 {#share-it}

[怎样贡献](contribute.md)会一步步带你完成。可以把文件夹作为 PR 提交，也可以放在自己的仓库里，再到下面的表格里加一行。我们希望有的积木列在[路线图](roadmap.md)里。

### 社区的积木 {#community}

| 积木 | 是什么 | 安装 |
| --- | --- | --- |
| *你的？* | | |
