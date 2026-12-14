# 贴图厨房

<Plate photo="textured" alt="贴图厨房中的 Panda" caption="贴图厨房中的 Panda" />

这个厨房带有 RoboCasa 的电器，还有七个机器人能拿起来的杯子、碗和瓶子。下载量约 7 MB。

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py  # optional, better surfaces
```

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen="real") as sim:
    sim.step(500)
    overview = Camera(sim, "kitchen").render()
```

在测试文件中设置 `"kitchen": "real"`。下载脚本用 SHA-256 检查[每个文件](../../src/embodiedosworld/downloads/kitchen_assets.json)。如果下载中断，重新运行即可。

## 刚体与关节 {#bodies-and-joints}

偏移量以米为单位，从 `glass` 初始位置的轴线算起。坐标系原点在容器底部中心。桌上还有 `block0` 和 `block1`。

| 刚体 | 相对工位的水平偏移 | 高度 | 内部 site |
| --- | --- | --- | --- |
| `glass` | (0, 0) | .082 | `glass_inside` |
| `cup` | (−.12, 0) | .082 | `cup_inside` |
| `cup2` | (−.12, −.16) | .082 | `cup2_inside` |
| `mug` | (0, −.16)，把手朝 −Y | .075 | `mug_inside` |
| `bowl` | (.02, .235) | .055 | `bowl_inside` |
| `bottle` | 在 `counter` 上，世界坐标 (.39, 1.24) | .185 | 密封 |
| `bottle2` | 在 `counter` 上，世界坐标 (.51, 1.24) | .165 | 密封 |

台面高 0.83 m。无动力的关节从零开始，向正方向打开。滑动关节的单位是米，铰链的单位是弧度。

| 设施 | 关节 | 范围 | 内部 site |
| --- | --- | --- | --- |
| `cabinet` | `cabinet_left`、`cabinet_right` | 0 到 1.57 | `cabinet_inside` |
| `drawer_top`、`drawer_bottom` | 与刚体同名 | 0 到 .39 | `drawer_top_inside`、`drawer_bottom_inside` |
| `fridge` | `fridge_door`、`freezer` | 0 到 π/2，0 到 .45 | `fridge_inside` 覆盖冷藏室第一层搁板 |
| `stove` | `stove_door` | 0 到 π/2 | `stove_inside` 覆盖烤箱 |
| `microwave` | `microwave_door` | 0 到 π/2 | `microwave_inside` |
| `sink` | `sink_spout` | −π/4 到 π/4 | `sink_inside` |

上方橱柜、托盘、保鲜盒和控制旋钮是固定的。没有模拟水、加热、制冷和毛巾的动力学。[测试](../../tests/test_kitchen_real.py)覆盖了关节间隙、容器和静置。能否够到取决于机器人。

## 署名与修改 {#attribution-and-modifications}

RoboCasa 团队以 [CC BY 4.0 发布 RoboCasa365 素材](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/README.md#license)。请为 RoboCasa 团队、提供电器和玻璃杯素材的 Lightwheel AI，以及各物体在 Objaverse 上的原作者署名。分享这些素材或其衍生作品时，请保留[来源登记表](https://github.com/robocasa/robocasa/blob/8471065f52d088a0070d310c0d6ed599d099089e/robocasa/models/assets/box_links/box_links_assets.json)、[许可证](https://creativecommons.org/licenses/by/4.0/)，以及对这些修改和后续修改的说明。

[适配代码](../../src/embodiedosworld/scenes/kitchen_assets.py)和[布局代码](../../src/embodiedosworld/scenes/kitchen.py)在内存中修改素材。

- [Lightwheel](https://utexas.box.com/s/idbncsadpnaz1jfl4i6m8qejawk7p9pi) 的 Refrigerator032、Stove069（缩放到 91%）、Microwave040（铰链反向）和 Sink002（凸面板）使用我们自己的关节、区域和动力学参数。
- [GlassCup023](https://utexas.box.com/s/vckqvvkh1z8t69k8qcpcmee6k66stii4) 和 [Objaverse](https://utexas.box.com/s/03eionyo8fk3a9dsksq9jb8du5lqfw8h) 的 cup_5、mug_13、bowl_7、water_bottle_10 和 water_bottle_1 使用我们自己的缩放、质量和接触参数。我们旋转了马克杯，并给玻璃杯和第二个杯子上了色。瓶子保留上游的凸包。敞口容器有 6 mm 厚的底和 16 块面板。把手由三个盒体组成。site 按内部最宽处划定，所以计算锥度时要以壁面为准。
- [纹理](https://utexas.box.com/s/4i85ileasdvstmlln5sbvzptz7keuoy1) wood_grain_1、wood_planks_wall 和 white_square_tiles 平铺在我们自己的表面上。我们缩短了[地柜抽屉](kitchen.md#attribution-and-modifications)的行程。
- [可选的光照和表面效果](rendering.md#assets)使用 [Poly Haven](https://polyhaven.com/license) 和 [ambientCG](https://docs.ambientcg.com/license/) 的 [CC0](https://creativecommons.org/publicdomain/zero/1.0/) 贴图。我们重新映射了钢材，合并了法线和粗糙度贴图，给玻璃着色，并烘焙了光照、遮蔽和反射。渲染图和烘焙结果也要保留厨房素材的署名。
