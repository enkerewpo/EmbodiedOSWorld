# 采集数据

每次测试都可以连同相机图像、关节位置、命令和评分一起保存。你可以用这些记录弄清系统为什么做出某个决定，也可以用来训练策略。

## 录制并浏览两次测试 {#record-and-browse-two-episodes}

你需要先装好[全部六种机器人](setup.md#more-examples)。第一条命令录制 TIAGo 正确完成任务的过程。第二条录制一台始终不动的 Panda，所以它会失败。

```sh
uv run scripts/collect_data.py out/review \
  --robot tiago --task replace --privileged
uv run scripts/collect_data.py out/review \
  --robot panda --task lift_cup --control idle --seed 18
uv run scripts/view_data.py out/review
```

最后一条命令在浏览器里打开查看器。你可以按任务、机器人或结果筛选，逐步查看图像，点击曲线跳到对应时刻。把鼠标移到深度图上，可以读出距离。`--privileged` 还会保存物体位置，查看器里会多出一个 3D 视图。

## 录制你自己的系统 {#record-your-own-system}

启动 worker 时加上 `--record-fps`，再在第二个终端启动[你的客户端](connect.md)。

```sh
uv run python -m embodiedosworld.server \
  episodes/changes.json out/trial --record-fps 10
```

数据写到 `out/trial/recording/`。录制不会改变客户端收到的内容。尽量使用锁步模式，因为保存大量图像可能太慢，跟不上实时。

## 自己操控机器人 {#drive-the-robot-yourself}

用一个时间较长的锁步测试启动 worker，并加上 `--source teleop`，把数据标为人工操控。然后运行这个客户端。

```sh
uv run --with pygame-ce scripts/teleop.py
```

| 动作 | 键盘 | `--gamepad`（映射因手柄而异） |
| --- | --- | --- |
| 沿底座 X/Y/Z 方向点动工具，朝向不变 | W/S、A/D、R/F | 轴 1/0，Z 用按键 5/4 |
| 张开/闭合 | O/C | 按键 0/1 |
| 前进/转向 | 方向键 | 轴 3/2 |

加上 `--gamepad` 可以使用手柄。移动 TIAGo 的机械臂之前，先停住底盘。如果提前关闭窗口，测试会结束，没有评分。

## 批量录制脚本测试 {#record-many-scripted-episodes}

用脚本运行，不需要模型就能得到成功的示例。从 `--seed` 开始，每次测试使用下一个种子。

```sh
uv run scripts/collect_data.py out/lifts --task lift_cup \
  --seed 10000 --count 20 --randomize all
```

`--randomize all` 让每个场景都有变化。你也可以只指定几个因素，例如 `--randomize position yaw`。

| 因素 | 均匀随机取值 |
| --- | --- |
| `position` | 以 (0.46, 0) m 为中心，每个轴 ±80 mm。`--xy-mm` 最大可设为 100。其他物体移到四周。 |
| `yaw` | 绕近似圆形的杯子 ±180°（`--yaw-deg`） |
| `distractors` | 马克杯、碗和两个积木各有 50% 的概率出现，互不影响 |
| `lighting` | 强度 0.7–1.3。漫反射、镜面反射和头灯漫反射的 RGB 增益各自取 0.8–1.2 |
| `cameras` | 每个安装位置的每个轴平移 ±4 mm（`--camera-mm`），绕自身 XYZ 转动 ±2°（`--camera-deg`）。标定随位姿更新。 |
| `texture` | 橡木、木板、瓷砖或大理石 |

这些脚本直接读取物体的真实位置，所以它们的结果说明不了依靠相机的系统能做到什么程度。

## 不要让被测系统看到记录 {#keep-recordings-away-from-the-system-you-test}

记录里有后续指令、真实位置和评分规则。如果你要用某些测试来考察一个系统，就不要让它读到这些测试的记录。

接下来可以[训练策略](training.md)，或者查阅[文件格式](data-format.md)。
