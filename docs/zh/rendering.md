# 渲染

绘制场景有三种方式，速度和真实感各不相同。切换渲染器不会改变物理。

| 渲染器 | 画面 | 需要 | 用途 |
| --- | --- | --- | --- |
| Classic | 纯色 | 任何电脑 | 测试和开发 |
| Filament | 实时绘制纹理、反射和太阳阴影 | 带 Vulkan GPU 的 Linux | 给你的系统提供相机图像 |
| [Cycles](replay.md) | 路径追踪，像照片 | Blender，每张图几秒到一分钟 | 图片和视频 |

| Filament | Cycles |
| --- | --- |
| ![建模厨房中的 TIAGo，实时绘制](../media/modeled-kitchen.jpg) | ![同一个厨房，路径追踪](../media/gallery/modeled.jpg) |

在 Python 中这样拍一张图。

```python
from embodiedosworld.sdk import Simulation

with Simulation("panda") as sim:
    rgb, depth, K, pose = sim.camera.capture()
    print(rgb.shape, depth.shape)
```

## 选择实时渲染器 {#choose-the-real-time-renderer}

在默认分辨率下，`render()` 返回 480 × 640 × 3 的 uint8 RGB。`render(depth=True)` 返回 480 × 640 的 float32 深度，单位为米。切换视角后，之前取得的图像仍然有效。设备信息中列出外部相机和腕部相机。在 SDK 中，TIAGo 还有 `head_camera`。

| `EOW_RENDERER` | 行为 |
| --- | --- |
| `auto`（默认） | 在 Linux 上用子进程探测 Vulkan。如果不可用，或者在 macOS 上，就记录警告并使用经典 RGB-D。 |
| `filament` | RGB 必须使用 Filament Vulkan，不可用时报错。 |
| `classic` | RGB 和深度都使用经典 MuJoCo 渲染，不探测 Vulkan。 |

在带有无显示器 Vulkan、EGL 和 MuJoCo 4.1 Studio 的 Linux 上，导入 MuJoCo 之前先设置这些变量。演示脚本会在 `out/panda/` 中写入四张 PNG。

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
uv run scripts/demo.py --robot panda
EOW_RENDERER=filament uv run pytest -q tests/test_render.py
```

深度使用经典渲染器的几何和裁剪。在[贴图厨房](kitchen-assets.md)中，窗户处返回墙面的深度。窗外景色、抽油烟机、搁板、倒角和装饰只影响 RGB。[建模厨房](modeled-kitchen.md)的深度包括窗洞、花园、背景和织物。对于几何体和[液体](liquid.md)网格，它取较近的那个表面，透明表面也一样。较早的场景只在 RGB 中显示液体。

## 厨房光照 {#kitchen-lighting}

在贴图厨房中，`EOW_RENDER_QUALITY=quality` 使用 ACES、sRGB、4× MSAA、FXAA，以及每个轴 2× 的超采样。直射光的阴影会随物体移动。Cycles 烘焙提供静态漫反射光、环境光遮蔽和一个反射探针。反射中看不到移动的物体。有 C++17 编译器时，会对玻璃和水启用近似的单界面折射，只使用当前图像中的内容。它只影响 RGB，在物体轮廓处可能出错。

`EOW_RENDER_QUALITY=fast` 保留室外 HDR、ACES、FXAA 和 1024 像素的太阳阴影。在这个厨房里，它不使用烘焙、表面贴图、接触阴影、折射和超采样。[建模厨房的两种预设](modeled-kitchen.md#render)都使用烘焙。见[每帧耗时和烘焙耗时](scene-measurements.md#textured-kitchen)。

## 烘焙与验证 {#bake-and-verify}

下载[贴图素材](kitchen-assets.md)，并在 `PATH` 中安装 Blender 4.x，或者把 `EOW_BLENDER_PYTHON` 设为带 `bpy` 的 Python。校验[可选贴图](#assets)，并预先计算 TIAGo 场景的光照。

```sh
uv run scripts/fetch_render.py
uv run python -m scripts.bake_kitchen --robot tiago
```

第一次以 quality 预设绘制且没有缓存时，会尝试在 CPU 上烘焙（32 个采样，种子 23）。设置 `EOW_LIGHT_CACHE` 可以换掉默认目录 `third_party/kitchen/render/lighting/`。缓存键由静态布局、材质、采样和光照决定。`EOW_AUTO_BAKE=0` 只复用已有的烘焙结果。缺少烘焙时改用室外光照，缺少 HDR 时改用自带的全景图。渲染过程从不下载文件。如果你的 Cycles 版本支持，可以使用 `--device CUDA`、`OPTIX`、`HIP` 或 `METAL`。

下面的命令检查六种机器人场景的材质，把深度与经典渲染结果对比，渲染机位相同的 Cycles 视图，并按测试中的相机时间表测量物理耗时。

```sh
for robot in panda tiago ur5e gen3 xarm7 piper; do
  uv run python -m scripts.bake_kitchen --robot "$robot"
