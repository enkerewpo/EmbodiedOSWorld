# 使用自己的模型和贴图

你有一个三维模型，来自 Blender、扫描仪或素材库，想让它真正能用。这一页把这样一个模型做成可用的积木：机器人能拉开抽屉的柜子。

<Plate clip="drawers" alt="TIAGo 夹住最上面抽屉的拉手，往后退，抽屉被拉了出来" caption="做好的积木。柜子是 Poly Haven 的模型，拉手和所有能动的部分来自 43 行 Python。" />

## 文件放在哪里 {#where-the-files-are}

| 内容 | 位置 |
| --- | --- |
| 你自己的模型和贴图 | 积木的文件夹里，和 `block.py` 放在一起 |
| 积木在 `block.json` 里登记的文件 | 在登记的网址。第一次使用后，`~/.cache/embodiedosworld/files` 里会有一份 |
| 用 `eow add` 安装的积木 | `~/.cache/embodiedosworld/blocks` |
| 机器人 | `third_party/menagerie` |
| 厨房的模型和贴图 | `third_party/kitchen` |
| 内置房间用的图片和扫描模型 | [`src/embodiedosworld/render_assets`](../../src/embodiedosworld/render_assets) |

想把缓存、机器人或厨房文件放到别的文件夹，设置 `EMBODIEDOSWORLD_CACHE`、`EMBODIEDOSWORLD_ASSETS` 或 `EMBODIEDOSWORLD_KITCHEN`。

## 1. 把模型放进文件夹 {#_1-put-the-model-into-a-folder}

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

模型用 glTF 2.0 格式：一个 `.glb` 文件，或者一个 `.gltf` 加上它引用的文件。Blender 两种都能导出。文件夹里的所有文件都在 `self.files` 里，用相对路径取，例如 `self.files["textures/drawer_cabinet_diff_1k.jpg"]`。

**贴图跟着模型走。** glTF 文件里写明了哪张图是颜色、哪张是粗糙度、金属度和凹凸，积木直接照用，不需要手动指定。

要动的部分，在模型里必须是一个单独的物体，并且有名字。这个模型里有五个：`drawer_cabinet`，以及 `drawer_cabinet_drawer_01` 到 `_04`。在 Blender 里选中这些面，按 P 分离出来，再给新物体起名。

## 2. 把它显示出来 {#_2-show-it}

```python
from embodiedosworld.blocks import Block

MODEL = "drawer_cabinet.gltf"


class DrawerCabinet(Block):
    size = (1.15, .50, 1.89)      # 宽、深、高，单位是米

    def build(self, a):
        a.scan(self.files, MODEL, only="drawer_cabinet")
        a.collide((0, 0, 1.122), (1.08, .46, .018))   # 一块搁板
```

`a.scan` 是看得见的部分，`only` 表示只取文件里的某一个物体。`a.collide` 是机器人碰得到的部分：一个看不见的长方体，写明中心和尺寸。几个长方体就够了，比用成千上万个三角形计算碰撞快得多。

## 3. 让抽屉能滑动 {#_3-make-the-drawer-slide}

```python
        drawer, self.top = a.joint(
            "drawer_1", (0, 0, 1.028), axis=(0, -1, 0),
            limit=.32, slide=True)
        drawer.scan(self.files, MODEL, only="drawer_cabinet_drawer_01")
        drawer.collide((0, -.225, 1.028), (1.03, .03, .148))
        drawer.handle(0, -.24, 1.028, length=.2, finish="steel")
```

凡是用手移动的东西，抽屉、门、盖子，都用 `a.joint`。它返回两样东西。`drawer` 是部件，往里面放什么，什么就跟着它动。`self.top` 告诉代码它打开了多少。这个抽屉最多向正面滑出 32 cm，因为正面朝 `-y`。不写 `slide=True` 就像门一样转动，`limit` 用弧度。

没有任何电机在推它。机器人必须夹住拉手往外拉，克服摩擦和抽屉的重量。原来的模型没有夹爪能夹住的拉手，所以最后一行加了一个。

