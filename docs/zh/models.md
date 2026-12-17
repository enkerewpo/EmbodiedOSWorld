# 自定义模型与贴图

本页说明如何将来自 Blender、扫描仪或素材库的三维模型制作为可用的积木，示例为一个抽屉可由机器人拉开的柜子。

<Plate clip="drawers" alt="TIAGo 抓住最上层抽屉的拉手并后退，抽屉被拉出" caption="完成的积木。柜体为 Poly Haven 的模型，拉手及所有可动部分由 43 行 Python 实现。" />

## 文件放在哪里 {#where-the-files-are}

| 内容 | 位置 |
| --- | --- |
| 自有的模型和贴图 | 积木文件夹内，与 `block.py` 位于同一目录 |
| 积木在 `block.json` 中列出的文件 | 位于所列网址。首次使用后，副本保存在 `~/.cache/embodiedosworld/files` |
| 通过 `eosworld add` 安装的积木 | `~/.cache/embodiedosworld/blocks` |
| 机器人 | `third_party/menagerie` |
| 厨房模型和贴图 | `third_party/kitchen` |
| 内置房间使用的图片和扫描模型 | `~/.cache/embodiedosworld/packs`，来自 [release](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2) |

如需将缓存、机器人文件或厨房文件存放到其他文件夹，可分别设置 `EMBODIEDOSWORLD_CACHE`、`EMBODIEDOSWORLD_ASSETS` 或 `EMBODIEDOSWORLD_KITCHEN`。

## 1. 将模型放入文件夹 {#_1-put-the-model-into-a-folder}

```text
drawer_cabinet/
    block.json
    block.py
    drawer_cabinet.gltf
    drawer_cabinet.bin
    textures/
        drawer_cabinet_diff_1k.jpg
        ...
```

模型采用 glTF 2.0 格式，可以是单个 `.glb` 文件，也可以是 `.gltf` 文件及其引用的文件。Blender 支持导出这两种形式。文件夹内的所有文件均可通过 `self.files` 按路径获取，例如 `self.files["textures/drawer_cabinet_diff_1k.jpg"]`。

**贴图随模型提供。** glTF 文件指明了颜色、粗糙度、金属度和凹凸各自对应的图片，积木直接使用这些设置，无需手动指定。

需要运动的部分在模型中必须是带名称的独立物体。本例共有五个：`drawer_cabinet`，以及 `drawer_cabinet_drawer_01` 至 `_04`。在 Blender 中，选中相应的面，按 P 键分离，并为新物体命名。

## 2. 显示模型 {#_2-show-it}

```python
from embodiedosworld.blocks import Block

MODEL = "drawer_cabinet.gltf"


class DrawerCabinet(Block):
    size = (1.15, .50, 1.89)      # 宽、深、高，单位为米

    def build(self, a):
        a.scan(self.files, MODEL, only="drawer_cabinet")
        a.collide((0, 0, 1.122), (1.08, .46, .018))   # 一块搁板
```

`a.scan` 定义可见部分，`only` 指定只取文件中的某一个物体。`a.collide` 定义机器人可接触的部分：一个不可见的长方体，需给出中心和尺寸。使用少量长方体即可，其速度远快于基于数千个三角形的碰撞计算。

## 3. 使抽屉可滑动 {#_3-make-the-drawer-slide}

```python
        drawer, self.top = a.joint(
            "drawer_1", (0, 0, 1.028), axis=(0, -1, 0),
            limit=.32, slide=True)
        drawer.scan(self.files, MODEL, only="drawer_cabinet_drawer_01")
        drawer.collide((0, -.225, 1.028), (1.03, .03, .148))
        drawer.handle(0, -.24, 1.028, length=.2, finish="steel")
```

凡由手推动的部件，如抽屉、门和盖子，均使用 `a.joint` 定义。它返回两个对象：`drawer` 为部件本身，放入其中的内容随之运动；`self.top` 向代码反映部件的打开程度。该抽屉最多向正面滑出 32 cm，正面朝向 `-y`。不设置 `slide=True` 时，部件像门一样转动，此时 `limit` 的单位为弧度。

该部件没有驱动。机器人必须抓住拉手并向外拉，克服摩擦和抽屉自重。原模型没有夹爪可抓持的拉手，因此最后一行添加了拉手。

