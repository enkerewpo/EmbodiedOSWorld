# 所有机器人用同一套接口

固定机械臂、带轮子的机械臂和机器狗，电机各不相同，但你的程序不必关心这些。这里的每种机器人都由同样几类设备组成，同一类设备在所有机器人上的方法都一样，全部是普通的 Python 函数。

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

长度单位是米，角度是弧度，力是牛顿。

| 设备 | 方法 | 对应的 Robonix 原语 |
| --- | --- | --- |
| `arm` | `get_joint_positions`、`get_tcp_pose`、`move_joints`、`move_tcp` | `arm`：`joint_states`、`end_pose`、`joint_command`、`pos_command` |
| `gripper` | `get_width`、`set_width`、`open`、`close`、`max_width` | `gripper`：`state`、`move`、`open`、`grip`、`info` |
| `base` | `get_odometry`、`move` | `chassis` 和 `quadruped`：`odom`、`move`、`twist_in` |
| `camera`、`wrist`、`head` | `capture` | `camera`：`snapshot`、`depth_snapshot`、`intrinsics`、`extrinsics` |
| `head`、`torso` | `turn`、`move` | 暂无 |
| 卫星接收机 | `robot.state()["gnss"]` | `gnss`：`fix`、`rtk_status` |

设备的分类参照 [Robonix](robonix.md) 的原语。Robonix 是在真实机器人上运行的智能体操作系统，所以两边对接需要的代码很少。这里的一切都在同一个进程里运行，因此用 Python 函数代替消息。

机器人没有的设备是 `None`。超出范围的目标会被拒绝并说明原因，不会悄悄改成别的值。传入 `blocking=False`，机器人移动时程序可以继续往下走，之后再用 `wait()` 等它。

`robot.base.navigate(x, y, yaw)` 是在这之上的功能：它根据激光看到的东西规划绕行路线。激光会把台阶和坡道当成墙，遇到它们请用 `move`。

## 每一层在哪里 {#layers}

| 层 | 文件 | 它知道什么 |
| --- | --- | --- |
| 你的程序 | | 只知道设备 |
| `Robot`、MCP 和命令行工具 | `robot.py`、`connect/tools.py` | 只知道设备 |
| 接口 | [`interfaces.py`](../../src/embodiedosworld/interfaces.py) | 每类设备一个抽象类，不涉及任何机器人 |
| 驱动 | [`robots/drivers.py`](../../src/embodiedosworld/robots/drivers.py)、[`go2.py`](../../src/embodiedosworld/robots/go2.py)、[`go2_piper.py`](../../src/embodiedosworld/robots/go2_piper.py) | 某一种机器人的电机 |
| 机器人 | [`robots/__init__.py`](../../src/embodiedosworld/robots/__init__.py) | 哪个模型配哪些驱动 |

gRPC 只是给在其他进程或用其他语言运行的系统留的入口，由 [`connect/server.py`](../../src/embodiedosworld/connect/server.py) 把消息变成同样的调用。Python 程序用不到它。

## 添加机器人 {#add-a-robot}

一种机器人就是 `ROBOTS` 里的一条。优傲 UR5e 配 Robotiq 夹爪，用的是两个现成的驱动：

```python
"ur5e": RobotModel(
    "universal_robots_ur5e/ur5e.xml", "base",
    dict(arm="drivers.ServoArm", gripper="drivers.Robotiq2F85"),
    # then joint names, limits and the pose at the start
    …)
```

如果电机需要新的控制方式，就写一个驱动。再加一种两指夹爪，全部代码只有这些：

```python
class PandaHand(SlidingFingers):
    def _command(self, width, force):
        # what the motor gets, and its force limit
        return 255*width/self.max_width, 2*force
```

驱动的 `update` 在每个仿真毫秒的物理计算之前运行一次。[机器狗](robots.md#unitree-go2)腿部的力矩就是在那里算出来的。

然后运行测试，它会让 `ROBOTS` 里的每种机器人跑同一个程序。

```sh
uv run pytest tests/test_interfaces.py
```
