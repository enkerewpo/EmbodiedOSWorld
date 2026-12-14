# 所有机器人使用同一套接口

固定机械臂、带轮子的机械臂和四足机器人的电机各不相同，但程序无需关注这些差异。这里的每种机器人均由相同的几类设备组成，同一类设备在所有机器人上的方法相同，且均为普通的 Python 函数。

```python
from embodiedosworld import Robot

def look_closer(robot):
    if robot.base:  # wheels or legs
        robot.base.navigate(1, .5)
    if robot.arm:
        place, _ = robot.arm.get_tcp_pose()
        robot.arm.move_tcp(place - [0, 0, .03])
        robot.gripper.open()
    return robot.camera.capture()

yard = {"schema": "scene.v1", "ground": "paving"}
for name in ("tiago", "go2", "go2_piper"):
    with Robot(name, scene=yard) as robot:
        picture = look_closer(robot)

with Robot("panda") as robot:  # at its table
    picture = look_closer(robot)
```

## 设备 {#devices}

长度单位为米，角度单位为弧度，力的单位为牛顿。

| 设备 | 方法 | Robonix 原语 |
| --- | --- | --- |
| `arm` | `get_joint_positions`、`get_tcp_pose`、`move_joints`、`move_tcp` | `arm`：`joint_states`、`end_pose`、`joint_command`、`pos_command` |
| `gripper` | `get_width`、`set_width`、`open`、`close`、`max_width` | `gripper`：`state`、`move`、`open`、`grip`、`info` |
| `base` | `get_odometry`、`move` | `chassis` 和 `quadruped`：`odom`、`move`、`twist_in` |
| `camera`、`wrist`、`head` | `capture` | `camera`：`snapshot`、`depth_snapshot`、`intrinsics`、`extrinsics` |
| `head`、`torso` | `turn`、`move` | 暂无 |
| 卫星接收机 | `robot.state()["gnss"]` | `gnss`：`fix`、`rtk_status` |

设备的类别参照 [Robonix](robonix.md) 的原语。Robonix 是运行于真实机器人的智能体操作系统，因此二者对接所需的代码很少。这里的一切均在同一个进程中运行，因此以 Python 函数代替消息。

机器人不具备的设备为 `None`。超出范围的目标会被拒绝并说明原因，不会被静默修改。传入 `blocking=False` 时，机器人运动期间程序继续执行，之后可调用 `wait()` 等待。

`robot.base.navigate(x, y, yaw)` 是在此基础上的功能：它根据激光探测到的障碍规划绕行路线。扫描会将台阶和坡道视为墙，因此遇到它们时应使用 `move`。

## 各层的位置 {#layers}

| 层 | 文件 | 所知内容 |
| --- | --- | --- |
| 用户程序 | | 仅设备 |
| `Robot`、MCP 和 shell 工具 | `robot.py`、`connect/tools.py` | 仅设备 |
| 接口 | [`interfaces.py`](../../src/embodiedosworld/interfaces.py) | 每类设备一个抽象类，不涉及具体机器人 |
| 驱动 | [`robots/drivers.py`](../../src/embodiedosworld/robots/drivers.py)、[`go2.py`](../../src/embodiedosworld/robots/go2.py)、[`go2_piper.py`](../../src/embodiedosworld/robots/go2_piper.py) | 某一种机器人的电机 |
| 机器人 | [`robots/__init__.py`](../../src/embodiedosworld/robots/__init__.py) | 各模型与驱动的对应关系 |

gRPC 仅为在其他进程或使用其他语言运行的系统提供入口，由 [`connect/server.py`](../../src/embodiedosworld/connect/server.py) 将其消息转换为相同的调用。Python 程序无需使用 gRPC。

## 添加机器人 {#add-a-robot}

一种机器人对应 `ROBOTS` 中的一个条目。配备 Robotiq 夹爪的 Universal Robots UR5e 使用两个已有的驱动：

```python
"ur5e": RobotModel(
    "universal_robots_ur5e/ur5e.xml", "base",
    dict(arm="drivers.ServoArm", gripper="drivers.Robotiq2F85"),
    # then joint names, limits and the pose at the start
    …)
```

若电机需要新的控制方式，则编写新的驱动。对于另一种两指夹爪，全部代码如下：

```python
class PandaHand(SlidingFingers):
    def _command(self, width, force):
        # what the motor gets, and its force limit
        return 255*width/self.max_width, 2*force
```

驱动的 `update` 在每个仿真毫秒的物理计算之前运行一次。[四足机器人](robots.md#unitree-go2)腿部的力矩在其中计算。

随后运行测试，测试会使 `ROBOTS` 中的每种机器人执行同一个程序。

```sh
uv run pytest tests/test_interfaces.py
```
