# 用脚本控制机器人

Python API 让仿真器在你自己的程序里运行，适合快速试一个动作或搭建一项测试。脚本能看到全部信息，包括物体的真实位置，所以不要用它给系统评分。评分时请[通过 gRPC 接入](connect.md)。

开始前需要[机器人模型和精简厨房](setup.md#more-examples)。

## 拿起杯子 {#pick-up-a-cup}

下面的程序把 Panda 的手移到杯子处，合上夹爪，提起 10 cm。然后拍一张图像，把深度换算成三维点。

```python
from embodiedosworld.camera import point_cloud
from embodiedosworld.sdk import Simulation

with Simulation("panda", kitchen=True) as sim:
    sim.step(400)  # let everything settle
    _, rotation = sim.arm.get_tcp_pose()
    x, y, z = sim.robot.station  # where the cup stands

    sim.arm.move_tcp([x, y, z + .046], rotation)
    sim.gripper.close()
    sim.arm.move_tcp([x, y, z + .146], rotation)

    rgb, depth, K, pose = sim.camera.capture()
    points = point_cloud(depth, K, pose)
```

位置是世界坐标系中的坐标，单位为米。旋转用四元数表示，标量在前。`move_tcp` 在机械臂到位后返回。如果想让程序立即往下执行，传入 `blocking=False`，再调用 `sim.step()` 推进时间。

## 把夹爪张开一部分 {#open-the-gripper-part-of-the-way}

```python
from embodiedosworld.sdk import Simulation

with Simulation("ur5e") as sim:
    hand = sim.gripper
    hand.set_width(hand.max_width / 2, force=14)
    sim.step(800)
    print(hand.get_width())
    hand.open()
```

`set_width` 的单位是米，调用后立即返回。`open` 和 `close` 会等手指稳定后才返回。如果手指之间夹着东西，`get_width` 返回它的尺寸，由此可以判断是否抓住。

## 驾驶 TIAGo {#drive-tiago}

```python
from embodiedosworld.sdk import Simulation

with Simulation("tiago", kitchen=True) as sim:
    sim.base.set_velocity(.1, 0.)  # forward m/s, turn rad/s
    sim.step(500)
    sim.base.stop()
    sim.step(100)
    print(sim.base.get_odometry())  # about [0.05, 0, 0]
```

底盘会一直移动，直到你让它停下。`reset_odometry` 把当前位置设为新的零点。

## 测试全部六种机械臂 {#test-all-six-arms}

你可以运行全部六种机械臂，也可以用 `--robot` 指定一种[机器人](robots.md)，例如 `uv run scripts/demo.py --robot ur5e`。在终端里查看提起的高度和最后放置的误差。

```sh
uv run pytest -q tests/test_embodiedosworld.py tests/test_robots.py
uv run scripts/demo.py
uv run scripts/demo.py --pour
```


::: details 模型与真实机器人的差别
重力补偿、位置增益和摩擦都是仿真设置。[工具安装点](../../src/embodiedosworld/robots/grippers.py)在 UR5e 上使用 `attachment_site`，在 Gen3 上使用 `pinch_site`。PiPER 使用 81 mm 的垫座，手指联动也更快。xArm 的手指摩擦和电枢惯量（armature）设得较低。

[Menagerie 的单臂 TIAGo](https://github.com/google-deepmind/mujoco_menagerie/blob/526cc497b73413ecd990200b926be9357c6e6b26/pal_tiago/tiago.xml) 模型有两个驱动轮、若干脚轮和一个激光雷达。外观近似 PAL 官方资料中的[头部](https://docs.pal-robotics.com/tiago-dual/_images/Head_parts.png)、[机械臂](https://github.com/pal-robotics/tiago_robot/blob/234b653b2a063e89bcdf7c9b2c419272531eab5a/tiago_description/urdf/arm/arm.urdf.xacro#L56-L182)和[升降躯干](https://docs.pal-robotics.com/tiago-dual/_images/Torso_lifter.png)。

TIAGo 启动时躯干高度为 0.15 m，指杆和指垫使用各自的碰撞盒。[表面贴图](../../src/embodiedosworld/robots/tiago_finishes.py)在 Filament 和 Cycles 中共用一套 UV。深色窗口只是装饰。Classic 渲染器使用纯色。见[复位测量](early-measurements.md#robot-checks)。
:::