所有位置均按抽屉关闭时的状态给出，使用[积木坐标系](coordinates.md#blocks)。

## 4. 报告状态 {#_4-report-what-happened}

```python
    def step(self):
        is_open = self.top.position > .25
        self.state = {"drawer_1": "open" if is_open else "closed"}
```

`step` 在每个仿真毫秒运行一次。此处它仅读取抽屉被拉出的程度。洗衣机在同一位置执行更多操作：滚筒转动期间保持 `self.door.locked = True`。

在 `block.json` 中为部件和状态命名，以便智能体和任务引用。

```json
"parts": {"drawer_1": "top drawer"},
"properties": {"drawer_1": {"enum": ["open", "closed"]}}
```

## 5. 检查并由机器人试验 {#_5-check-it-then-let-a-robot-try}

```sh
eosworld block examples/blocks/drawer_cabinet --output out/cabinet
```

该命令以一只手的力度拉动每个关节，并保存三张图片，输出为 `drawer_1: a hand opens it`。

```sh
eosworld try examples/drawers/scene.json examples/drawers/open.bddl \
  examples/drawers/pull.py --robot tiago --output out/drawers
```

上方动图由该命令生成。[`pull.py`](../../examples/drawers/pull.py) 抓住拉手，合上夹爪并向后行驶。[`open.bddl`](../../examples/drawers/open.bddl) 规定结束时抽屉必须处于打开状态。[完整的积木](../../examples/blocks/drawer_cabinet)包含全部四个抽屉。

## 带按钮或电机的物体 {#when-something-has-a-button-or-a-motor}

部分物体可自行运动，例如电梯和自动门。这类物体改用 `a.button` 和 `a.motor`，并由 `step` 将二者连接。

```python
    def build(self, a):
        leaf, self.motor = a.motor("leaf", (0, 0, 0), axis=(1, 0, 0),
                                   limits=(0, .9), speed=.5)
        leaf.scan(self.files, "door.glb", only="leaf")
        self.button = a.button("open", (.7, -.02, 1.1))

    def step(self):
        if self.button.pressed:
            self.motor.target = .9
```

手指按下按钮后，`step` 检测到按下，电机带动模型运动。[积木的工作原理](inside-a-block.md#function)以售货机为例说明了完整过程。每个按钮在 `block.json` 的 `actions` 中描述，`eosworld block` 会逐一按下并检查结果。

## 仅有贴图而无模型 {#only-a-texture-no-model}

对于简单形状，可由照片制作材质，并像其他材质一样通过名称使用。

```python
brick = a.finish("brick", color=self.files["color.jpg"],
                 roughness=self.files["rough.jpg"],
                 normal=self.files["normal.jpg"], tile=1.2)
a.box(brick, (0, 0, .5), (2, .3, 1))
a.picture(self.files["menu.png"], (0, -.16, 1.4), .4, .6)
```

`tile=1.2` 表示一张照片覆盖 1.2 m。`a.picture` 将图像放置在物体正面，例如标签或屏幕。

## 分享之前 {#before-you-share-it}

Git 不适合存放大文件。超过 1 MB 的文件应在 `block.json` 中列出，并注明网址、校验和与许可证。代码保持不变，因为两种情况下 `self.files` 使用相同的名称。

```json
"files": [
  {"path": "drawer_cabinet.bin",
   "url": "https://dl.polyhaven.org/file/…/drawer_cabinet.bin",
   "sha256": "3460b9fe…", "license": "CC0-1.0",
   "author": "Poly Haven"}
]
```

可用的存放位置和许可证见[积木规范](block-spec.md#assets)。

## 显示异常的处理 {#if-it-looks-wrong}

| 现象 | 原因 |
| --- | --- |
| 模型横躺，或朝向墙面 | 模型未遵循 glTF 的坐标轴。使用 `turn=180`，或重新导出并选择 +Y 朝上 |
| 尺寸过大或过小 | 模型单位不是米。单位为厘米时使用 `scale=.01` |
| `no object named …` | 报错信息列出文件中的全部物体名称 |
| `… needs …` | `.gltf` 引用的文件既不在文件夹内，也未在 `files` 中列出 |
| 显示为灰色，无贴图 | 当前为 Classic 渲染器，仅显示纯色。[Filament 与 Cycles](rendering.md) 可显示贴图 |
