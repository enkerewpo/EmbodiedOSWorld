# 精简厨房

<Plate photo="compact" alt="精简厨房中的 Panda" caption="精简厨房中的 Panda" />

该小型厨房设有冰箱、橱柜、两个抽屉、水槽，并配有一个密封的瓶子和一条布毛巾。[第一个测试](first-episode.md)使用该厨房。

```sh
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

如需可打开的电器，参见[建模厨房](modeled-kitchen.md)和[贴图厨房](kitchen-assets.md)。

## 几何与控制 {#geometry-and-controls}

台面朝向 −Y，高度为 0.83 m。瓶子的初始位置与杯子相距沿 X 方向 170 mm、沿 Y 方向 75 mm。毛巾质量为 60 g，未经标定，采用 4 × 3 的 flex 网格。所有关节的初始位置均为关闭状态的零位，沿正方向打开。

| 设施 | 关节 | 上限 | 内部 site |
| --- | --- | --- | --- |
| 冰箱 | `fridge_door` | 1.65 rad | `fridge_inside` |
| 橱柜 | `cabinet_left`、`cabinet_right` | 各 1.57 rad | `cabinet_inside` |
| 上抽屉 | `drawer_top` | 0.42 m | `drawer_top_inside` |
| 下抽屉 | `drawer_bottom` | 0.42 m | `drawer_bottom_inside` |
| 水槽 | 固定 | — | `sink_inside` |

抽屉的 site 随托盘移动。`fridge_inside` 覆盖所有搁板，因此需单独检查接触。水龙头无水源供应。固定安装的机械臂可达范围有限。

## 署名与修改 {#attribution-and-modifications}

[下载脚本](../../src/embodiedosworld/downloads/fetch_kitchen.py)按版本 `8471065f52d088a0070d310c0d6ed599d099089e` 校验文件长度和 SHA-256。如需替代默认目录 `third_party/kitchen`，应在运行上述两条命令和仿真时均设置 `EMBODIEDOSWORLD_KITCHEN`。缓存的文件保持不变，支持离线使用。

RoboCasa 团队以 [CC BY 4.0 发布 RoboCasa365 素材](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license)，以 [MIT 发布代码](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/LICENSE)。再次分发时，须保留团队署名、来源、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，以及本页及后续的修改说明。完整条款见[许可文本](https://creativecommons.org/licenses/by/4.0/legalcode.en)。

| 原始素材 | 字节数 | 用途与修改 |
| --- | ---: | --- |
| [橱柜](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_hinge.xml) | 2,397 | 保留柜体几何，调整转轴位置，并将左铰链的轴反向，使打开方向为正。 |
| [抽屉](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/drawer.xml) | 2,689 | 缩放柜体和托盘以留出间隙，反向滑动轴，限制行程，并添加前面板。 |
| [Shaker 门板](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/cabinets/cabinet_panels/shaker.xml) | 1,514 | 调整门板和镶边的朝向和大小，并在橱柜两侧镜像。 |
| [条形拉手](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/handles/bar_handle.xml) | 851 | 将圆柱缩放至 75%，并旋转抽屉拉手。 |
| [大理石](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/fixtures/counters/counter_with_opening/visuals/marble.png) | 68,301 | 图像未修改，平铺于台面。 |
| **合计** | **75,752** | 文件本身的大小，不含网络开销和机器人模型。 |

材质、接触、名称、site、布局和其余模型由 EmbodiedOSWorld 提供。仅素材来自上游框架。

上游框架由 Soroush Nasiriany、Sepehr Nasiriany、Abhiram Maddukuri 和 Yuke Zhu 在 [RoboCasa365](https://arxiv.org/abs/2603.04356) 中介绍，发表于 ICLR 2026。
