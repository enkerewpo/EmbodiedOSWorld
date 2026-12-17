# 渲染档位与硬件光线追踪

## 设置表 {#setup}

| 计算机 | 建议选择 | 光线追踪（开发中） |
| --- | --- | --- |
| 无 GPU | `nogpu` | 不支持 |
| M1 或 M2 Mac | `gpu-pbr` | 不支持 |
| M3 或更新的 Mac | `gpu-pbr` | `metal-rt` |
| 配有 Vulkan GPU 的 Linux | `gpu-pbr` | `vulkan-rt`，NVIDIA RTX 显卡也可选 `ovrtx` |
| 配有 GPU 的 Windows | `gpu-pbr` | `vulkan-rt` |
| WSL2 | `nogpu`；WSLg 可访问 GPU 时选 `gpu-pbr` | 通过探测后可选 `vulkan-rt` |

`gpu-pbr` 使用 GPU 上的 Filament。`nogpu` 在 Linux 和 WSL2 上使用 CPU 运行 Filament，在 macOS 和 Windows 上使用 Classic。请先完成[基础设置](setup.md)，再在同一终端中设置档位并启动程序。

macOS、Linux 和 WSL2：

```sh
export EOW_RENDER_PROFILE=gpu-pbr
eosworld quickstart
```

Windows（PowerShell）：

```powershell
$env:EOW_RENDER_PROFILE = "gpu-pbr"
eosworld quickstart
```

