# 积木的原理 {#how-a-block-works}

一个积木就是一个 Python 类，有两个方法。`build` 把东西搭出来，只运行一次。`step` 每个仿真毫秒运行一次，决定接下来发生什么。本页以售货机为例，从它的文件一直讲到饮料落进取货口。

## 一个东西，三个方面 {#one-thing-three-sides}

<Inside />

这三个方面都来自 `build` 里的同一行行代码。每一行写明一个部件是什么、在哪里、有多大，仿真器由此知道它长什么样、会和什么相撞、能不能动。

| `build` 里的一行 | 看到什么 | 机器人碰到什么 | 怎么动 |
| --- | --- | --- | --- |
| `a.box` | 一块烤漆面板 | 同一块面板 | 不动 |
| `a.picture` | 印好的标签 | 没有 | 不动 |
| `a.button` | 按钮帽、灯圈和数字 | 按钮帽 | 装在弹簧上，能按进去 5 mm |
| `a.joint` | 你放进去的东西 | 同样的东西 | 用手拉动，例如抽屉和门 |
| `a.motor` | 你放进去的东西 | 同样的东西 | 朝目标移动，有最高速度和最大力 |
| `a.display` | 数字 | 没有 | 对应的数字亮起来 |
| `a.scan` | 别人做好的模型 | 没有，要用 `a.collide` 加上 | 跟着它所在的部件动 |

大模型就是用最后一行放进来的。扫描模型的三角面太多，不适合直接算碰撞，所以在实心的地方放几个看不见的方块来代替。把扫描模型放进活动部件，它就会动。具体步骤见[使用自己的模型和贴图](models.md)。

## 东西放在哪里 {#where-things-are}

单位都是米。原点在地面上，位于积木正中。从正面看，`x` 向右，`y` 向后，`z` 向上，所以正面朝向 `-y`。

```python
#                x     y     z     middle of the button
a.button("key_1", (.305, -.39, 1.28), label=1)
```

你不需要换算坐标。门里面、抽屉里面的部件，就写它在关着的时候的位置，用的还是同一套坐标。整个积木再由场景来摆放。

```json
{"block": "vending_machine", "name": "drinks",
 "at": [4, 2], "turn": 90},
{"block": "bottle", "on": "office:lobby", "at": [0.2, 0]}
```

`at` 和 `turn` 决定它在地面上的位置和朝向。写了 `on`，`at` 就从另一个积木提供的位置中心算起，例如桌面或房间。积木里还可以有积木：楼里有电梯，电梯里有门和按钮。其他约定见[坐标系和单位](coordinates.md)。

## 颜色、材质和贴图 {#colors-materials-and-textures}

每个形状的第一个参数是表面材质的名字，例如 `enamel`、`steel`、`oak`、`pane`。代码自带 50 多种，积木也可以自己定义。

```python
brick = a.finish("brick", color=self.files["Diffuse.jpg"],
                 roughness=self.files["Rough.jpg"],
                 normal=self.files["nor_gl.jpg"], tile=1.2)
a.wall(brick, x=(0, 6), y=(0, .3), z=(0, 3))
```

`tile` 表示一张照片覆盖多少米。这样矮墙和高墙上的砖一样大，也不需要手工展开贴图。扫描模型用它自带的贴图。

三种渲染器读的是同一份材质表。[Classic](rendering.md) 只用颜色，Filament 和 Cycles 用照片提供颜色、凹凸和粗糙度。

`self.files` 里有 `block.py` 旁边的所有文件，以及 `block.json` 里登记了网址的所有文件。登记的文件在场景第一次用到时下载。各种文件的位置见[这张表](models.md#where-the-files-are)。

## 从按下按钮到饮料落下 {#function}

<Loop />

这是售货机的 `step`，有删减。

```python
def step(self):
    for n, key in self.keys.items():
        if key.pressed and self.chosen is None:
            self.chosen, self.since = n, self.time    # remember the choice
    if self.chosen and self.time > self.since + 6:
        self.chosen = None                            # refill after 6 s
    for n, fall in self.falls.items():
        fall.target = self.drop[n] if n == self.chosen else 0
    self.shown.show(self.chosen or "--")
    down = self.chosen and self.falls[self.chosen].arrived
    self.state = dict(tray="full" if down else "empty")
```

给一个东西写功能，需要三样：读什么、记住什么、控制什么。

| 读 | 记住 | 控制 |
| --- | --- | --- |
| `button.pressed`、`button.down` | 你自己的属性，例如 `self.chosen` | `motor.target` |
| `sensor.occupied` | `self.time`，单位是秒 | `light.on` |
| `motor.position`、`motor.blocked` | | `display.show(…)` |
| | | `belt.speed` |

`self.state` 把当前状态告诉外界。任务可以查询它，例如 `(state ?drinks tray full)`。

**为什么用电机，不直接改位置？** 当然可以直接把门设成“打开”，但门会瞬间跳过去，从挡在中间的机器人身上穿过。电机的推力有上限，所以电梯门碰到机器人会停下，再重新打开。

## 怎么知道它能用 {#how-we-know-that-it-works}

`block.json` 写明每个按钮的效果，例如按下 `key_1` 后 4 秒内取货口里有饮料。检查程序搭出积木，用 4 N 的力按下每个按钮，等待这个效果出现。

```sh
uv run eow block vending_machine --output out/vending
```

## 对应的源码 {#where-this-is-in-the-code}

| 文件 | 作用 |
| --- | --- |
| [`blocks/library/`](https://github.com/enkerewpo/EmbodiedOSWorld/tree/main/src/embodiedosworld/blocks/library) | 全部积木，每个一个文件夹。先看 [`vending_machine`](../../src/embodiedosworld/blocks/library/devices/vending_machine/block.py) |
| [`blocks/block.py`](../../src/embodiedosworld/blocks/block.py) | 每个积木都有的东西：大小、选项、可放置的位置、状态 |
| [`blocks/builder.py`](../../src/embodiedosworld/blocks/builder.py) | `build` 里的 `a`：形状、材质、图片、扫描模型、电机、按钮 |
| [`blocks/devices.py`](../../src/embodiedosworld/blocks/devices.py) | `step` 读取和控制的部件 |
| [`blocks/running.py`](../../src/embodiedosworld/blocks/running.py) | 上面那个循环，30 行 |
| [`blocks/store.py`](../../src/embodiedosworld/blocks/store.py) | 按名字查找积木，下载它们的文件 |
| [`scenes/files.py`](../../src/embodiedosworld/scenes/files.py) | 读取场景文件，把每个积木放到位 |
| [`author/block.py`](../../src/embodiedosworld/author/block.py) | 会按下按钮的检查程序 |

接下来[自己写一个](blocks.md#write-a-block)。[壁灯](../../examples/blocks/wall_lamp)只有 20 行。
