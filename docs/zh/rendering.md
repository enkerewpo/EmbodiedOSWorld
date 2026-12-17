# 渲染

切换渲染器只改变图像，不改变物理仿真。画质与速度见[档位选择](render-profiles.md#levels)。请按[设置表](render-profiles.md#setup)选择配置，再检查实际使用的后端。

| 渲染器 | 图像 | 需求 | 用途与限制 |
| --- | --- | --- | --- |
| Classic | 纯色 | 软件 OpenGL，无需 GPU | 测试与开发 |
| Filament | 含纹理、反射和阴影的光栅 RGB；Classic 深度 | 可用的图形后端 | 训练与评估图像 |
| [Metal RT](render-profiles.md#what-works-today) | 实验性 RGB-D，支持纹理、软阴影和最多四次反弹 | Apple M3 或更新芯片，并通过后端探测 | 不含玻璃的场景，例如桌面和公寓 |
| [Vulkan RT](render-profiles.md#what-works-today) | 实验性 RGB-D | 支持 Vulkan RT 的 GPU 和驱动 | 可在 Linux 编译，尚未在实体 GPU 测试 |
| [NVIDIA OVRTX](render-profiles.md#what-works-today) | 实验性 RGB-D；场景转换支持纹理和玻璃 | 原生 Linux 上受支持的 RTX GPU | 已在 RTX 2060 上测试；包含离线 PathTracing |
| [Cycles](replay.md) | 路径追踪 | Blender | 图片与视频 |

| Filament | Cycles |
| --- | --- |
| ![建模厨房中的 TIAGo，实时绘制](https://embodiedos.world/media/modeled-kitchen.jpg) | ![同一个厨房，路径追踪](https://embodiedos.world/media/gallery/modeled.jpg) |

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
| Filament 高质量 | `EOW_RENDERER=filament EOW_RENDER_QUALITY=quality` | 原始分辨率、4× MSAA、软阴影和近距离环境光遮蔽。 |
| Filament 高质量（不回退） | `EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic` | 图像与 `quality` 相同；无法使用 Filament 时直接报错，不改用 Classic。 |

`auto` 检查可用性，不测速度。若传入非空 `domain` 或显式指定 `camera_width`，即使请求 Filament 也会用 Classic；`realistic` 不会回退，而会直接报错。worker 将实际配置写入 `result.json` 的 `rendering` 字段。使用 Filament 时，除画质外还需核对设备、天空文件名和原生光学特效是否可用。这些信息不等于素材哈希，也不能证明逐像素一致。应固定素材、相机采样频率和时钟模式，用相同位姿跨机器验证后再合并结果。若要求输入逐字节一致，可在开环测试中回放同一份传感器数据。在线策略共用一台渲染主机可减少差异，但动作分叉后不能保证观测相同。

Linux 无 GPU 基线可用 `EOW_RENDER_PROFILE=nogpu eosworld quickstart`。GPU 组单独固定 Filament 高质量档，并验证每台机器都能达到时限。初始化 Classic 后会记录其上下文（包括用于深度图时）。`classic_device` 在 EGL 或 OSMesa 下尽可能记录 OpenGL 渲染器名称，并非 Filament 的设备。EGL 也可能使用软件渲染。不要为迁就慢机器而在测试中途改变分辨率、画质或采样频率。

| 合并结果前的检查 | 验收条件 |
| --- | --- |
| 固定位姿回放全部相机 | 内参、分辨率和采样 tick 相同。分别按事先设定的容差比较 RGB 与米制深度，包括边缘；要求完全相同则核对哈希。 |
| 重复运行脚本锁步测试 | 事件顺序和结果相同。若轨迹有差异，先查明原因再判断能否比较。 |
| 运行完整实时测试 | 单列无效次数。除 worker 落后时间外，还要核对帧延迟是否满足策略时限。 |

### 用于训练和验证的拟真 RGB

在 Vulkan 和 EGL 可用的 Linux 上运行：

```sh
MUJOCO_GL=egl EGL_PLATFORM=surfaceless \
  EOW_RENDERER=filament EOW_RENDER_QUALITY=realistic eosworld quickstart
```

`realistic` 的图像与 `quality` 相同，但不会回退到 Classic，因此记录的每张图像均由 Filament 生成。该配置采用 PBR 材质、HDR 环境、AgX 色调映射、软阴影和近距离 GTAO（屏幕空间近似）。各场景的曝光固定，所有效果均不依赖上一帧。

跨机器比较固定采样 tick 的传感器帧，见 [RGB-D 验证](rgbd-validation.md)。

该档位不改变物理、相机标定、采样 tick 或 Classic 米制深度。训练时应固定光照资源；要求观测条件一致的评测不要与 `fast` 或 `classic` 混用。CPU 软件 Vulkan 可作为离线渲染候选，但不能保证实时，也不能保证与 GPU 逐像素相同。即使是同一设备，不同进程也可能出现少量 RGB 差异；要求输入完全相同应回放同一份传感器帧。可用 `EOW_RENDERER=filament uv run pytest -q tests/test_render.py -k realistic` 对照运动目标的 RGB 与深度。

这是实时光栅化 PBR，并非 Isaac Sim RTX 或路径追踪。仅在 RGB 中出现的装饰，以及反射、玻璃和液体近似，都可能与深度不一致。用于验证实机迁移前，应与相同位姿的实拍或路径追踪结果做对照。

大型场景的第一张图像[耗时较长](#speed)。天空图像大小为 6.5 MB，仅下载一次。

`eosworld quickstart` 检测到 GPU 时使用 Filament，否则使用 Classic 渲染器。在命令前添加 `EOW_RENDERER=classic`，可指定使用 Classic 渲染器。

在 Mac 上，macOS 仅允许主线程打开 GPU。`eosworld serve`、`eosworld mcp` 和 Python 库已处理这一限制。如果用户自己的程序在主线程被阻塞时从其他线程绘制，EmbodiedOSWorld 会记录警告，并改用 Classic 渲染器绘制。

在带有无显示器 Vulkan、EGL 和 MuJoCo 4.1 Studio 的 Linux 上，须在导入 MuJoCo 之前设置以下变量。演示脚本会在 `out/panda/` 中写入四张 PNG。

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
eosworld run scripts/demo.py --robot panda
EOW_RENDERER=filament uv run pytest -q tests/test_render.py
```

深度使用经典渲染器的几何和裁剪。在[贴图厨房](kitchen-assets.md)中，窗户处返回墙面的深度。窗外景色、抽油烟机、搁板、倒角和装饰仅影响 RGB。[建模厨房](modeled-kitchen.md)的深度包含窗洞、花园、背景和织物。对于几何体和[液体](liquid.md)网格，深度取较近的命中表面，透明表面也不例外。较早的场景仅在 RGB 中显示液体。

## 运行速度 {#speed}

下表为预热后单个外部相机每秒生成的 640 × 480 RGB 图像数（Filament 档位为 `quality`），并非完整 RGB-D 测试的帧率。Mac 为配备 M3 和 16 GB 内存的 MacBook Air，GB10 为 DGX Spark，详见[完整配置](render-profiles.md#渲染速度)。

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

第一张图像耗时较长，因为程序需要生成几何形状，并将网格和贴图传输到 GPU。在该 Mac 上使用 Filament 的 `quality` 档时，街道场景约需 20 秒，图书馆场景约需 7 秒。此后物理仿真所占时间较少：在同一台 Mac 上，街道场景的运行速度为实时的 3 倍，桌面场景为 60 倍。

用户可在自己的计算机上测量。各场景首次运行时会下载其模型。

```sh
EOW_RENDERER=filament eosworld run scripts/measure_speed.py
EOW_RENDERER=filament eosworld run scripts/measure_speed.py "Street and office"
```

加上 `--rgbd` 可测默认相机组合（外部相机，以及可用的腕部或头部相机）的彩色和深度图，例如 `eosworld run scripts/measure_speed.py --rgbd Tabletop`。脚本单列首组耗时，再测 60 组，每组包含一步物理仿真。p95 为耗时从短到长的第 57 组。该串行测试不包含传输、视频编码和客户端开销，能否满足时限仍须在同一台机器上运行[实时测试](world.md)。

部件较多的场景（如街道和图书馆）使用 Filament 更快，小型房间使用 Classic 渲染器更快。绘制过慢时，可设置 `EOW_RENDER_QUALITY=fast`，或减少请求的图像数。

## 光照 {#lighting}

场景外观由一个 OpenUSD Stage 描述。几何使用 `UsdGeom.Mesh`，包含顶点法线和 `st` 纹理坐标 primvar。材质使用 `UsdShade`、`UsdPreviewSurface` 和 `UsdUVTexture`。网格记录对应的 MuJoCo geom ID，以便更新刚体位姿。MuJoCo 关联信息与原生网格参数使用 USD `customData`。MJCF 仍用于描述物理模型。

渲染预设使用 USD variant。`UsdPreviewSurface` 无法表达的 Cycles 着色功能通过同一材质的原生 `cycles` render context 描述。小型 `Part` 对象是从 USD 读取的数组视图，用于避免逐帧解析 Stage，不构成另一份场景定义。

场景光源以 OpenUSD UsdLux 图元描述，包括 `DistantLight`、`DiskLight`、`RectLight`、附带 `ShapingAPI` 的 `SphereLight` 和 `DomeLight`。位置与尺寸以米为单位，角度以度为单位。穹顶光引用 HDR 全景图，光束形状可引用 IES 文件。曝光与 AgX 外观属于独立的显示设置。

Filament、Cycles、便携式光线追踪后端和 OVRTX 均读取该 Stage 及其中的光源。适配器负责字段与单位转换。Blender 自带的 Python 不含 `pxr`，因此通过现有的文件传递机制接收 USD 网格数组及 UsdShade、UsdLux 属性。Classic 使用 MuJoCo 自带的渲染器生成深度，并作为 RGB 的最终回退。它读取 MuJoCo 模型，不读取 USD Stage。Filament 与便携式光线追踪后端读取旋转对称且标记为 `TILT=NONE` 的 Type-C IES 文件。便携式光线追踪后端将锥形光束采样为角度表。

Filament 与 Cycles 使用相同的太阳、灯具和 AgX 色调映射，直射光产生的阴影随物体运动而更新。启动时，渲染器在静态场景中追踪光线，生成一张全景图，用于间接光照和反射。每个场景仅使用一张全景图，因此室内外连通场景的室外背阴区域可能过暗，间接光照也不会随物体运动而更新。

使用[离线回放](replay.md)渲染记录中的一帧：

```sh
eosworld run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

本站的机器人和场景图片均由 Cycles 渲染。运行 `eosworld run scripts/render_gallery.py apartment out/gallery --device CUDA` 可自行渲染一张。

## 素材 {#assets}

自带的 [Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) 和 [Wood Table 001](https://polyhaven.com/a/wood_table_001) 贴图（1K，CC0）由 [Poly Haven](https://polyhaven.com/license) 提供。[下载脚本](../../src/embodiedosworld/downloads/fetch_render.py)按长度和 SHA-256 校验其余的 CC0 文件。

| 素材 | 下载文件 | 用途 |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | 室外光照、窗外景色和 Cycles 环境 |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | 拉丝钢的粗糙度和 OpenGL 法线 |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | 涂层钢的细节，调整后用于搪瓷；缩放后的粗糙度用于烟色玻璃 |

见 [ambientCG 的 CC0 声明](https://docs.ambientcg.com/license/)和[厨房素材的署名与修改](kitchen-assets.md#attribution-and-modifications)。
