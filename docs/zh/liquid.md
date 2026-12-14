# 倒液体

水以粒子模拟，可推动杯子，也可能洒出。在 CPU 上运行需要 C++17 编译器。在 Linux 上，使用带 `nvcc` 的 NVIDIA GPU 速度更快。

以下代码向杯中注入 80 mL 水，并显示水的位置：

```python
from embodiedosworld.simulation import Simulation

water = {"particles": 512, "volume_ml": 80, "backend": "cpu"}
with Simulation(liquid=water) as sim:
    sim.step(100)
    print(sim.liquid.volumes())
    print(sim.liquid.wrenches["cup"])
    vertices, normals, faces = sim.liquid.mesh()
```

测试文件使用相同的选项：

```json
{
  "liquid": {
    "source": "cup",
    "volume_ml": 80,
    "particles": 512,
    "backend": "cpu"
  }
}
```

`liquid=True` 的默认值为 `cup`、1,024 个粒子、110 mL 和 `auto`。在[贴图厨房](kitchen-assets.md)的工位上，使用 `source="glass"`。无液体的场景中，`sim.liquid` 为 `None`。启用液体时，应省略顶层的 `particles`（旧版珠子选项）。

## 读取状态 {#read-the-state}

- `counts()` 和 `volumes()` 按粒子中心归类，每个粒子仅计一次。容器的优先级高于水槽。其余粒子中，距工作台面或地面不超过一个粒子间距的计为 `spilled`，其他计为 `flight`。粒子重新落回容器后，这些计数可能减小。
- `Predicates.volume_ml(container)` 读取相同的统计量。`filled` 要求达到 80%，`no_spill` 要求全部粒子位于该容器内，`spilled water` 检测当前是否存在洒出的水，`volume_at_least` 的单位为 mL。
- `positions` 为只读的 N × 3 float32 世界坐标，单位为米；如需保留，应复制一份。`wrenches` 保存每个容器在世界坐标系下受到的力（N），其后为绕该容器惯性中心的力矩（N·m）。
- `mesh()` 每步缓存一个液面。`embodiedosworld.liquid.surface(positions, spacing)` 返回相同格式的数据：世界坐标顶点、单位法线（float32）和从零开始编号的三角形（int32）。平滑可能抹去小水滴，因此评分应按粒子数计算。

## 求解器 {#solver}

对已执行过 `mj_forward` 的 data，`embodiedosworld.liquid.Liquid(model, data, **options)` 接受相同的设置。`step()` 同时推进刚体和液体。需要更新后的位姿变换时，调用 `mj_forward`。`reset()` 在当前位姿重新装满液体，`close()` 释放缓冲区。两次复位之间，重力和时间步长应保持不变。

首次使用时编译 `pbf.cpp`。在 Linux 上，若有 `nvcc`，`auto` 选择 CUDA，除非 `CUDA_VISIBLE_DEVICES` 为空或为 `-1`。应在启动前设置好设备；没有可用 GPU 时，强制使用 `cpu`。在 CUDA 上使用 5,000 或 10,000 个粒子时，须显式设置 `backend="cuda"`。

粒子间距等于单个粒子体积（m³，按密度 1,000 kg/m³ 计算）的立方根。求解时先进行四次密度和壁面投影，再平滑速度。壁面反作用力在 `mj_step1` 和 `mj_step2` 之间叠加到 `xfrc_applied`。容器由分离的凸面板拼成，因此保持敞口。机器人连杆、织物、橱柜和无关的物品不与水发生相互作用。运动过快时，水可能穿过薄壁。邻居数量溢出时抛出异常。

运行 `uv run pytest -q tests/test_pbf.py` 可检查受力耦合、粒子归属和液面。评分测试见[液体测试](../../tests/test_liquid_episode.py)。