done
mkdir -p out
uv run python -m scripts.render_audit out/materials.csv
EOW_RENDERER=filament uv run python -m scripts.render_check \
  out/check/after --robots tiago
uv run python -m scripts.bake_kitchen \
  --cameras out/check/after/tiago/cameras.json \
  --samples 64 --output out/check/cycles
EOW_RENDERER=filament uv run python -m scripts.render_rates \
  episodes/pour.json out/rates.json
```

这个时间表不包括录制、RPC 和策略运行。如果 `out/check/before` 中有之前的图像，运行 `uv run python -m scripts.render_compare out/check`，比较位姿、深度哈希和图像。用[离线回放](replay.md)渲染一帧厨房画面：

```sh
uv run scripts/replay.py --cycles out/run --camera kitchen --stop 1 \
  --samples 16 --size 640 480
```

## 烘焙公寓、露台和室内外连通场景 {#bake-the-apartment-patio-and-connected-scenes}

这一步需要 Linux、Vulkan GPU 和 Blender 4.0.2。把 `GPU_UUID` 设为要使用的 GPU。`render_scenes` 保存每个相机的图片。加上 `--clip`，它会拍摄 TIAGo 穿过门口的过程。

```sh
uv run scripts/fetch_render.py
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl
export EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
for scene in apartment patio connected; do
  uv run python -m scripts.bake_kitchen --scene "$scene"
  uv run python -m scripts.render_scenes out/photos \
    --scene "$scene" --uuid "$GPU_UUID"
done
uv run python -m scripts.render_scenes out/photos \
  --scene connected --clip --uuid "$GPU_UUID"
```

本站上机器人和场景的图片都由 Cycles 渲染。你可以用 `uv run python scripts/render_gallery.py apartment out/gallery --device CUDA` 自己渲染一张。

## 素材 {#assets}

自带的 [Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) 和 [Wood Table 001](https://polyhaven.com/a/wood_table_001) 贴图（1K，CC0）来自 [Poly Haven](https://polyhaven.com/license)。[下载脚本](../../scripts/fetch_render.py)按长度和 SHA-256 校验其余的 CC0 文件。

| 素材 | 下载文件 | 用途 |
| --- | --- | --- |
| [Poly Haven RooiTou Park](https://polyhaven.com/a/rooitou_park) | `rooitou_park_2k.hdr` | 室外光照、窗外景色和 Cycles 环境 |
| [ambientCG Metal 009](https://ambientcg.com/view?id=Metal009) | `Metal009_1K-JPG.zip` | 拉丝钢的粗糙度和 OpenGL 法线 |
| [ambientCG Metal 027](https://ambientcg.com/view?id=Metal027) | `Metal027_1K-JPG.zip` | 涂层钢的细节，调整后用于搪瓷；粗糙度经过缩放，用于烟色玻璃 |

见 [ambientCG 的 CC0 声明](https://docs.ambientcg.com/license/)和[厨房素材的署名与修改](kitchen-assets.md#attribution-and-modifications)。由这些素材生成的光照贴图和室内反射探针，同样要保留厨房素材的署名。
