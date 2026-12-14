# 渲染档位与硬件光追

建议先运行[普通快速开始](setup.md)。它不会安装 RTX 运行时，也不会编译原生光追组件，不需要 NVIDIA GPU。不设置 `EOW_RENDER_PROFILE` 时，旧有渲染器和质量设置保持不变。

| `EOW_RENDER_PROFILE` | RGB 与深度 | 用途 |
| --- | --- | --- |
| `nogpu` | 软件 OpenGL 的 Classic RGB-D | 固定 CPU 基线。Linux 和 WSL 用 OSMesa；macOS 需软件上下文，Windows 需 Mesa 软件 OpenGL。 |
| `gpu-fast` | Filament 快速光栅 RGB，Classic 深度 | 开销较低的光栅化。 |
| `gpu-pbr` | Filament 真实感 PBR 光栅 RGB，Classic 深度 | 更高质量的光栅观测，不是硬件光追。 |
| `realtime-rt` | 硬件光追后端的 RGB-D | 用于驱动与显卡支持的交互式试验。 |
| `pathtrace-reference` | OVRTX 离线路径追踪 RGB-D | 每像素固定 32 个样本的参考档。使用锁步，不使用 `--clock realtime`。 |

显式档位优先于 `EOW_RENDERER` 和 `EOW_RENDER_QUALITY`，不会静默切换算法。Filament 档位名称并不证明硬件加速，请检查实际渲染设备。请在启动 Python 或 worker **之前**设置变量。PowerShell 写法如 `$env:EOW_RENDER_PROFILE = "nogpu"`。

在 Linux 与 Windows 中，显式 `nogpu` 尽量为仿真留出一个 CPU，默认 llvmpipe 线程上限为八个。可在启动前通过 `LP_NUM_THREADS` 覆盖。

## 探测光追后端

在仓库根目录安装所需后端后运行：

```sh
uv run --locked eow render-capabilities --require raytrace
```

命令以 JSON 返回探测记录和选中的后端。即使不可用也会输出 JSON；加 `--require raytrace` 时不可用退出码为 2。每个探测都必须通过小型原生 RGB-D 绘制，不能仅依据 Python 导入成功、加载器、显卡型号或驱动声明。探测离线档时加 `--profile pathtrace-reference`。

`EOW_RT_BACKEND=auto` 在 Apple Silicon 上尝试 **Metal RT**，原生 Linux 上按顺序尝试 **OVRTX、Vulkan RT**，Windows 和 WSL 上只尝试 **Vulkan RT**。本项目不在 WSL 下启用 OVRTX。科研运行建议指定后端；探测时可用 `--backend`，指定的后端失败时不会改用其他渲染器。

### Metal RT（macOS）

需要 [Apple GPU Family 9 硬件光追](https://developer.apple.com/videos/play/tech-talks/111375/)（M3 级或更新）、macOS 14 或更新以及 Xcode 命令行工具：

```sh
uv run --locked python -m embodiedosworld.rendering.metal_rt_backend --build
uv run --locked eow render-capabilities --backend metal-rt --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt ./quickstart
```

较早的 Apple GPU 如有可用驱动，仍可使用普通光栅或软件渲染，但不作为硬件 Metal RT。

### Vulkan RT（Linux、Windows 及具备相应能力的 WSL）

需要支持的厂商驱动，以及带 CMake、C++ 工具链和着色器编译器的 Vulkan SDK。运行时要求设备支持 [Vulkan 加速结构和光线查询](https://docs.vulkan.org/guide/latest/extensions/ray_tracing.html)。编译并探测可选后端：

```sh
cmake -S src/embodiedosworld/rendering/vulkan_rt -B build/vulkan-rt
cmake --build build/vulkan-rt --config Release
uv run --locked eow render-capabilities --backend vulkan-rt --require raytrace
```

Linux 下运行 `EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=vulkan-rt ./quickstart`。Windows 下先设置 `$env:EOW_RENDER_PROFILE = "realtime-rt"` 和 `$env:EOW_RT_BACKEND = "vulkan-rt"`，再运行 `./quickstart.cmd`。若使用其他构建目录，可通过 `EOW_VULKAN_RT_LIBRARY` 和 `EOW_VULKAN_RT_SHADER` 分别指定库和编译后的着色器。

WSL2 的 CPU 档使用 `EOW_RENDER_PROFILE=nogpu` 和 Linux 的 `libosmesa6`。若希望用 GPU 光栅化，安装支持 [WSLg 虚拟 GPU OpenGL](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps) 的宿主驱动。Filament 在 WSL 默认选 OpenGL，也可显式设置 `EOW_FILAMENT_API=opengl`，并检查实际渲染设备是否是虚拟 GPU，而不是 Mesa 软件渲染。WSL 中 OpenGL 或 CUDA 可用，**不代表** Vulkan 光追可用。只有 Vulkan 探测通过才使用 `vulkan-rt`；否则应改用光栅档位，或在 Windows 宿主或原生 Linux 下运行 Vulkan RT。

### NVIDIA OVRTX（仅原生 Linux）

查看 [NVIDIA OVRTX 0.7 的硬件与驱动要求](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html)，并只在要运行光追的机器上安装可选 SDK：

```sh
uv sync --locked
uv pip install ovrtx==0.7.0.1794596436 ovstage==0.4.0.1794520352
uv run --locked eow render-capabilities --backend ovrtx --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx ./quickstart
```

首次绘制可能耗时数分钟编译着色器。再次运行 `uv sync` 可能移除手动安装的可选包。需要离线参考时，使用 `EOW_RENDER_PROFILE=pathtrace-reference EOW_RT_BACKEND=ovrtx` 配合锁步 worker 或 Python 相机接口。离线参考使用 OVRTX PathTracing，而不是实时降噪渲染模式。

## 对比试验

对比时请固定**档位和实际后端**、场景、相机采样时序、分辨率与时钟模式，并保存设备、驱动和画面设置。不同后端的光照、着色和采样算法可能不同；同是 `realtime-rt` 不代表画面可互换。探测成功或选择此档位也不保证达到实时期限。

使用 [`eow serve`](connect.md) 的 `--no-observer-video` 可跳过与智能体无关的观察相机与视频编码，而不改变智能体观测。用相同任务分别对比观测延迟、吞吐量及 RGB 和深度一致性。缺少支持或遇到不支持的场景时必须报告失败。小型探测通过不等于所有场景和相机组合都已验证。