使用光线追踪时，先构建或安装一次相应的[后端](#backend-details)，再指定其名称：

```sh
export EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt
eosworld quickstart
```

在 WSL2 上使用 `gpu-pbr` 时，还需设置 `EOW_FILAMENT_API=opengl`。

在 Ubuntu 和 WSL2 上，`nogpu` 需要安装两个软件包：

```sh
sudo apt-get install -y mesa-vulkan-drivers libosmesa6
```

前者包含 lavapipe，即在 CPU 上运行的 Vulkan 驱动；未安装时，`nogpu` 使用 Classic。后者用于生成深度图。`nogpu` 不会使用 GPU。若已自行设置 `VK_DRIVER_FILES` 或 `VK_ICD_FILENAMES`，则保留该设置。在 Windows 上，`nogpu` 需要 Mesa 软件 OpenGL。

## 选择档位 {#levels}

![同一个厨房由 fast、quality 与 Cycles 渲染的画面](https://embodiedos.world/media/render-levels.jpg)

| 档位 | 适用场景 | 不适用的情况 |
| --- | --- | --- |
| `fast` | 实时控制、大量并行运行，以及视觉模型的初步实验 | 需要软阴影或细小的接触细节 |
| `quality` | 视觉模型的训练与评测，以及演示 | 下表中的帧率无法满足任务要求 |
| `classic` | 测试、调试，以及无 GPU 的 macOS 或 Windows 计算机 | 视觉模型需要识别材质或光照 |
| 光线追踪 | 静态图片 | 需要实时画面，或场景中含有玻璃 |
| Cycles | 用于发布的图片与视频 | 机器人在测试过程中需要使用该图像 |

`classic` 是 MuJoCo 自带的简易渲染器，以纯色绘制为主，使用单独设置的简单灯光。所有档位的深度图均由其生成。无 GPU 时，配置 `nogpu` 在 Linux 上使用 CPU 运行 `fast`，在 macOS 和 Windows 上运行 `classic`。

同一项实验应始终使用同一档位，不同档位的图像对模型而言是不同的输入。三个实时档位的物理仿真与深度完全相同。

```sh
EOW_RENDERER=filament EOW_RENDER_QUALITY=fast eosworld quickstart        # 或 quality
```

配置 `gpu-fast` 对应 `fast`，`gpu-pbr` 对应 `quality`。`realistic` 的图像与 `quality` 相同，区别在于无法使用 Filament 时直接报错，而不改用 `classic`。

### 各档位的画质参数

| 参数 | `fast` | `quality` | `classic` |
| --- | --- | --- | --- |
| 纹理与金属材质 | 有 | 有 | 以纯色为主 |
| 室内光照 | 太阳、灯具、天空与间接光 | 与 `fast` 相同 | 简单灯光 |
| 抗锯齿 | FXAA | 4× MSAA 与 FXAA | 无 |
| 太阳阴影 | 硬阴影，1024 像素 | 软阴影，2048 像素，有吸顶灯的室内为 1024 像素 | 无 |
| 灯具阴影 | 无 | 有 | 无 |
| 环境光遮蔽 | 无 | 半径 0.14 m | 无 |
| 玻璃折射 | 无 | 厨房场景中启用 | 无 |

### 渲染速度

本页和[运行速度](rendering.md#speed)中的数据在以下计算机上测得：

| 计算机 | 处理器 | 显卡 | 内存 | 系统 |
| --- | --- | --- | --- | --- |
| Apple M3 | MacBook Air，8 核 | 集成，10 核，Metal | 16 GB，共享 | macOS 27 |
| GeForce RTX 2060 | AMD Ryzen 5 7600X，6 核 | 6 GB，Vulkan，驱动 580.95.05 | 32 GB | Debian 13 |
| DGX Spark | GB10，20 核 | 集成，Vulkan，驱动 580.196.07 | 128 GB，共享 | Ubuntu 24.04 |

桌面、厨房和公寓场景使用 Franka Panda，图书馆和街道场景使用 TIAGo。

一组图像包含机器人两个相机在 640 × 480 分辨率下的彩色图与深度图。下表为实测的每秒组数，各计算机均使用 GPU，`classic` 亦然。

| 计算机 | 档位 | 桌面 | 建模厨房 | 公寓 | 图书馆 | 街道与办公楼 |
| --- | --- | --- | --- | --- | --- | --- |
| Apple M3 | `fast` | 61 | 41 | 53 | 29 | 16 |
| Apple M3 | `quality` | 45 | 30 | 39 | 25 | 17 |
| Apple M3 | `classic` | 93 | 30 | 83 | 14 | 3 |
| GeForce RTX 2060 | `fast` | 127 | 98 | 114 | 93 | 46 |
| GeForce RTX 2060 | `quality` | 116 | 63 | 79 | 82 | 42 |
| GeForce RTX 2060 | `classic` | 554 | 360 | 468 | 250 | 109 |
| DGX Spark (GB10) | `fast` | 62 | 48 | 75 | 64 | 36 |
| DGX Spark (GB10) | `quality` | 61 | 45 | 52 | 57 | 30 |
| DGX Spark (GB10) | `classic` | 640 | 422 | 569 | 283 | 91 |

机器人相机通常需要每秒 10 至 30 组图像。实际速度取决于场景、驱动程序和同时运行的其他程序，同一台计算机上的结果也可能相差一倍，建议在自己的计算机上测量：

```sh
EOW_RENDERER=filament EOW_RENDER_QUALITY=fast eosworld run -m scripts.measure_speed --rgbd
```

首帧耗时较长，因为程序需要生成几何形状、计算室内光照，并将纹理传输至 GPU。使用 Filament 的 `quality` 档时，街道场景在 Apple M3 和配备 GeForce RTX 2060 的计算机上约需 20 秒，图书馆场景在 Apple M3 上约需 7 秒。在 Mac 上运行大型场景时，建议选择 `fast`，而不是 `classic`。

## 确认实际渲染器 {#check-what-ran}

```sh
eosworld render-capabilities
```

该命令探测硬件光追能力，不代表运行中的相机实际使用了哪个渲染器。指定后端可用 `eosworld render-capabilities --backend metal-rt --require raytrace`，也可将后端替换为 `vulkan-rt` 或 `ovrtx`。设置 `--require raytrace` 后，不可用时退出码为 2。探测离线档位时加 `--profile pathtrace-reference`。

拍摄一帧后检查相机报告：

```python
sim.camera.capture()
print(sim.camera.render_profile())
```

检查 `rgb`、`depth`、`profile`、`filament_device` 以及 `classic_device`；光追还会报告 `backend`。Filament 在启动时输出 GPU 名称，例如 `[Apple M3]`。探测成功仅适用于探测场景。显式档位优先于 `EOW_RENDERER` 和 `EOW_RENDER_QUALITY`；指定光追后端失败时会报错，不会切换渲染器。

## 当前验证情况 {#what-works-today}

| 后端 | 验证平台 | 结果 |
| --- | --- | --- |
| Metal RT | Apple M3 | 可绘制带纹理、软阴影、反射和最多四次反弹的 RGB-D，每像素 64 个样本并经过降噪。一张 640 × 480 的图像在桌面场景约需 0.4 s，在公寓约需 2.3 s，适合静态出图，不适合实时画面。目前不支持玻璃和发光贴图，因此建模厨房、图书馆和街道场景会被拒绝渲染。 |
| Vulkan RT | 尚未在 GPU 上测试 | 方法与 Metal RT 相同，但着色器尚未编译或运行。 |
| OVRTX | GeForce RTX 2060，Linux | 可绘制桌面场景、公寓和建模厨房，支持纹理和玻璃。一张 640 × 480 的图像在实时模式下约需 0.1 s，在路径追踪模式下需 5 至 9 s。 |

![桌面场景与公寓的 Cycles、Metal RT 与 OVRTX 对比](https://embodiedos.world/media/ray-tracing.jpg)

从左到右依次为作为参考的 Cycles、Metal RT 和 OVRTX 路径追踪模式，三者读取相同的 UsdLux 光源，并使用相同的相机和场景状态。

训练与评估图像建议使用 Filament；图片与视频建议使用 Cycles。
另见 [Filament 光照及其限制](rendering.md#lighting)。

## 后端说明 {#backend-details}

Filament、Cycles、便携式光线追踪后端和 OVRTX 共用一个 USD Stage，其中包含几何、材质和光源。Classic 使用 MuJoCo 自带的渲染器生成深度，并作为 RGB 的最终回退。它读取 MuJoCo 模型，不读取 USD Stage。

`gpu-fast` 使用 Filament 快速 RGB，`gpu-pbr` 使用 Filament PBR RGB，两者均使用 Classic 深度。在 Linux 上，lavapipe 可用时，`nogpu` 使用 CPU 上的 Filament 快速 RGB 和 Classic 深度；否则使用软件 Classic RGB-D。`realtime-rt` 由选定光追后端生成 RGB-D。`pathtrace-reference` 在锁步模式下使用每像素 32 个样本的 OVRTX PathTracing。

自动发现时，Apple Silicon 尝试 Metal RT，原生 Linux 依次尝试 OVRTX、Vulkan RT，Windows 和 WSL 尝试 Vulkan RT。本集成不支持在 WSL 下运行 OVRTX。

### Metal RT（macOS）

需要 [Apple GPU Family 9 硬件光追](https://developer.apple.com/videos/play/tech-talks/111375/)（M3 级或更新）、macOS 14 或更新以及 Xcode 命令行工具：

```sh
eosworld run -m embodiedosworld.rendering.metal_rt_backend --build
eosworld render-capabilities --backend metal-rt --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=metal-rt eosworld quickstart
```

较早的 Apple GPU 如有可用驱动，仍可使用普通光栅或软件渲染，但不作为硬件 Metal RT。

### Vulkan RT（Linux、Windows 及具备相应能力的 WSL）

需要支持的厂商驱动，以及带 CMake、C++ 工具链和着色器编译器的 Vulkan SDK。运行时要求设备支持 [Vulkan 加速结构和光线查询](https://docs.vulkan.org/guide/latest/extensions/ray_tracing.html)。编译并探测可选后端：

```sh
cmake -S src/embodiedosworld/rendering/vulkan_rt -B build/vulkan-rt
cmake --build build/vulkan-rt --config Release
eosworld render-capabilities --backend vulkan-rt --require raytrace
```

Linux 下运行 `EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=vulkan-rt eosworld quickstart`。Windows 下先设置 `$env:EOW_RENDER_PROFILE = "realtime-rt"` 和 `$env:EOW_RT_BACKEND = "vulkan-rt"`，再运行 `eosworld quickstart`。若使用其他构建目录，可通过 `EOW_VULKAN_RT_LIBRARY` 和 `EOW_VULKAN_RT_SHADER` 分别指定库和编译后的着色器。

WSL2 的 CPU 档使用 `EOW_RENDER_PROFILE=nogpu` 和上述两个软件包。若希望用 GPU 光栅化，安装支持 [WSLg 虚拟 GPU OpenGL](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps) 的宿主驱动。Filament 在 WSL 默认选 OpenGL，也可显式设置 `EOW_FILAMENT_API=opengl`，并检查实际渲染设备是否是虚拟 GPU，而不是 Mesa 软件渲染。WSL 中 OpenGL 或 CUDA 可用，**不代表** Vulkan 光追可用。只有 Vulkan 探测通过才使用 `vulkan-rt`；否则应改用光栅档位，或在 Windows 宿主或原生 Linux 下运行 Vulkan RT。

### NVIDIA OVRTX（仅原生 Linux）

查看 [NVIDIA OVRTX 0.7 的硬件与驱动要求](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html)，并只在要运行光追的机器上安装可选 SDK：

```sh
uv tool install --reinstall --with ovrtx==0.7.0.1794596436 --with ovstage==0.4.0.1794520352 \
  https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
eosworld render-capabilities --backend ovrtx --require raytrace
EOW_RENDER_PROFILE=realtime-rt EOW_RT_BACKEND=ovrtx eosworld quickstart
```

首次绘制可能耗时数分钟编译着色器。重新安装时若不附加这两个 `--with`，相应软件包会被移除。需要离线参考时，使用 `EOW_RENDER_PROFILE=pathtrace-reference EOW_RT_BACKEND=ovrtx` 配合锁步 worker 或 Python 相机接口。离线参考使用 OVRTX PathTracing，而不是实时降噪渲染模式。

## 对比试验

对比时请固定**档位和实际后端**、场景、相机采样时序、分辨率与时钟模式，并保存设备、驱动和画面设置。不同后端读取相同的 UsdLux 光源，但着色与采样算法可能不同；同是 `realtime-rt` 不代表画面可互换。探测成功或选择此档位也不保证达到实时期限。

使用 [`eosworld serve`](connect.md) 的 `--no-observer-video` 可跳过与智能体无关的观察相机与视频编码，而不改变智能体观测。用相同任务分别对比观测延迟、吞吐量及 RGB 和深度一致性。缺少支持或遇到不支持的场景时必须报告失败。小型探测通过不等于所有场景和相机组合都已验证。
