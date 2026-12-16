# 使用积木构建

积木是一个物体及其工作方式的组合。杯子可被拿起，抽屉可被拉开，电梯具有门、可亮起的按钮，以及驱动它们运动的程序。场景中的一切均由积木构成，小至一本书，大至一栋办公楼。

将积木写入场景文件，即可得到街道、三层办公楼或餐桌。无需使用 3D 编辑器，也无需下载大型素材包。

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

<Plate photo="blocks-home" :tall="2250" alt="家具和物体，各置于一个底座上：沙发、扶手椅、桌子、椅子、书架、冰箱、烤箱、植物、杯子、马克杯、玻璃杯、瓶子、碗、盘子、书、篮子和包裹" caption="家具和物体，各按底座大小缩放" />

<Plate photo="blocks" :tall="1700" alt="建筑、街道、门、电梯、设备和街道设施，各置于一个底座上，另有一个空底座供用户放置自制积木" caption="建筑、街道、设备和机器，各按底座大小缩放" />

`at` 的单位为米，`turn` 的单位为度。指定 `on` 时，积木放置在另一个积木之上，`at` 自该表面的中心起算。积木默认朝南，即沿 `-y` 方向，需要时再转动。`options` 用于调整积木，例如大小、楼层数或颜色。

`office` 是带家具的现成建筑。如需自行设计，可使用 `building` 并[按层描述](author.md#a-building)房间、门、入口、电梯和楼梯。

## 内置积木 {#the-blocks-that-come-with-it}

共有 64 个积木可直接使用。

| 类别 | 积木 |
| --- | --- |
| 家具 | `sofa` · `armchair` · `dining_table` · `dining_chair` · `desk` · `coffee_table` · `side_table` · `counter` · `sideboard` · `bookcase` · `open_shelf` · `fridge` · `oven` · `microwave` · `rug` · `plant` · `small_plant` · `planter_box` · `garden_table` · `garden_bench` |
| 物体 | `cup` · `mug` · `glass` · `bottle` · `small_bottle` · `bowl` · `plate` · `book` · `basket` · `cube` · `parcel` |
| 建筑 | `building`（按[房间和门的描述](author.md#a-building)生成） · `office`（含家具、楼梯和电梯） · `apartments`（砂岩、红或白色立面） · `cafe` · `automatic_door` · `sliding_door` · `hinged_door` · `stairs` · `ramp` · `elevator` · `escalator` |
| 街道 | `intersection` · `road` · `crosswalk` · `traffic_light` · `street_lamp` · `parked_car` · `tree` · `hedge` · `bench` · `trash_can` · `bollard` · `hydrant` · `bike_rack` · `power_box` |
| 设备 | `coffee_machine` · `washing_machine` · `vending_machine` · `parcel_locker` · `access_gate` · `workstation` |
| 工业 | `conveyor` · `pallet_rack` |

运行 `uv run eow assets` 可列出每个积木的选项、大小、状态，以及各按钮的作用。

## 编写积木 {#write-a-block}

一个积木是一个文件夹，其中包含两个小文件。[积木的工作原理](inside-a-block.md)逐步说明这两个文件如何生效。以下是一个完整的积木示例：[`examples/blocks/wall_lamp`](../../examples/blocks/wall_lamp)。

`block.py` 描述积木的外形和行为。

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

`build` 只运行一次。`step` 在每 1 ms 仿真时间运行一次。`seconds` 等类属性在场景文件中成为可设置的选项。

`block.json` 向用户、智能体和检查程序提供相同的描述。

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

`properties` 和 `actions` 的含义与 W3C [Thing Description](https://www.w3.org/TR/wot-thing-description/) 中的相同。每个动作包含按钮名称、其所导致的状态，以及允许的最长耗时（单位为秒）。

### 积木的组成部分 {#what-you-can-put-in-it}

| 调用 | 生成的内容 |
| --- | --- |
| `box`、`disc`、`rod`、`oval`、`wall` | 实心形状，可选用一种表面材质。`wall` 为门窗留出开口 |
| `finish` | 自定义材质，可由颜色定义，也可由照片提供颜色、凹凸和粗糙度 |
| `picture` | 表面上的图像：标签、菜单或发光的屏幕 |
| `scan` | 来自 glTF 文件的模型及其贴图，也可仅取其中一个物体 |
| `joint` | 由手推拉或转动的部件，例如抽屉、门、盖子 |
| `motor` | 向目标位置滑动或转动的部件，具有最高速度和最大力 |
| `belt` | 带动其上物体移动的表面 |
| `button` | 装有弹簧的按钮，需用手指按下 |
| `light`、`display` | 灯，以及可切换图像的屏幕 |
| `sensor` | 可感应机器人的区域，例如自动门前方 |
| `block` | 嵌入当前积木内的另一个积木，例如建筑中的电梯 |

[手机](../../examples/blocks/phone)是一个较长的示例，其屏幕上有图像，可接收来电，并设有五个按钮。

### 从按下按钮到产生效果 {#functions}

这是积木的核心：一个按钮加上几行逻辑，即可使世界中的某个对象发生变化。售货机中的相应代码如下：

```python
if key.pressed:
    self.chosen = n             # which drink
fall.target = self.drop[n]      # its can goes down into the tray
self.shown.show(self.chosen)    # the screen shows the number
```

[完整过程：从按下按钮到饮料罐落下](inside-a-block.md#function)

<Functions />

机器人需用手指按下实体按钮，未按中时不产生任何效果。说明表向测试给出应当发生的结果。

### 检查积木 {#check-it}

```sh
uv run eow block examples/blocks/wall_lamp --output out/wall_lamp
```

检查程序构建该积木，将其大小和状态与说明表对照，确认没有按钮被遮挡，以 4 N 的力按下每个按钮并等待说明表所承诺的结果，同时从三个方向保存图片。

```text
floor_3: sends the car to floor 3 (16.4 s)
```

以上工作均可交由编程智能体完成，具体方法见 [AGENTS.md](../../AGENTS.md#blocks)。

## 使用其他用户的积木 {#use-somebody-else-s-block}

```sh
uv run eow add github.com/someone/their-blocks/revolving_door@v1.0
```

之后在场景中写入 `"block": "revolving_door"`。积木包含将在本机运行的 Python 代码，使用前应先阅读。场景文件不会自行安装任何积木。

制作中的积木无需安装，指定其相对于场景文件的文件夹路径即可：`"block": "./blocks/revolving_door"`。

## 模型和贴图的存放位置 {#large-files}

制作期间，将其放在 `block.py` 旁边。具体步骤见[使用自定义模型和贴图](models.md)。

git 仓库中仅存放文本。对外共享的积木以地址、校验和与许可证登记其模型和贴图。这些文件可存放于 GitHub release、Hugging Face，或 Poly Haven 等素材库。场景首次用到某个文件时下载，仅下载一次；校验和不一致时拒绝使用。

```json
"files": [
  {"path": "red_brick_03/Diffuse.jpg",
   "url": "https://dl.polyhaven.org/file/…/red_brick_03_diff_1k.jpg",
   "sha256": "9c58254c…", "license": "CC0-1.0", "author": "Poly Haven"}
]
```

因此，克隆仓库的速度不受影响，场景也仅下载其所显示的内容。具体规则见[规范](block-spec.md#assets)。

## 共享积木 {#share-it}

[参与贡献](contribute.md)逐步说明共享流程。可将文件夹作为 PR 提交，也可保存在自有仓库中，并在下表中添加一行。期望补充的积木列于[路线图](roadmap.md)。

### 社区积木 {#community}

| 积木 | 说明 | 安装 |
| --- | --- | --- |
| *欢迎提交* | | |

## 灯具 {#lamps}

`a.light("lamp", (0, -.05, 1.6), (.16, .24), lumens=800, kelvin=3000)`
创建暖色灯具。`lumens` 表示光通量，默认为零，此时仅显示发光外观，适用于指示灯。
`kelvin` 表示色温，默认为 4000。设置返回设备的 `on` 属性即可切换开关。
场景设置 `light` 后，灯具从玻璃表面照亮周围环境，并随所属部件移动。
按钮、LED 和屏幕保留原有的指示功能。

场景光照、太阳时钟、运行时修改和预览命令见[昼夜光照](author.md#day-and-night)。
