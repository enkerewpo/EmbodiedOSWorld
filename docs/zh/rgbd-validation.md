# 跨机器 RGB-D 一致性检查

本检查用于衡量两条渲染路径在**相同物理状态和相机标定**下是否一致。通过结论仅适用于所提供的图像对，不能推广到所有场景、其他相机、动态运行过程、渲染器整体等价，也不能说明依赖像素的智能体得分可比。

## 1. 采集前声明容差

保存一个包含全部六个字段的容差文件。以下是用于说明的严格初始值，**并非推荐的基准阈值**：

```json
{
  "rgb_absolute": 2,
  "max_bad_rgb_fraction": 0.0,
  "depth_absolute_m": 0.005,
  "max_bad_depth_fraction": 0.0,
  "max_depth_mask_mismatch_fraction": 0.0,
  "min_joint_depth_fraction": 0.9
}
```

容差应依据会改变科学结论的误差来设定。例如，按最小操作物体确定可接受的深度误差，并用留出的帧集合和目标视觉策略标定 RGB 容差。评估候选设备之前，先记录容差和样本编号。不得在候选设备通过之前调整容差。

## 2. 导出成对观测

在两台机器上选用相同的场景与素材、确定性的初始条件和控制 tick、物理状态及相机。两边使用同一显式观测档位，不允许自动回退。以一台机器上的 Classic 作为参考、另一台机器上的 Classic 作为候选为例：

```sh
# Reference machine
EOW_RENDERER=classic uv run --locked python scripts/capture_rgbd.py out/reference --ticks 0 200 400

# Candidate machine
EOW_RENDERER=classic uv run --locked python scripts/capture_rgbd.py out/candidate --ticks 0 200 400
```

将两个输出目录复制到用于比较的机器上。该命令默认使用 Panda 桌面场景；如需检查其他夹具，可使用 `--scene modeled-kitchen` 或场景 JSON 路径。`--ticks 0` 只采集初始化后的场景，不推进仿真。同一 tick 的 RGB 和深度在两次采集之间不推进仿真。`index.json` 记录采集文件名与 tick 和相机的对应关系。

脚本对编译后的 MuJoCo 模型和积分状态向量计算哈希，而不是对场景路径计算。不同的编译器或依赖构建可能由等价的源文件得到不同的模型摘要。此时应视为比较受阻，而不是覆盖其来源记录。若协议要求完全一致，应使用相同的构建和输入。MJB 摘要不涵盖仅供渲染器使用的外部资源，如烘焙光照；使用这类资源时需另行固定并记录。

自定义夹具按相同的采集规则，通过库 API 导出：

```python
from embodiedosworld.validation.rgbd import save_observation

save_observation(
    "reference.npz",
    rgb=rgb,                         # H×W×3 uint8, RGB channel order
    depth_m=depth_m,                 # H×W float32/64, optical-axis depth in meters
    intrinsics=K,                    # 3×3 K for these exact output pixels
    world_from_camera=T_world_cam,   # 4×4, optical camera (+X right, +Y down, +Z forward)
    scene_id=scene_id,
    camera_id=camera_id,
    scene_sha256=scene_sha256,
    state_sha256=state_sha256,
    provenance={
        "renderer": renderer,
        "render_profile": render_profile,
        "mujoco_version": mujoco_version,
        "revision": revision,
    },
)
```

深度须保持声明的单位和约定，不得以原始深度缓冲值或欧氏距离代替。无效采样点使用 0 或 NaN。两台机器须使用同一套有文档的哈希方法：场景摘要须覆盖实际生效的场景描述及其引用的素材，状态摘要须覆盖采集时的规范物理状态（包括可变的场景输入和仿真时间）。不得只对文件名计算哈希，也不得把一台机器的元数据复制到另一台。已知时，在来源信息中记录实际的图形后端、设备、图形驱动和设置。文件为带版本号、不使用 pickle 的 NPZ，来源信息为键排序的 JSON；保存时不会覆盖已有的采集结果。

## 3. 比较并保留 JSON 结果

```sh
uv run --locked python -m embodiedosworld.validation.rgbd \
  out/reference/00000200-external.npz out/candidate/00000200-external.npz \
  --tolerances limits.json
```

- **须完全一致：** 场景 ID 与摘要、状态摘要、相机 ID、图像尺寸、内参矩阵、相机位姿和观测档位。任一项不一致即不进行像素比较，也不做缩放、重新对齐或重新标定。
- **RGB 误差：** 任一通道在 0–255 范围内相差超过 `rgb_absolute` 时，该像素记为不合格。分母为全部像素。
- **深度误差：** 深度绝对差超过 `depth_absolute_m` 时，该像素记为不合格；分母为两次采集深度均有效的像素。有效掩码不一致比例和最低共同有效比例以全部像素为分母。两边深度都缺失不能算作一致。
- **退出码 0：** 该样本通过。**退出码 1：** 该样本超出容差。**退出码 2：** 输入无效或缺失、采集不兼容，或深度覆盖不足。报告会区分这些原因。

若要据此对硬件下结论，须将事先声明的测试集与实际 CPU 和 GPU 运行配对，覆盖遮挡边界、处于阴影中或运动的物体，以及策略使用的每个相机和模式。不一致和证据不足的情况均应保留在审计记录中。基准成功率和调度指标应在单独的固定协议运行中比较；渲染器计时或固定位姿下的像素一致都不能作为这些指标的证据。仅作用于观察画面的自适应画质不应改变基准观测。
