# 任务谓词

[检查器](../../src/embodiedosworld/predicates.py)在同一个物理步的边界上计算以下 18 个原子谓词。需要持续成立的条件，使用[测试规则](tasks.md#score-an-episode)表达。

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
| `touching a b` | 两者指定的 geom 之间，或刚体直属的 geom 之间，存在 1 mm 以内的活动刚性接触。不包括 flex。 |
| `ontop a b` | 从 b 指向 a 的接触法线 z ≥ 0.8，相对速度 ≤ 3 cm/s 和 0.3 rad/s。在桌子等固定表面上，a 的质心投影须落在支撑面内。 |
| `in a b` | 稳定支撑在内部底面上。圆柱或盒体的底部可放入 16 边形开口，误差在 1 mm 以内。顶部可以伸出。 |
| `inside a b` | 每个 geom 包围盒的角点，均位于随动的 `<b>_inside` site 内，或位于容器内部从底面到边沿的范围内，误差在 1 mm 以内。对曲面物体的判定偏保守。不检查与搁板的碰撞。 |
| `grasped a`、`released a` | 两根手指均接触，或均不接触。仅一根手指接触时，两个谓词均不成立。 |

## 位姿与运动 {#pose-and-motion}

| 谓词 | 条件 |
| --- | --- |
| `in_region a site` | 刚体原点位于带朝向的盒形 site 内。 |
| `grasped_in_region a site` | 在同一 tick，`in_region` 与 `grasped` 同时成立。 |
| `nextto a b` | 两个不同的刚体，原点水平相距 ≤ 15 cm，竖直相距 ≤ 5 cm。 |
| `open j`、`closed j` | 有限位的关节，从下限起算的行程 ≥ 80% 或 ≤ 5%。 |
| `upright a` | 自身 z 轴与世界 z 轴的夹角在 15° 以内。 |
| `lifted a table` | 包围盒的最低角点高出桌面 ≥ 6 cm。是否抓握另行判定。 |

## 积木 {#blocks}

| 谓词 | 条件 |
| --- | --- |
| `state block property value` | [积木](blocks.md)报告的属性值与给定值相等，例如 `(state ?office:elevator floor 3)` 或 `(state ?line running false)`。各积木的属性见其 `block.json`。属性为列表时（如快递柜中处于开启状态的柜门），列表包含该值即成立。 |

## 容器内容 {#contents}

| 谓词 | 条件 |
| --- | --- |
| `filled a water` | 全部粒子中至少 80% 位于 a 中。 |
| `no_spill a` | 全部粒子均位于 a 中。 |
| `spilled water` | [PBF](liquid.md) 液体的洒出体积大于零，不包括空中的水。 |
| `volume_at_least a threshold` | a 中的 PBF 液体体积达到阈值。阈值单位为 mL，须为有限的非负数。 |

在 BDDL 中，将已声明的阈值对象绑定到一个数值。测试规则可直接写作 `["volume_at_least", "bowl", 64]`。当前液体量通过 `Predicates.volume_ml` 读取。

每颗[刚性珠子](../../src/embodiedosworld/scenes/compose.py)仅计数一次，并优先计入包含它的最窄容器。珠子中心须位于容器壁以内，高出容器外底面 ≥ 6 mm，且低于边沿。逸出的珠子仍计入分母。既无珠子也无液体时，`filled` 和 `no_spill` 均不成立。
