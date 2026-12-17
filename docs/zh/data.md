# 采集数据

每次测试均可连同相机图像、关节位置、命令和评分一并保存。这些记录可用于分析系统作出某项决策的原因，也可用于训练策略。

## 录制并浏览两个测试 {#record-and-browse-two-episodes}

需先安装[全部机器人](setup.md#more-examples)。第一条命令录制 TIAGo 正确完成任务的过程。第二条命令录制始终不动的 Panda，因此该测试失败。

```sh
uv run scripts/collect_data.py out/review \
  --robot tiago --task replace --privileged
uv run scripts/collect_data.py out/review \
  --robot panda --task lift_cup --control idle --seed 18
uv run scripts/view_data.py out/review
```

最后一条命令在浏览器中打开查看器。可按任务、机器人或结果筛选测试，逐步查看图像，点击曲线跳转到对应时刻。将鼠标指向深度图可读出距离。`--privileged` 还会保存物体位置，查看器中因此增加 3D 视图。

## 录制自有系统 {#record-your-own-system}

启动 worker 时添加 `--record-fps`，再在第二个终端中启动[客户端](connect.md)。

```sh
uv run eow serve episodes/changes.json out/trial --record-fps 10
```

数据写入 `out/trial/recording/`。录制不改变客户端收到的内容。应尽量使用锁步模式，因为保存大量图像可能过慢，无法满足实时模式的要求。

## 手动操控机器人 {#drive-the-robot-yourself}

以下命令启动仿真器和指定的测试，并打开操控窗口。数据标记为人工操控。

```sh
uv run scripts/teleop.py --episode episodes/scenes/street.json
```

若 worker 已在运行，用 `--address` 指定其地址。

| 动作 | 键盘 | `--gamepad` |
| --- | --- | --- |
| 沿底座 X/Y/Z 方向点动工具，朝向不变 | W/S、A/D、R/F | 左摇杆，Z 方向使用肩键 |
| 张开/闭合 | O/C | 下方/右侧功能键 |
| 行驶/转向 | 方向键 | 右摇杆 |
| 暂停 | 空格键 | |
| 退出 | Esc，或关闭窗口 | |

主画面跟随移动机器人。拖动可改变视角，滚动可缩放，双击恢复默认视角。可在 Episode 窗口中选择其他相机，或点击小画面切换。各窗口均可移动、缩放和折叠。

窗口以每秒 30 帧为目标，使用 Filament 的 `fast` 档。在配备 M3 和 16 GB 内存的 MacBook Air 上，街道场景约为每秒 28 帧。设置 `EOW_RENDER_QUALITY=quality` 可获得更柔和的阴影，但帧率会降低。

添加 `--gamepad` 可使用手柄。移动 TIAGo 的机械臂之前，应先停止其底盘。若提前退出，测试结束且无评分。

## 批量录制脚本测试 {#record-many-scripted-episodes}

脚本运行无需模型即可得到成功的示例。每个测试使用 `--seed` 之后的下一个种子。

```sh
uv run scripts/collect_data.py out/lifts --task lift_cup \
  --seed 10000 --count 20 --randomize all
```

`--randomize all` 使每个场景均发生变化。也可仅指定个别因素，例如 `--randomize position yaw`。

| 因素 | 均匀随机取值 |
| --- | --- |
| `position` | 以 (0.46, 0) m 为中心，每个轴 ±80 mm。`--xy-mm` 最大可设为 100。其他物体移至外围。 |
| `yaw` | 绕近似圆形的杯子 ±180°（`--yaw-deg`） |
| `distractors` | 马克杯、碗和两个方块各以 50% 的概率出现，相互独立 |
| `lighting` | 强度 0.7–1.3；漫反射、镜面反射和头灯漫反射的 RGB 增益各自独立取 0.8–1.2 |
| `cameras` | 每个安装位置的每个轴平移 ±4 mm（`--camera-mm`），绕自身 XYZ 轴旋转 ±2°（`--camera-deg`）。标定随位姿更新。 |
| `texture` | 橡木、木板、瓷砖或大理石 |

这些脚本直接读取物体的真实位置，因此其结果不能说明基于相机的系统的表现。

## 禁止被测系统读取记录 {#keep-recordings-away-from-the-system-you-test}

记录包含后续指令、真实位置和评分规则。用于考察某一系统的测试，其记录不得提供给该系统读取。

后续可[训练策略](training.md)，或查阅[文件格式](data-format.md)。
