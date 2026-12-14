# 渲染

场景有三种绘制方式，速度和真实感各不相同。切换渲染器不会改变物理仿真。

| 渲染器 | 画面 | 需求 | 用途 |
| --- | --- | --- | --- |
| Classic | 纯色 | 任意计算机 | 测试和开发 |
| Filament | 实时绘制贴图、反射和太阳阴影 | Mac，或带 Vulkan GPU 的 Linux | 为被测系统提供相机图像 |
| [Cycles](replay.md) | 路径追踪，效果近似照片 | Blender，每张图像需几秒到一分钟 | 图片和视频 |

| Filament | Cycles |
| --- | --- |
| ![建模厨房中的 TIAGo，实时绘制](../media/modeled-kitchen.jpg) | ![同一个厨房，路径追踪](../media/gallery/modeled.jpg) |

在 Python 中拍摄图像的方法如下。

```python
from embodiedosworld.simulation import Simulation

with Simulation("panda") as sim:
    picture = sim.camera.capture()
    print(picture.rgb.shape, picture.depth.shape)
```

## 选择实时渲染器 {#choose-the-real-time-renderer}

在默认分辨率下，`render()` 返回 480 × 640 × 3 的 uint8 RGB。`render(depth=True)` 返回 480 × 640 的 float32 深度，单位为米。切换视角后，此前取得的图像仍然有效。设备配置提供外部相机和腕部相机。在 SDK 中，TIAGo 还有 `head_camera`。

| `EOW_RENDERER` | 行为 |
| --- | --- |
| `auto`（默认） | 先在子进程中尝试 Filament，Linux 和 Windows 使用 Vulkan，macOS 使用 OpenGL。若不可用，则记录警告并使用经典 RGB-D。 |
| `filament` | RGB 必须使用 Filament，不可用时报错。 |
| `classic` | RGB 和深度均使用经典 MuJoCo 渲染，不尝试 Filament。 |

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

下表为在 640 × 480 像素、`quality` 设置下每秒生成的图像数。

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

首次以 quality 预设绘制且无缓存时，会尝试在 CPU 上烘焙（32 个采样，种子 23）。设置 `EOW_LIGHT_CACHE` 可替换默认目录 `third_party/kitchen/render/lighting/`。缓存键由静态布局、材质、采样和光照决定。`EOW_AUTO_BAKE=0` 仅复用已有的烘焙结果。缺少烘焙结果时改用室外光照，缺少 HDR 时改用自带的全景图。渲染过程从不下载文件。受支持的 Cycles 版本可使用 `--device CUDA`、`OPTIX`、`HIP` 或 `METAL`。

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