所有位置都按抽屉关着时来写，用[积木自己的坐标系](coordinates.md#blocks)。

## 4. 报告状态 {#_4-report-what-happened}

```python
    def step(self):
        is_open = self.top.position > .25
        self.state = {"drawer_1": "open" if is_open else "closed"}
```

`step` 在仿真时间里每毫秒运行一次。这里它只读取抽屉拉出了多少。洗衣机在同一个位置做的事更多：滚筒转动时，它让 `self.door.locked = True`，门就拉不开。

在 `block.json` 里写明部件和状态的名字，智能体和任务才能提到它们。

```json
"parts": {"drawer_1": "top drawer"},
"properties": {"drawer_1": {"enum": ["open", "closed"]}}
```

## 5. 先检查，再让机器人试 {#_5-check-it-then-let-a-robot-try}

```sh
uv run eow block examples/blocks/drawer_cabinet --output out/cabinet
```

它用一只手的力气去拉每个抽屉，并保存三张图片。输出是 `drawer_1: a hand opens it`。

```sh
uv run eow try examples/drawers/scene.json examples/drawers/open.bddl \
  examples/drawers/pull.py --robot tiago --output out/drawers
```

上面的动图就是这样来的。[`pull.py`](../../examples/drawers/pull.py) 伸手到拉手处，合上夹爪，然后倒车。[`open.bddl`](../../examples/drawers/open.bddl) 规定结束时抽屉必须是开着的。四个抽屉都能用的版本见[完整的积木](../../examples/blocks/drawer_cabinet)。

## 有按钮或电机的东西 {#when-something-has-a-button-or-a-motor}

有些东西确实会自己动，例如电梯和自动门。它们改用 `a.button` 和 `a.motor`，由 `step` 连接起来。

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

手指按下按钮，`step` 发现按钮被按下，电机带动模型。[积木的原理](inside-a-block.md#function)用售货机讲完了整个过程。每个按钮都写进 `block.json` 的 `actions`，`eow block` 会逐个按下并检查结果。

## 只有贴图，没有模型 {#only-a-texture-no-model}

形状简单时，用照片做一种材质，再像其他材质一样使用它的名字。

```python
brick = a.finish("brick", color=self.files["color.jpg"],
                 roughness=self.files["rough.jpg"],
                 normal=self.files["normal.jpg"], tile=1.2)
a.box(brick, (0, 0, .5), (2, .3, 1))
a.picture(self.files["menu.png"], (0, -.16, 1.4), .4, .6)
```

`tile=1.2` 表示一张照片覆盖 1.2 m。`a.picture` 把一张图贴在物体正面，例如标签或屏幕。

## 分享之前 {#before-you-share-it}

大文件不适合放进 git。超过 1 MB 的文件都登记到 `block.json`，写明网址、校验和与许可证。代码不用改，因为两种情况下 `self.files` 里的名字相同。

```json
"files": [
  {"path": "drawer_cabinet.bin",
   "url": "https://dl.polyhaven.org/file/…/drawer_cabinet.bin",
   "sha256": "3460b9fe…", "license": "CC0-1.0",
   "author": "Poly Haven"}
]
```

可以放在哪里、可以用哪些许可证，见[积木规范](block-spec.md#assets)。

## 如果看起来不对 {#if-it-looks-wrong}

| 现象 | 原因 |
| --- | --- |
| 躺倒了，或者背对着你 | 模型没有遵守 glTF 的坐标轴。用 `turn=180`，或者重新导出，选择 +Y 朝上 |
| 太大或太小 | 单位不是米。如果是厘米，用 `scale=.01` |
| `no object named …` | 报错里列出了文件里有哪些物体名 |
| `… needs …` | `.gltf` 引用的文件既不在文件夹里，也没有登记在 `files` 里 |
| 灰色的，没有贴图 | 你看到的是 Classic 渲染器，它只有纯色。[Filament 和 Cycles](rendering.md) 会显示贴图 |
