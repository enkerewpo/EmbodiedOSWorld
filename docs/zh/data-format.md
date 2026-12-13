# 数据格式与导出

[采集数据](data.md)说明怎样录制。这一页介绍录制得到的文件，以及怎样转换格式。

## 录制文件 {#files-in-a-recording}

| `recording.v1` 文件 | 内容 |
| --- | --- |
| `episode.json` | 最后写入。包括来源、机器人、任务、种子、相机和关节顺序、帧率、帧数、配置及其 SHA-256、事件、指令版本、确认记录和判定结果 |
| `samples.npz` | Tick、关节位置和速度、夹爪、里程计、世界位姿、控制量、目标、指令、指令版本和检查器进度 |
| `frames/000000.npz`, … | 每个相机的 `_rgb`（uint8 HWC）、`_depth`（float32，沿光轴的米数）、`_valid`、`_K`、`_T_world_camera`。无效图像全为零。 |
| `privileged/` | 可选。glTF、位姿、液面，以及物体 ID 和类型掩码。不会导出。 |

`--fps` 或 `--record-fps` 取整数（1–1000）。[采样时刻](../../src/embodiedosworld/episodes/collection.py)取最近的 tick，正好居中时向上取，不包括截止时刻。按 30 Hz 录制 2.6 秒得到 78 帧（tick 0, 33, 67, …, 2567）。观测在事件之后采集。标签记录插值之后、积分之前实际施加的控制量。

世界位姿使用米和 WXYZ 四元数。角度使用弧度。里程计给出相对于复位位置的 XY 和偏航角。`ctrl` 保存执行器设定值，`joint_target` 保存终点。`tcp_valid` 标明目标是否为笛卡尔目标。`gripper_valid` 置位之前，标签中的夹爪宽度默认为全开。`gripper_force` 是每个夹爪指的力，单位为牛顿。`progress` 是当前生效的谓词的平均值，没有谓词时为 NaN。

## 转换为其他格式 {#convert-to-other-formats}

导出工具可以写 LeRobot v3、robomimic HDF5 和 RLDS/TFDS。

机器人、关节顺序、帧率、相机和分辨率都相同的数据才能放在一组。用 `--success-only` 只导出成功的，用 `--failure-only` 只导出失败的，默认全部导出。`--verify` 检查读取器的输出、元数据，以及 `originals/NNNNNN/{metadata.json,samples.npz}` 中样本的每个字节。

| LeRobot v3 特征 | 策略的输入或目标 |
| --- | --- |
| `observation.state` | 实测关节弧度，然后是夹爪宽度（m） |
| `observation.images.external`、`observation.images.wrist` | RGB，这里是 128 × 96 |
| `action` | 关节伺服的绝对目标、宽度目标、前进速度 m/s 和偏航角速度 rad/s（固定底座的机器人后两项为零） |
| `task` | 当前有效的指令，用换行分隔。ACT 不使用文本。 |

LeRobot 使用 float32 向量和有损 H.264（YUV420p，CRF 18，GOP 12）。如果需要精确的像素，请保留原始文件。`--width` 只缩放 RGB。与 `originals/NNNNNN/depth/` 中的原始深度、有效标记和标定配合使用时，要相应缩放内参。

robomimic 和 TFDS 保留 RGB、深度、状态和动作的精度。TFDS 要装在单独的环境里。

```sh
uv pip install h5py
uv pip install --no-deps robomimic==0.3.0
.venv/bin/python scripts/export_data.py out/lifts --format robomimic \
  --output out/hdf5 --verify
uv run --no-project --python 3.12 --with tensorflow==2.22.0 \
  --with tensorflow-datasets==4.9.10 scripts/export_data.py out/lifts \
  --format rlds --output out/rlds --verify
```

- 用 `SequenceDataset` 打开 `out/hdf5/demo.hdf5`，设置 `actions`、`dones` 和 `load_next_obs=False`。
- 用 `tfds.builder_from_directory` 打开 `out/rlds/embodied_os_world/1.0.0`。因时间上限而截断时（`is_last=true`，`is_terminal=false`），要屏蔽最后一个动作。

这两种格式都不保证符合 LIBERO 的动作或仿真器约定。
