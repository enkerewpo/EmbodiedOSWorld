# 光线追踪 RGB-D 验收

`realtime-rt` 档位用于提供给模型的观测。验收对象应是策略实际读取的后端，而非视口或截图。环境变量中的 NVIDIA 设备名或 CUDA 探测成功，都不能单独证明所采样的 RGB-D 来自硬件光追。

## 运行验收

默认测试集只运行不依赖 GPU 的分派逻辑和阴性对照，无需安装专有渲染器：

```sh
uv run --locked pytest -q tests/test_rt_observations.py
```

原生验收需要受支持的 NVIDIA RTX 设备和驱动、[渲染](rendering.md)中所述的兼容 OVRTX 与 OVStage 包，以及不在沙箱中运行的 GPU 主机，详见 [NVIDIA 硬件要求](https://nvidia-omniverse.github.io/ovrtx/0.7.0/driver_requirements.html)和 [Python 安装说明](https://nvidia-omniverse.github.io/ovrtx/0.7.0/python_api/getting_started.html)。启用此项测试后，初始化或渲染失败**不会**被跳过：

```sh
NVIDIA_OMNIVERSE_PRODUCT_TELEMETRY_DISABLED=1 EOW_TEST_HARDWARE_RT=1 \
  uv run --locked pytest -q -s tests/test_rt_observations.py -k physical_rt
```

应将输出的实际配置来源与主机驱动版本一并保存。测试报告的 CUDA 驱动 API 版本不同于 NVIDIA 显示/计算驱动的发行版本。验收内容包括原生 API、实际生效的 RTX 模式、实际设备信息，以及在两个仿真采样点上，对一块在异色背景前移动的不透明彩色平板所成的原生 RGB 与轴向深度。离轴采样点用于排除把欧氏距离当作轴向距离的情况。测试还检查经标定的世界坐标反投影、内外参稳定、保留上一帧观测，以及采集本身不推进物理仿真。默认的模拟渲染器测试覆盖不回退、拒绝格式错误的输出、缺失深度的归一化，以及采集 tick 和标定信息在 MCP 与 gRPC 序列化中的传递；同时检查实时试验预热不会将严格 RTX 模式切换到 Classic 采集管线。CPU 替身不能作为原生 RTX 的证据。

## 场景范围与吞吐量

实际编写的场景须单独验收，不能根据不透明基本体的测试夹具推断所有内置场景均受支持。尤其是现有 Filament 场景可能包含生成或烘焙的摄影棚几何体、场景与材质贴图、透明玻璃、柔性布料和动态液面。这些属于不同的场景转换功能，验收测试也各不相同。不支持的功能必须报告，不得在基准运行中静默略去，也不得以 Classic RGB 或深度替代。保留一个简单的不透明场景作为准入对照，并为依赖的每项功能增加留出场景。

跨设备对照比较时，使用[固定状态 RGB-D 验证](rgbd-validation.md)，并事先声明传感器容差。记录实际使用的设备、API、驱动和渲染器版本，场景与状态摘要，分辨率和相机档位。RTPT 按渲染产品保留时序历史，因此预热和采集顺序也须作为协议的一部分保持一致。单个夹具目视通过，不能证明与真实传感器相符、与其他设备逐字节一致，或不同渲染档位下的得分等价。不同的观测档位应视为不同的实验条件。

首帧初始化应单独测量。按预定采样频率，报告预热后所有面向策略的视图的延迟中位数与 p95 以及丢帧数。条件允许时，分别报告 GPU 渲染、同步与回读、序列化的耗时，并报告模型推理时间和从观测到动作的端到端延迟，不能凭单帧成功就判断满足实时要求。
