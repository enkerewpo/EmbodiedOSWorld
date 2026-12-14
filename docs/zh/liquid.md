# 倒液体

水用粒子模拟，会推动杯子，也会洒出来。在 CPU 上运行需要 C++17 编译器。在 Linux 上，用 NVIDIA GPU 加 `nvcc` 更快。

下面的代码往杯子里装 80 mL 水，并显示水在哪里。

```python
from embodiedosworld.simulation import Simulation

water = {"particles": 512, "volume_ml": 80, "backend": "cpu"}
with Simulation(liquid=water) as sim:
    sim.step(100)
    print(sim.liquid.volumes())
    print(sim.liquid.wrenches["cup"])
    vertices, normals, faces = sim.liquid.mesh()
```

测试文件使用同样的选项。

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

`liquid=True` 默认使用 `cup`、1,024 个粒子、110 mL 和 `auto`。在[贴图厨房](kitchen-assets.md)的工位上，使用 `source="glass"`。没有液体的场景中，`sim.liquid` 为 `None`。启用液体时，去掉顶层的 `particles`，那是旧的珠子选项。

## 读取状态 {#read-the-state}

- `counts()` 和 `volumes()` 按粒子中心归类，每个粒子只计一次。容器优先于水槽。其余粒子中，离工作台面或地面不超过一个粒子间距的算 `spilled`，剩下的算 `flight`。粒子重新落回容器后，这些数字可能减小。
- `Predicates.volume_ml(container)` 读取同样的统计。`filled` 要求达到 80%，`no_spill` 要求全部粒子都在该容器里，`spilled water` 检测当前是否有洒出的水，`volume_at_least` 的单位是 mL。
- `positions` 是只读的 N × 3 float32 世界坐标，单位为米；如果要留用，请复制一份。`wrenches` 保存每个容器在世界坐标系下受到的力（N），后面是绕容器惯性中心的力矩（N·m）。
- `mesh()` 每步缓存一个液面。`embodiedosworld.liquid.surface(positions, spacing)` 返回同样格式的数据：世界坐标顶点、单位法线（float32）和从零开始编号的三角形（int32）。平滑可能会抹掉小水滴，所以评分要按粒子数计算。

## 求解器 {#solver}

对已经执行过 `mj_forward` 的 data，`embodiedosworld.liquid.Liquid(model, data, **options)` 接受同样的设置。`step()` 同时推进刚体和液体。需要最新的位姿变换时，调用 `mj_forward`。`reset()` 在当前位姿重新装满，`close()` 释放缓冲区。两次复位之间，重力和时间步长要保持不变。

第一次使用时会编译 `pbf.cpp`。在 Linux 上，如果有 `nvcc`，`auto` 会选择 CUDA，除非 `CUDA_VISIBLE_DEVICES` 为空或 `-1`。请在启动前设置好设备；没有可用的 GPU 时，强制使用 `cpu`。在 CUDA 上使用 5,000 或 10,000 个粒子时，要明确设置 `backend="cuda"`。

粒子间距等于单个粒子体积（m³）的立方根，密度为 1,000 kg/m³。求解时先做四次密度和壁面投影，再平滑速度。壁面反作用力在 `mj_step1` 和 `mj_step2` 之间加到 `xfrc_applied`。容器由分开的凸面板拼成，所以能保持敞口。机器人连杆、织物、橱柜和无关的物品不与水发生作用。运动太快时，水可能穿过薄壁。粒子的邻居数量超出上限时会抛出异常。

运行 `uv run pytest -q tests/test_pbf.py`，检查受力耦合、粒子归属和液面。评分测试见[液体测试](../../tests/test_liquid_episode.py)。
