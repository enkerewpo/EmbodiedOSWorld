# 建模厨房

<Plate photo="modeled" alt="TIAGo 站在建模厨房的中岛旁" caption="中岛旁的 TIAGo" />

这是专门为本项目制作的完整厨房。每扇门、每个抽屉和每件电器都能动，窗外是花园。在这个厨房里运行第一次测试：

```sh
./quickstart --kitchen modeled
```

在测试文件中设置 `"kitchen": "modeled"`。在 Python 中使用 `Simulation("tiago", kitchen="modeled")`。两种方式都需要[下载更多文件](setup.md#more-examples)。

::: details 保留简单的杯子和旧的评分
为精简厨房编写的测试，加上 `--kitchen modeled` 后仍使用自己的杯子。要在 Python 中得到同样的桌面，运行 `uv run scripts/fetch_kitchen.py --oak-only`，再使用 `Simulation("panda", kitchen="modeled", legacy_objects=True, particles=8)`。
:::

## 构建与查看 {#build-and-inspect}

使用 MuJoCo 4.1.0 时，不必先下载素材，就能单独导出厨房设施。最后一条命令还会写出 `tiago.mjb`，其中包含机器人和任务物体。

```sh
uv sync --frozen
uv run python -m scripts.export_modeled out/modeled/fixtures.xml
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run python -m scripts.export_modeled out/modeled/fixtures.xml \
  --robot tiago
```

用 MuJoCo 打开 `fixtures.xml`。初始姿态、控制和相机要通过 SDK 使用。任务物体和橡木纹理来自[贴图厨房](kitchen-assets.md)，厨房设施是我们自己制作的。

## 几何 {#geometry}

碰撞、深度、Studio 和 [Blender](../../src/embodiedosworld/rendering/blender_joinery.py) 都使用同一组[尺寸](../../src/embodiedosworld/scenes/joinery.py)。Studio 通过着色表现盒体的边缘，Blender 则真的做成圆角，所以贴着表面看时，两者可能不同。房间为 5.60 × 5.90 × 2.70 m，窗洞为 2.20 × 1.58 m。花园里的植物有几何模型。远处的树画在窗洞外 5.1 m 的全景面上。

| 机构 | 从关闭位置算起的行程 | 说明 |
| --- | ---: | --- |
| 上、下工作抽屉 | 390 mm | 托盘和判断物体是否在内的 site 随拉手移动 |
| 下方对开门、上方对开门、冰箱上方的柜门 | 90° | 紧挨高柜的那扇上方柜门在 79.6° 处停住 |
| 冰箱 | 94.5° | 转轴在左侧，冷冻抽屉独立滑动，行程 455 mm |
| 烤箱 | 90° | 绕下方 X 轴正向转动 |
| 微波炉 | 94° | 转轴在左侧 |
| 水龙头 | 75.6° | 从静止位置开始摆动 |

实际的 `table`，TIAGo 使用时高 550 mm，固定安装的机械臂使用时高 830 mm。中岛面板和砧板只是装饰。[夹层蛋糕](../../src/embodiedosworld/scenes/pastry.py)沿用 48 mm 积木的碰撞体。静态的食物、植物、背景和织物会出现在深度图中，但不产生接触。`python scripts/simulate_cloth.py` 可以重新生成布料素材。[机器人细节](../../src/embodiedosworld/robots/finishes.py)参照 [PAL 手册](https://docs.pal-robotics.com/tiago-single/handbook.html)和 [Franka 插图](https://raw.githubusercontent.com/frankarobotics/docs/master/source/_static/overview.png)近似制作，不增加质量或接触。

## 渲染 {#render}

需要 Linux Vulkan/EGL，以及 `PATH` 中带 Cycles 和 AgX 的 Blender **4.0.2**。把 `OIDN_LIBRARY` 设为 Open Image Denoise 2.3.0 共享库的路径。烘焙和参考图默认使用 CPU。

```sh
unset DISPLAY WAYLAND_DISPLAY EOW_BLENDER_PYTHON
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago
EOW_AUTO_BAKE=0 uv run python -m scripts.render_check out/modeled/live \
  --kitchen modeled --frames 40 --no-rates
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago \
  --samples 96 \
  --cameras out/modeled/live/tiago/cameras.json --output out/modeled/raw
uv run python -m scripts.denoise_kitchen "$OIDN_LIBRARY" out/modeled/raw \
  out/modeled/cycles
```

在保存的计时结果中查看 `baked`。两种预设都复用静态漫反射光、环境光遮蔽和一个反射探针。门能投下移动的阴影，但不会改变反射探针。quality 预设使用原生分辨率、4× MSAA、FXAA、折射和 2048 像素的太阳阴影。fast 预设保留 FXAA，使用 1024 像素的太阳阴影和较小的纹理。Cycles 使用 AgX，片门高度为 24 mm。SDK 相机保持各自的针孔标定。

[表面贴图](../../src/embodiedosworld/rendering/patina.py)使用固定的种子。[食品素材](../../src/embodiedosworld/render_assets/pantry)改自 Poly Haven 的 [Croissant](https://polyhaven.com/a/croissant)、[Lemon](https://polyhaven.com/a/lemon) 和 [Food Apple 01](https://polyhaven.com/a/food_apple_01)（[CC0](https://polyhaven.com/license)），改为 Z 轴朝上，使用 MuJoCo 法线和 512 像素的 JPEG 贴图。另见[木材和天空](rendering.md#assets)以及 [RoboCasa 署名](kitchen-assets.md)。

录制[高清演示](showcase.md)，使用 `python scripts/showcase.py --robot panda --task pick --kitchen modeled --hd --output out/pick`。耗时和画质见[测量结果](scene-measurements.md#modeled-kitchen)。

## 验证 {#validation}

```sh
uv run pytest
uv run python scripts/check_tasks.py --no-video --output out/modeled/known
uv run python scripts/check_tasks.py --kitchen modeled --no-video \
  --output out/modeled/known-modeled
uv run python -m scripts.check_modeled_depth out/modeled/audit-quality
uv run python -m scripts.check_modeled_depth out/modeled/audit-fast --fast
```

两组任务使用相同的阈值。抽屉和冰箱测试会调整这些设施的位置，让机器人够得到。TIAGo 放瓶子时还会直接控制躯干。

深度检查从近裁剪面开始，每隔 11 个像素，把对外提供的深度数组与经典渲染器的深度、射线和三角形进行比较。检查覆盖平移后的头部视角和打开的关节，不包括机器人和桌上可移动物体的像素。分析时使用 JSON 中的浮点误差。以毫米为单位的 PNG 在 65.535 m 处饱和。
