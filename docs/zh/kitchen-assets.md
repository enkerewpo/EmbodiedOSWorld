# 贴图厨房

<Plate photo="textured" alt="贴图厨房中的 Panda" caption="贴图厨房中的 Panda" />

该厨房配有 RoboCasa 的电器，以及七个可由机器人抓起的杯子、碗和瓶子。下载量约为 7 MB。

```sh
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run python -m embodiedosworld.downloads.fetch_render  # optional, better surfaces
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen="real") as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

在测试文件中设置 `"kitchen": "real"`。下载脚本通过 SHA-256 校验[每个文件](../../src/embodiedosworld/downloads/kitchen_assets.json)。下载中断时，重新运行该脚本即可。

## 刚体与关节 {#bodies-and-joints}

偏移量以米为单位，自 `glass` 初始位置的轴线起算。坐标系位于容器底部中心。桌面上还有 `block0` 和 `block1`。

| 刚体 | 相对工位的水平偏移 | 高度 | 内部 site |
| --- | --- | --- | --- |
| `glass` | (0, 0) | .082 | `glass_inside` |
| `cup` | (−.12, 0) | .082 | `cup_inside` |
| `cup2` | (−.12, −.16) | .082 | `cup2_inside` |
| `mug` | (0, −.16)，把手朝向 −Y | .075 | `mug_inside` |
| `bowl` | (.02, .235) | .055 | `bowl_inside` |
| `bottle` | 位于 `counter` 上，世界坐标 (.39, 1.24) | .185 | 密封 |
| `bottle2` | 位于 `counter` 上，世界坐标 (.51, 1.24) | .165 | 密封 |

台面高 0.83 m。被动关节自零位起向正方向打开。滑动关节的单位为米，铰链的单位为弧度。

| 设施 | 关节 | 范围 | 内部 site |
| --- | --- | --- | --- |
| `cabinet` | `cabinet_left`、`cabinet_right` | 0 至 1.57 | `cabinet_inside` |
| `drawer_top`、`drawer_bottom` | 与刚体同名 | 0 至 .39 | `drawer_top_inside`、`drawer_bottom_inside` |
| `fridge` | `fridge_door`、`freezer` | 0 至 π/2，0 至 .45 | `fridge_inside` 覆盖冷藏室第一层搁板 |
| `stove` | `stove_door` | 0 至 π/2 | `stove_inside` 覆盖烤箱 |
| `microwave` | `microwave_door` | 0 至 π/2 | `microwave_inside` |
| `sink` | `sink_spout` | −π/4 至 π/4 | `sink_inside` |

上方橱柜、托盘、蔬果保鲜格和控制旋钮保持固定。水、加热、制冷和毛巾的动力学均未模拟。[测试](../../tests/test_kitchen_real.py)覆盖关节间隙、容器和静置。能否够到取决于所用机器人。

## 署名与修改 {#attribution-and-modifications}

RoboCasa 团队以 [CC BY 4.0 发布 RoboCasa365 素材](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license)。使用时须署名 RoboCasa 团队、提供电器和玻璃杯素材的 Lightwheel AI，以及各物体在 Objaverse 上的原作者。分享这些素材或其衍生作品时，须保留这些素材及后续修改的[来源登记表](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/box_links/box_links_assets.json)、[许可证](https://creativecommons.org/licenses/by/4.0/)和声明。

[适配代码](../../src/embodiedosworld/scenes/kitchen_assets.py)和[布局代码](../../src/embodiedosworld/scenes/kitchen.py)在内存中修改素材。

- [Lightwheel](https://utexas.box.com/s/idbncsadpnaz1jfl4i6m8qejawk7p9pi) 的 Refrigerator032、Stove069（缩放至 91%）、Microwave040（铰链反向）和 Sink002（凸面板）使用本项目设定的关节、区域和动力学参数。
- [GlassCup023](https://utexas.box.com/s/vckqvvkh1z8t69k8qcpcmee6k66stii4) 和 [Objaverse](https://utexas.box.com/s/03eionyo8fk3a9dsksq9jb8du5lqfw8h) 的 cup_5、mug_13、bowl_7、water_bottle_10 和 water_bottle_1 使用本项目设定的缩放、质量和接触参数。项目旋转了马克杯，并为玻璃杯和第二个杯子着色。瓶子保留上游的凸包。敞口容器的底厚 6 mm，由 16 块面板构成。把手由三个盒体组成。site 按内部最宽处划定，因此表示锥度时应使用壁面。
- [贴图](https://utexas.box.com/s/4i85ileasdvstmlln5sbvzptz7keuoy1) wood_grain_1、wood_planks_wall 和 white_square_tiles 平铺在局部表面上。项目缩短了[地柜抽屉](kitchen.md#attribution-and-modifications)的行程。
- [可选的光照和表面效果](rendering.md#assets)使用 [Poly Haven](https://polyhaven.com/license) 和 [ambientCG](https://docs.ambientcg.com/license/) 的 [CC0](https://creativecommons.org/publicdomain/zero/1.0/) 贴图。项目重新映射了钢材，合并了法线贴图和粗糙度贴图，为玻璃着色，并烘焙了光照、遮蔽和反射。渲染图和烘焙结果也须保留厨房素材的署名。
