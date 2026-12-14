# 建模厨房

<Plate photo="modeled" alt="TIAGo 位于建模厨房的中岛旁" caption="中岛旁的 TIAGo" />

本厨房为本项目专门制作，每扇门、每个抽屉和每件电器均可活动，窗外为花园。运行第一次测试的命令如下：

```sh
./quickstart --kitchen modeled
```

在测试文件中设置 `"kitchen": "modeled"`。在 Python 中使用 `Simulation("tiago", kitchen="modeled")`。两种方式均需[下载更多文件](setup.md#more-examples)。

::: details 保留简单杯子和旧评分
为精简厨房编写的测试文件，在指定 `--kitchen modeled` 后仍使用各自的杯子。若要在 Python 中得到相同的桌面，运行 `uv run python -m embodiedosworld.downloads.fetch_kitchen --oak-only`，再使用 `Simulation("panda", kitchen="modeled", legacy_objects=True, particles=8)`。
:::

## 构建与检查 {#build-and-inspect}

使用 MuJoCo 4.1.0 时，应在获取素材之前单独导出厨房设施。最后一条命令还会写出 `tiago.mjb`，其中包含机器人和任务物体。

```sh
uv sync --frozen
uv run python -m scripts.export_modeled out/modeled/fixtures.xml
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run python -m embodiedosworld.downloads.fetch_render
uv run python -m scripts.export_modeled out/modeled/fixtures.xml \
  --robot tiago
```

在 MuJoCo 中打开 `fixtures.xml`。初始姿态、控制和相机通过 SDK 使用。任务物体和橡木贴图由[贴图厨房](kitchen-assets.md)提供，厨房设施为本项目自行制作。

## 几何 {#geometry}

碰撞、深度、Studio 和 [Blender](../../src/embodiedosworld/rendering/blender_joinery.py) 均使用同一组[尺寸](../../src/embodiedosworld/scenes/joinery.py)。Studio 对盒体边缘进行着色处理，Blender 则将其制作为圆角，因此在掠射视角下两者的画面可能不同。房间尺寸为 5.60 × 5.90 × 2.70 m，窗洞尺寸为 2.20 × 1.58 m。花园植物具有几何模型。远处的树木位于窗洞外 5.1 m 的全景面上。

| 机构 | 自关闭位置起的行程 | 说明 |
| --- | ---: | --- |
| 上、下工作抽屉 | 390 mm | 托盘和容纳判定区域随拉手移动 |
| 下方对开门、上方对开门、冰箱上方柜门 | 90° | 紧邻高柜的上方柜门在 79.6° 处停止 |
| 冰箱 | 94.5° | 转轴位于左侧，冷冻抽屉独立滑动，行程 455 mm |
| 烤箱 | 90° | 绕下方 X 轴正向转动 |
| 微波炉 | 94° | 转轴位于左侧 |
| 水龙头 | 75.6° | 自静止位置起摆动 |

实际的 `table` 高度，TIAGo 使用时为 550 mm，固定机械臂使用时为 830 mm。中岛面板和砧板仅作装饰。[夹层蛋糕](../../src/embodiedosworld/scenes/pastry.py)沿用 48 mm 积木的碰撞体。静态的食物、植物、背景和织物在深度图中可见，但不产生接触。运行 `python scripts/simulate_cloth.py` 可重新生成布料素材。[机器人细节](../../src/embodiedosworld/robots/finishes.py)参照 [PAL 手册](https://docs.pal-robotics.com/tiago-single/handbook.html)和 [Franka 插图](https://raw.githubusercontent.com/frankarobotics/docs/master/source/_static/overview.png)近似制作，不增加质量或接触。

## 渲染 {#render}

渲染需要 Linux Vulkan/EGL，以及 `PATH` 中带有 Cycles 和 AgX 的 Blender **4.0.2**，并将 `OIDN_LIBRARY` 设置为 Open Image Denoise 2.3.0 共享库的路径。烘焙和参考照片默认使用 CPU。

```sh
unset DISPLAY WAYLAND_DISPLAY EOW_BLENDER_PYTHON
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless
export EOW_RENDERER=filament EOW_RENDER_QUALITY=quality
uv run python -m scripts.bake_kitchen --kitchen modeled --robot tiago
```

两种预设均复用静态漫反射光、环境光遮蔽和一个反射探针。门会投下移动的阴影，但不改变反射探针。quality 预设使用原生分辨率、4× MSAA、FXAA、折射和 2048 像素的太阳阴影。fast 预设保留 FXAA 和 1024 像素的太阳阴影，并使用较小的贴图。Cycles 使用 AgX 和 24 mm 的垂直片门。SDK 相机保持各自的针孔标定。

[表面贴图](../../src/embodiedosworld/rendering/patina.py)使用固定的随机种子。[食品素材](../../src/embodiedosworld/render_assets/pantry)改编自 Poly Haven 的 [Croissant](https://polyhaven.com/a/croissant)、[Lemon](https://polyhaven.com/a/lemon) 和 [Food Apple 01](https://polyhaven.com/a/food_apple_01)（[CC0](https://polyhaven.com/license)），已转换为 Z 轴朝上，使用 MuJoCo 法线和 512 像素的 JPEG 贴图。另见[木材与天空](rendering.md#assets)以及 [RoboCasa 署名](kitchen-assets.md)。

录制[高清演示](showcase.md)的命令为 `python scripts/showcase.py --robot panda --task pick --kitchen modeled --hd --output out/pick`。
