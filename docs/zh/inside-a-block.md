# 积木的工作原理 {#how-a-block-works}

一个积木是一个 Python 类，包含两个方法。`build` 负责构建物体，仅运行一次。`step` 在每 1 ms 仿真时间运行一次，决定随后发生的事件。本页以售货机为例，说明从其文件到饮料罐落入取货口的全过程。

## 一个物体的三个方面 {#one-thing-three-sides}

<Inside />

这三个方面均来自 `build` 中的同一组代码。每一行说明一个部件是什么、位于何处、尺寸多大，仿真器据此确定其外观、碰撞对象和可运动性。

| `build` 中的一行 | 外观 | 机器人接触的对象 | 运动方式 |
| --- | --- | --- | --- |
| `a.box` | 一块烤漆面板 | 同一块面板 | 不运动 |
| `a.picture` | 印刷的标签 | 无 | 不运动 |
| `a.button` | 带发光圈和数字的按钮帽 | 按钮帽 | 装有弹簧，可按入 5 mm |
| `a.joint` | 放入其中的内容 | 同样的内容 | 由手拉动，例如抽屉和门 |
| `a.motor` | 放入其中的内容 | 同样的内容 | 向目标位置运动，具有最高速度和最大力 |
| `a.display` | 数字 | 无 | 相应的数字亮起 |
| `a.scan` | 带贴图的三维模型 | 无，添加 `a.collide` 后才有 | 随其所在的部件运动 |

大型模型通过最后一行引入。扫描模型的三角面过多，不适合直接计算碰撞，因此在其实体部位放置若干不可见的方块代替。将扫描模型放入活动部件后，它随该部件运动。具体步骤见[使用自定义模型和贴图](models.md)。

## 位置约定 {#where-things-are}

单位均为米。原点位于地面上积木的正中。从正面观察，`x` 向右，`y` 向后，`z` 向上，因此正面朝向 `-y`。

```python
#                x     y     z     middle of the button
a.button("key_1", (.305, -.39, 1.28), label=1)
```

无需换算坐标。门和抽屉内的部件按关闭状态下的位置书写，使用同一套米制坐标。整个积木再由场景放置。

```json
{"block": "vending_machine", "name": "drinks",
 "at": [4, 2], "turn": 90},
{"block": "bottle", "on": "office:lobby", "at": [0.2, 0]}
```

`at` 和 `turn` 决定积木在地面上的位置和朝向。指定 `on` 时，`at` 自另一个积木所提供位置的中心起算，例如桌面或房间。一个积木可包含其他积木：建筑包含电梯，电梯包含门和按钮。其余约定见[坐标系与单位](coordinates.md)。

## 颜色、材质与贴图 {#colors-materials-and-textures}

每个形状的第一个参数是表面材质的名称，例如 `enamel`、`steel`、`oak`、`pane`。代码内置 50 余种，积木也可自行定义。

```python
brick = a.finish("brick", color=self.files["Diffuse.jpg"],
                 roughness=self.files["Rough.jpg"],
                 normal=self.files["nor_gl.jpg"], tile=1.2)
a.wall(brick, x=(0, 6), y=(0, .3), z=(0, 3))
```

`tile` 表示一张照片覆盖的边长（单位为米）。因此矮墙和高墙上的砖尺寸相同，也无需手工展开表面。扫描模型保留其自带的贴图。

三种渲染器读取同一份材质列表。[Classic](rendering.md) 仅使用纯色，Filament 和 Cycles 使用照片提供颜色、凹凸和粗糙度。

`self.files` 包含 `block.py` 旁的全部文件，以及 `block.json` 中登记了地址的全部文件。已登记的文件在场景首次用到时下载。各类文件的位置见[文件位置表](models.md#where-the-files-are)。

## 从按下按钮到饮料落下 {#function}

<Loop />

以下为售货机 `step` 的简化版本：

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

为物体赋予功能需要三部分：读取的内容、记忆的内容和控制的对象。

| 读取 | 记忆 | 控制 |
| --- | --- | --- |
| `button.pressed`、`button.down` | 自定义属性，例如 `self.chosen` | `motor.target` |
| `sensor.occupied` | `self.time`，单位为秒 | `light.on` |
| `motor.position`、`motor.blocked` | | `display.show(…)` |
| | | `belt.speed` |

`self.state` 向外界提供当前状态。任务可查询该状态，例如 `(state ?drinks tray full)`。

**使用电机而不直接设置位置的原因。** 若直接将门设为“打开”，门会瞬间跳变，并穿过挡在途中的机器人。电机的推力有上限，因此电梯门遇到机器人时会停止，随后重新打开。

## 验证方法 {#how-we-know-that-it-works}

`block.json` 写明每个按钮的效果，例如按下 `key_1` 后 4 s 内取货口中出现饮料罐。检查程序构建积木，以 4 N 的力按下每个按钮，并等待该效果出现。

```sh
uv run eow block vending_machine --output out/vending
```

## 对应源码 {#where-this-is-in-the-code}

| 文件 | 作用 |
| --- | --- |
| [`blocks/library/`](https://github.com/enkerewpo/EmbodiedOSWorld/tree/main/src/embodiedosworld/blocks/library) | 全部积木，每个积木一个文件夹。建议从 [`vending_machine`](../../src/embodiedosworld/blocks/library/devices/vending_machine/block.py) 开始 |
| [`blocks/block.py`](../../src/embodiedosworld/blocks/block.py) | 每个积木具备的内容：大小、选项、可放置位置、状态 |
| [`blocks/builder.py`](../../src/embodiedosworld/blocks/builder.py) | `build` 中的 `a`：形状、材质、图片、扫描模型、电机、按钮 |
| [`blocks/devices.py`](../../src/embodiedosworld/blocks/devices.py) | `step` 读取和控制的部件 |
| [`blocks/running.py`](../../src/embodiedosworld/blocks/running.py) | 上述循环，共 30 行 |
| [`blocks/store.py`](../../src/embodiedosworld/blocks/store.py) | 按名称查找积木，下载其文件 |
| [`scenes/files.py`](../../src/embodiedosworld/scenes/files.py) | 读取场景文件，将每个积木放置到相应位置 |
| [`author/block.py`](../../src/embodiedosworld/author/block.py) | 按下按钮的检查程序 |

下一步可[自行编写一个积木](blocks.md#write-a-block)。[壁灯](../../examples/blocks/wall_lamp)仅 20 行代码。

## 灯具

`a.light("lamp", (0, -.05, 1.6), (.16, .24), lumens=800, kelvin=3000)`
创建暖色灯具。`lumens` 表示光通量，默认为零，此时仅显示发光外观，适用于指示灯。
`kelvin` 表示色温，默认为 4000。设置返回设备的 `on` 属性即可切换开关。
场景设置 `light` 后，灯具从玻璃表面照亮周围环境，并随所属部件移动。
按钮、LED 和屏幕保留原有的指示功能。
