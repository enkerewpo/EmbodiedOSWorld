# 渲染档位与硬件光追

建议先运行[普通快速开始](setup.md)。它不安装 RTX 运行时，也不要求 NVIDIA GPU。不设置 `EOW_RENDER_PROFILE` 时，原有渲染器和质量设置保持不变。

| `EOW_RENDER_PROFILE` | RGB | 深度 | 用途 |
| --- | --- | --- | --- |
| `nogpu` | MuJoCo Classic 软件 OpenGL | MuJoCo Classic | 固定的 CPU 渲染基线。Linux 安装 OSMesa；Windows 需可用的 Mesa 软件 OpenGL；macOS 需可创建软件渲染上下文。 |
| `gpu-fast` | Filament 快速光栅化 | MuJoCo Classic | 使用较轻的画面设置提高吞吐量。 |
| `gpu-pbr` | Filament 真实感 PBR 光栅化 | MuJoCo Classic | 更高质量的光栅画面，不强制要求 RTX 显卡。 |
| `realtime-rt` | NVIDIA OVRTX 实时路径追踪 | OVRTX 轴向深度 | 支持的 NVIDIA Linux 主机上，使用可选的硬件光追观测。 |

显式档位优先于 `EOW_RENDERER` 和 `EOW_RENDER_QUALITY`，不会静默切换渲染器。两个 Filament 档位指定的是算法，不是性能保证；声明 GPU 加速前请检查记录的渲染设备。请在启动 Python 或 worker **之前**设置档位。在 PowerShell 中可用 `$env:EOW_RENDER_PROFILE = "nogpu"`。

科研对比时，不将不同档位当作相同观测。请固定档位、分辨率、场景、相机采样时序和时钟模式，并记录真实的渲染器与驱动。单张显卡上通过验证，不代表不同显卡或软件渲染器的 RGB 逐像素一致。`realtime-rt` 表示使用实时路径追踪模式，不保证达到实时性能；须在实际场景中测速。

## 可选 RTX 安装（Linux）

先检查 [NVIDIA OVRTX 0.7 的硬件与驱动要求](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html)。本仓库的第一版仅在 Linux 上启用该后端，暂未提供 AMD、Intel、Metal 或直接的 OptiX 后端。其他平台仍可使用可用的 Classic 或 Filament 路径。

仅在 RTX 机器的仓库根目录安装可选 SDK，然后实际测试渲染：

```sh
uv sync --locked
uv pip install ovrtx==0.7.0.1794596436 ovstage==0.4.0.1794520352
uv run --locked eow render-capabilities --require raytrace
```

`render-capabilities` 即使在光追不可用时也会输出 JSON；加上 `--require raytrace` 后，不可用时退出码为 2。成功结果表示后端实际绘制了一帧小型 RGB-D 图，而不是仅导入 Python 包。`EOW_RT_BACKEND=auto` 只选择通过测试的后端；也可用 `--backend ovrtx` 单独检查。首次渲染可能需要数分钟编译着色器。重新执行 `uv sync` 可能移除手动安装的可选软件包；如果探测报告缺少它们，请重新安装。

以硬件光追档位运行第一个评分测试：

```sh
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx ./quickstart
```

自行设计试验时，在[启动 worker](connect.md)前设置相同的环境变量。若只测量传感器处理性能，可给 `eow serve` 加上 `--no-observer-video`，跳过独立观察相机的渲染和视频编码，不改变智能体收到的画面。缺少软件包、探测失败或遇到不支持的场景时，任务应明确失败，不能将光栅化结果标记为光追。使用结果前检查 `result.json` 与 worker 日志。

第一版转换刚体网格和常规 PBR 材质，保留 HDR 环境光，不复用 Filament 的灯光布置或烘焙光照。动态液体和柔性网格会被拒绝；玻璃及其他传感器光学仍需单独验证。详见[硬件 RGB-D 验收](../rt-validation.md)。
