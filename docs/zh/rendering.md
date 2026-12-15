# 渲染

切换渲染器只改变图像，不改变物理仿真。请按[设置表](render-profiles.md#setup)选择配置，再检查实际使用的后端。

| 渲染器 | 图像 | 需求 | 用途与限制 |
| --- | --- | --- | --- |
| Classic | 纯色 | 软件 OpenGL，无需 GPU | 测试与开发 |
| Filament | 含纹理、反射和阴影的光栅 RGB；Classic 深度 | 可用的图形后端 | 训练与评估图像 |
| [Metal RT](render-profiles.md#what-works-today) | 实验性 RGB-D；有噪声，纹理简化为平均颜色 | Apple M3 或更新芯片，并通过后端探测 | 目前仅用于开放桌面；公寓几乎全黑，建模厨房因玻璃被拒绝 |
| [Vulkan RT](render-profiles.md#what-works-today) | 实验性 RGB-D | 支持 Vulkan RT 的 GPU 和驱动 | 可在 Linux 编译，尚未在实体 GPU 测试 |
| [NVIDIA OVRTX](render-profiles.md#what-works-today) | 实验性 RGB-D；场景转换支持纹理和玻璃 | 原生 Linux 上受支持的 RTX GPU | 尚未在实体 RTX GPU 测试；包含离线 PathTracing |
| [Cycles](replay.md) | 路径追踪 | Blender | 图片与视频 |

| Filament | Cycles |
| --- | --- |
| ![建模厨房中的 TIAGo，实时绘制](../media/modeled-kitchen.jpg) | ![同一个厨房，路径追踪](../media/gallery/modeled.jpg) |

在 Python 中拍摄图像的方法如下。

```python
from embodiedosworld.simulation import Simulation

with Simulation("panda") as sim:
    picture = sim.camera.capture()
    print(picture.rgb.shape, picture.depth.shape)
    print(sim.camera.render_profile())
```

## 选择实时渲染器 {#choose-the-real-time-renderer}

在默认分辨率下，`render()` 返回 480 × 640 × 3 的 uint8 RGB。`render(depth=True)` 返回 480 × 640 的 float32 深度，单位为米。切换视角后，此前取得的图像仍然有效。设备配置提供外部相机和腕部相机。在 SDK 中，TIAGo 还有 `head_camera`。

| `EOW_RENDERER` | 行为 |
| --- | --- |
| `auto`（默认） | 先在子进程中尝试 Filament，Linux 和 Windows 使用 Vulkan，macOS 使用 OpenGL。若不可用，则记录警告并使用经典 RGB-D。 |
| `filament` | RGB 必须使用 Filament，不可用时报错。 |
| `classic` | RGB 和深度均使用经典 MuJoCo 渲染，不尝试 Filament。 |

### 科研比较时固定相机档位 {#pin-a-camera-profile-for-research}

| RGB 档位 | 设置 | 特点 |
| --- | --- | --- |
| Classic | `EOW_RENDERER=classic` | 不启用 Filament 特效。Linux 下可用 `MUJOCO_GL=osmesa` 进行无 GPU 软件渲染。 |
| Filament 快速 | `EOW_RENDERER=filament EOW_RENDER_QUALITY=fast` | 原始分辨率、1× MSAA、硬阴影。 |
| Filament 高质量 | `EOW_RENDERER=filament EOW_RENDER_QUALITY=quality` | 4× MSAA、软阴影。建模房间使用原始分辨率，其他场景先按宽高各 2 倍绘制再降采样。 |
| Filament 拟真（实验性） | `EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic` | 原始分辨率、4× MSAA、PBR Neutral 色调映射、软阴影和近距离环境光遮蔽。作用于模型接收的 RGB，不只用于预览。 |

`auto` 检查可用性，不测速度。若传入非空 `domain` 或显式指定 `camera_width`，即使请求 Filament 也会用 Classic；`realistic` 不会回退，而会直接报错。worker 将实际配置写入 `result.json` 的 `rendering` 字段。使用 Filament 时，除画质外还需核对设备、天空文件名、光照缓存键（未使用时为 `null`）和原生光学特效是否可用。这些信息不等于素材哈希，也不能证明逐像素一致。应固定素材、相机采样频率和时钟模式，用相同位姿跨机器验证后再合并结果。若要求输入逐字节一致，可在开环测试中回放同一份传感器数据。在线策略共用一台渲染主机可减少差异，但动作分叉后不能保证观测相同。

Linux 无 GPU 基线可用 `MUJOCO_GL=osmesa EOW_RENDERER=classic ./quickstart`。GPU 组单独固定 Filament 高质量档，并验证每台机器都能达到时限。初始化 Classic 后会记录其上下文（包括用于深度图时）。`classic_device` 在 EGL 或 OSMesa 下尽可能记录 OpenGL 渲染器名称，并非 Filament 的设备。EGL 也可能使用软件渲染。不要为迁就慢机器而在测试中途改变分辨率、画质或采样频率。

| 合并结果前的检查 | 验收条件 |
| --- | --- |
| 固定位姿回放全部相机 | 内参、分辨率和采样 tick 相同。分别按事先设定的容差比较 RGB 与米制深度，包括边缘；要求完全相同则核对哈希。 |
| 重复运行脚本锁步测试 | 事件顺序和结果相同。若轨迹有差异，先查明原因再判断能否比较。 |
| 运行完整实时测试 | 单列无效次数。除 worker 落后时间外，还要核对帧延迟是否满足策略时限。 |

### 用于训练和验证的拟真 RGB

在 Vulkan 和 EGL 可用的 Linux 上运行：

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless \
  EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic ./quickstart
```

拟真档沿用高质量档的 PBR 材质、HDR 环境和烘焙光照，采用 PBR Neutral sRGB 色调映射，使高光处的材质更容易保留原色。阴影随遮挡距离自然过渡，并用短距离 GTAO（仍是屏幕空间近似）和弯曲法线遮蔽局部环境光和高光。建模厨房提高了灯具阴影贴图分辨率，也不再叠加手工绘制的接触阴影。各场景保持固定曝光，不启用时序抗锯齿或时序抖动。原始分辨率保留 4× MSAA，避免部分场景使用 2× 超采样的开销。

在开放式桌面场景中，拟真档从反射所用的 Brown Photostudio HDR 提取主光：取地平线以上最亮的 2%，按立体角加权，把多个柔光箱近似为一盏产生软阴影的主灯。同一张 HDR 继续提供环境补光，不再叠加通用太阳光和两盏补光灯。房间已有灯光及烘焙结果保持不变。这不是经实测标定的多灯系统。以下命令检查主光、阴影和反射是否一致，并在输出目录下保存同位姿对照图 `studio-lighting-ab.png`：

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament \
  uv run pytest -q tests/test_studio_lighting.py --basetemp out/studio-light-test
```

跨机器比较固定采样 tick 的传感器帧，见 [RGB-D 验证](rgbd-validation.md)。

该档位不改变物理、相机标定、采样 tick 或 Classic 米制深度。训练前预烘焙并固定光照资源；要求观测条件一致的评测不要混用其他档位。CPU 软件 Vulkan 可作为离线渲染候选，但不能保证实时，也不能保证与 GPU 逐像素相同。即使是同一设备，不同进程也可能出现少量 RGB 差异；要求输入完全相同应回放同一份传感器帧。可用 `EOW_RENDERER=filament uv run pytest -q tests/test_render.py -k realistic` 对照运动目标的 RGB 与深度。

这是实时光栅化 PBR，并非 Isaac Sim RTX 或路径追踪。仅在 RGB 中出现的装饰，以及反射、玻璃和液体近似，都可能与深度不一致。用于验证实机迁移前，应与相同位姿的实拍或路径追踪结果做对照。

街景的第一张图像需要几秒，因为贴图需先传输到 GPU。天空图像大小为 6.5 MB，仅下载一次。

`./quickstart` 使用 Classic 渲染器，以便在所有平台上运行。在命令前添加 `EOW_RENDERER=filament`，可使用贴图和阴影运行同一项测试。

在 Mac 上，macOS 仅允许主线程打开 GPU。`eow serve`、`eow mcp` 和 Python 库已处理这一限制。如果用户自己的程序在主线程被阻塞时从其他线程绘制，EmbodiedOSWorld 会记录警告，并改用 Classic 渲染器绘制。

在带有无显示器 Vulkan、EGL 和 MuJoCo 4.1 Studio 的 Linux 上，须在导入 MuJoCo 之前设置以下变量。演示脚本会在 `out/panda/` 中写入四张 PNG。

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
uv run scripts/demo.py --robot panda
EOW_RENDERER=filament uv run pytest -q tests/test_render.py
```

深度使用经典渲染器的几何和裁剪。在[贴图厨房](kitchen-assets.md)中，窗户处返回墙面的深度。窗外景色、抽油烟机、搁板、倒角和装饰仅影响 RGB。[建模厨房](modeled-kitchen.md)的深度包含窗洞、花园、背景和织物。对于几何体和[液体](liquid.md)网格，深度取较近的命中表面，透明表面也不例外。较早的场景仅在 RGB 中显示液体。

## 运行速度 {#speed}

下表为预热后单个外部相机每秒生成的 640 × 480 RGB 图像数（Filament 档位为 `quality`），并非完整 RGB-D 测试的帧率。

| 场景 | Mac M3，Filament | Mac M3，Classic | NVIDIA GB10，Filament |
| --- | --- | --- | --- |
| 桌面 | 72 | 368 | 101 |
| 建模厨房 | 73 | 86 | 101 |
| 公寓 | 64 | 251 | 88 |
| 露台 | 123 | 241 | 147 |
| 室内到室外 | 79 | 213 | 95 |
| 工厂 | 249 | 265 | 186 |
| 图书馆 | 101 | 36 | 157 |
| 街道与办公楼 | 39 | 7 | 64 |

第一张图像耗时较长，因为网格和贴图需先传输到 GPU。在 Mac 上，街道场景需 12 秒，其他场景不超过 5 秒。此后物理仿真所占时间较少：在 Mac 上，街道场景的运行速度为实时的 3 倍，桌面场景为 60 倍。

用户可在自己的计算机上测量。各场景首次运行时会下载其模型。

```sh
EOW_RENDERER=filament uv run python scripts/measure_speed.py
EOW_RENDERER=filament uv run python scripts/measure_speed.py "Street and office"
```

加上 `--rgbd` 可测默认相机组合（外部相机，以及可用的腕部或头部相机）的彩色和深度图，例如 `uv run python scripts/measure_speed.py --rgbd Tabletop`。脚本单列首组耗时，再测 60 组，每组包含一步物理仿真。p95 为耗时从短到长的第 57 组。该串行测试不包含传输、视频编码和客户端开销，能否满足时限仍须在同一台机器上运行[实时测试](world.md)。

部件较多的场景（如街道和图书馆）使用 Filament 更快，小型房间使用 Classic 渲染器更快。绘制过慢时，可设置 `EOW_RENDER_QUALITY=fast`，或减少请求的图像数。

## 厨房光照 {#kitchen-lighting}

在贴图厨房中，`EOW_RENDER_QUALITY=quality` 使用 ACES、sRGB、4× MSAA、FXAA，以及每个轴 2× 的超采样。直射光的阴影随物体移动。Cycles 烘焙提供静态漫反射光、环境光遮蔽和一个反射探针。反射中不包含移动的物体。使用 C++17 编译时，对玻璃和水启用近似的单界面折射，且仅使用当前图像中的内容。该效果仅影响 RGB，在轮廓处可能出错。

`EOW_RENDER_QUALITY=fast` 保留室外 HDR、ACES、FXAA 和 1024 像素的太阳阴影。在该厨房中，它不使用烘焙、表面贴图、接触阴影、折射和超采样。[建模厨房的两种预设](modeled-kitchen.md#render)均使用烘焙。

## 烘焙光照 {#bake-the-light}

下载[贴图素材](kitchen-assets.md)，在 `PATH` 中安装 Blender 4.x，或将 `EOW_BLENDER_PYTHON` 设为带 `bpy` 的 Python。校验[可选贴图](#assets)，并预先计算 TIAGo 场景的光照。

```sh
uv run python -m embodiedosworld.downloads.fetch_render
uv run python -m scripts.bake_kitchen --robot tiago
```

首次以 quality 预设绘制且无缓存时，会尝试在 CPU 上烘焙（32 个采样，种子 23）。设置 `EOW_LIGHT_CACHE` 可替换默认目录 `third_party/kitchen/render/lighting/`。缓存键由静态布局、材质、采样和光照决定。`EOW_AUTO_BAKE=0` 仅复用已有的烘焙结果。缺少烘焙结果时改用室外光照，缺少公园 HDR 时可能下载到积木缓存中。这份副本可用于绘制天空，但烘焙仍需要渲染素材目录中的文件。下载失败时改用自带的全景图。受支持的 Cycles 版本可使用 `--device CUDA`、`OPTIX`、`HIP` 或 `METAL`。

使用[离线回放](replay.md)渲染记录中的一帧：

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

## 烘焙公寓、露台和室内外连通场景 {#bake-the-apartment-patio-and-connected-scenes}

该操作需要 Linux、Vulkan GPU 和 Blender 4.0.2。

```sh
uv run python -m embodiedosworld.downloads.fetch_render
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for scene in apartment patio connected; do
  uv run python -m scripts.bake_kitchen --scene "$scene"
done
```

本站的机器人和场景图片均由 Cycles 渲染。运行 `uv run python scripts/render_gallery.py apartment out/gallery --device CUDA` 可自行渲染一张。

## 素材 {#assets}

自带的 [Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) 和 [Wood Table 001](https://polyhaven.com/a/wood_table_001) 贴图（1K，CC0）由 [Poly Haven](https://polyhaven.com/license) 提供。[下载脚本](../../src/embodiedosworld/downloads/fetch_render.py)按长度和 SHA-256 校验其余的 CC0 文件。

| 素材 | 下载文件 | 用途 |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | 室外光照、窗外景色和 Cycles 环境 |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | 拉丝钢的粗糙度和 OpenGL 法线 |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | 涂层钢的细节，调整后用于搪瓷；缩放后的粗糙度用于烟色玻璃 |

见 [ambientCG 的 CC0 声明](https://docs.ambientcg.com/license/)和[厨房素材的署名与修改](kitchen-assets.md#attribution-and-modifications)。由这些素材生成的光照贴图和室内反射探针，同样适用厨房素材的署名要求。
