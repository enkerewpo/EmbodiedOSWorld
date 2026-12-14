# 任务谓词

[检查器](../../src/embodiedosworld/predicates.py)在同一个物理步的边界上计算下面 18 个原子谓词。需要持续成立的条件，用[测试规则](tasks.md#score-an-episode)表达。

```python
from embodiedosworld.predicates import Predicates
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)
    print(Predicates(sim).test("closed", "drawer_top"))  # True
```

## 接触与包含 {#contact-and-containment}

| 谓词 | 条件 |
| --- | --- |
| `touching a b` | 两者指定的 geom 或刚体直属的 geom 之间，有 1 mm 以内的活动刚性接触。不包括 flex。 |
| `ontop a b` | 从 b 指向 a 的接触法线 z ≥ 0.8。相对速度 ≤ 3 cm/s 和 0.3 rad/s。在桌子等固定表面上，a 的质心投影要落在支撑面内。 |
| `in a b` | 稳定地支撑在内部底面上。圆柱或盒体的底部能放进 16 边形开口，误差在 1 mm 以内。顶部可以露出来。 |
| `inside a b` | 每个 geom 包围盒的角点都在随动的 `<b>_inside` site 内，或在容器内部从底面到边沿的范围内，误差在 1 mm 以内。对曲面物体偏严格。不检查与搁板的碰撞。 |
| `grasped a`、`released a` | 两根手指都接触，或都不接触。只有一根手指接触时，两个谓词都不成立。 |

## 位姿与运动 {#pose-and-motion}

| 谓词 | 条件 |
| --- | --- |
| `in_region a site` | 刚体原点在带朝向的盒形 site 内。 |
| `grasped_in_region a site` | 在同一个 tick，`in_region` 和 `grasped` 都成立。 |
| `nextto a b` | 两个不同的刚体，原点水平相距 ≤ 15 cm，竖直相距 ≤ 5 cm。 |
| `open j`、`closed j` | 有限位的关节，从下限算起的行程 ≥ 80% 或 ≤ 5%。 |
| `upright a` | 自身 z 轴与世界 z 轴的夹角在 15° 以内。 |
| `lifted a table` | 包围盒的最低角点高出桌面 ≥ 6 cm。是否抓住要另外检查。 |

## 积木 {#blocks}

| 谓词 | 条件 |
| --- | --- |
| `state block property value` | [积木](blocks.md)报告的状态等于这个值，例如 `(state ?office:elevator floor 3)` 或 `(state ?line running false)`。每个积木有哪些属性，见它的 `block.json`。属性是列表时（如快递柜里开着的门），列表中包含这个值就算成立。 |

## 容器里的东西 {#contents}

| 谓词 | 条件 |
| --- | --- |
| `filled a water` | 全部粒子中至少 80% 在 a 中。 |
| `no_spill a` | 全部粒子都在 a 中。 |
| `spilled water` | [PBF](liquid.md) 液体的洒出体积大于零，不包括空中的水。 |
| `volume_at_least a threshold` | a 中的 PBF 液体体积达到阈值。阈值以 mL 为单位，必须是有限的非负数。 |

在 BDDL 中声明一个阈值对象，再给它绑定数值。测试规则可以直接写 `["volume_at_least", "bowl", 64]`。当前的液体量用 `Predicates.volume_ml` 读取。

每颗[刚性珠子](../../src/embodiedosworld/scenes/compose.py)只计一次，优先计入包含它的最窄的容器。珠子中心必须在容器壁以内，高出容器外底面 ≥ 6 mm，并低于边沿。跑出去的珠子仍计入分母。既没有珠子也没有液体时，`filled` 和 `no_spill` 都不成立。
