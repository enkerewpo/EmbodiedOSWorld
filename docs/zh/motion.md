# 用脚本控制机器人

Python API 使仿真器在用户自己的程序中运行，适用于快速验证动作或构建测试。脚本可获取全部信息，包括物体的真实位置，因此不应用于系统评分。评分时请[通过 gRPC 接入](connect.md)。

开始前需准备[机器人模型和精简厨房](setup.md#more-examples)。

## 抓起杯子 {#pick-up-a-cup}

以下程序将 Panda 的手移动到杯子处，合上夹爪并提起 10 cm，随后拍摄一张图像，并将深度换算为三维点。

```python
from embodiedosworld.simulation import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)  # let everything settle
    _, rotation = sim.arm.get_tcp_pose()
    x, y, z = sim.robot.station  # where the cup stands

    sim.arm.move_tcp([x, y, z + .046], rotation)
    sim.gripper.close()
    sim.arm.move_tcp([x, y, z + .146], rotation)

    points = sim.camera.capture().points()  # one per pixel
```

位置为[世界坐标系](coordinates.md#world)中的坐标，单位为米。旋转以四元数表示，标量在前。省略旋转参数时，手的朝向保持不变。`move_tcp` 在机械臂到位后返回。如需程序立即继续执行，传入 `blocking=False`，并调用 `sim.step()` 推进时间。

## 部分张开夹爪 {#open-the-gripper-part-of-the-way}

```python
from embodiedosworld.simulation import Simulation

with Simulation("ur5e") as sim:
    hand = sim.gripper
    hand.set_width(hand.max_width / 2, force=14)
    sim.step(800)
    print(hand.get_width())
    hand.open()
```

`set_width` 的单位为米，调用后立即返回。`open` 和 `close` 等待手指稳定后才返回。如果手指之间夹有物体，`get_width` 返回该物体的尺寸，据此可判断抓取是否成功。

## 驱动 TIAGo {#drive-tiago}

```python
from embodiedosworld.simulation import Simulation

with Simulation("tiago", kitchen=True) as sim:
    sim.base.set_velocity(.1, 0.)  # forward m/s, turn rad/s
    sim.step(500)
    sim.base.stop()
    sim.step(100)
    print(sim.base.get_odometry())  # about [0.05, 0, 0]
```

底盘持续运动，直至调用停止。`reset_odometry` 将当前位置设为新的零点。

## 测试全部六种机械臂 {#test-all-six-arms}

可运行全部六种机械臂，也可用 `--robot` 指定一种[机器人](robots.md)，例如 `eosworld run scripts/demo.py --robot ur5e`。

```sh
uv run pytest -q tests/test_embodiedosworld.py tests/test_robots.py
eosworld run scripts/demo.py
eosworld run scripts/demo.py --pour
```


::: details 模型与真实机器人的差别
重力补偿、位置增益和摩擦都是仿真设置。[工具安装点](../../src/embodiedosworld/robots/grippers.py)在 UR5e 上使用 `attachment_site`，在 Gen3 上使用 `pinch_site`。PiPER 使用 81 mm 的垫座，手指联动速度更快。xArm 的手指摩擦和电枢惯量（armature）取值较低。

[Menagerie 的单臂 TIAGo](https://github.com/google-deepmind/mujoco_menagerie/blob/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago/tiago.xml) 模型包含两个驱动轮、脚轮和一个激光雷达。外观近似 PAL 官方资料中的[头部](https://docs.pal-robotics.com/tiago-dual/_images/Head_parts.png)、[机械臂](https://github.com/pal-robotics/tiago_robot/blob/234b653b2a063e89bcdf7c9b2c419272531eab5a/tiago_description/urdf/arm/arm.urdf.xacro#L56-L182)和[升降躯干](https://docs.pal-robotics.com/tiago-dual/_images/Torso_lifter.png)。

TIAGo 启动时躯干高度为 0.15 m，指杆和指垫分别使用独立的碰撞盒。[表面贴图](../../src/embodiedosworld/robots/tiago_finishes.py)在 Filament 和 Cycles 中共用一套 UV。深色窗口仅用于外观。Classic 渲染器使用纯色。
:::
