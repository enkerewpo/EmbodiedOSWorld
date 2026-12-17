# Robonix 将瓶子放入冰箱

> 将带盖的瓶子直立放入冰箱，松开瓶子，然后关上门。

[Robonix](https://github.com/syswonder/robonix) 接收到该请求，面前是一台 Panda 机械臂和一个关闭的冰箱。系统未获告知把手和瓶子的位置，也没有现成的抓取技能。本页说明此类系统如何利用 EmbodiedOSWorld 提供的图像、深度和关节角度完成任务。

<figure>
<Movie name="robonix" picture="robonix" label="Robonix 打开冰箱，放入瓶子，然后关上门" />
<figcaption>动作按仿真时间的速度播放，模型推理期间的停顿已缩短。</figcaption>
</figure>

## Robonix 可用的条件 {#what-robonix-had-to-work-with}

Robonix 的规划器是一个编写 Python 的语言模型。它可调用函数拍摄图像、读取深度、读取机械臂状态、计算关节角度，以及移动机械臂或夹爪。变量在多次调用之间保留在内存中，因此模型可在一步中测量，并在下一步中使用测量结果。

它未获得物体位置、抓取规划器和预先录制的动作，也无法看到自己的评分。

## 第 1 步：在图像中定位物体 {#step-1-find-things-in-the-picture}

![外部相机画面，标出了沿冰箱门、把手和瓶子取样的像素](https://embodiedos.world/media/robonix-pixels.png)

模型通过观察图像，在门边、把手和瓶子上选取像素。根据深度和相机标定参数，每个像素可换算为机器人附近的一个位置。使用 Python 库时调用 `picture.point(u, v)`，计算方法见[坐标系与单位](coordinates.md#cameras)。

## 第 2 步：估算形状 {#step-2-work-out-the-shapes}

![俯视图，标出估算的铰链、把手和瓶子](https://embodiedos.world/media/robonix-geometry.png)

单个像素仅对应表面上的一个点。模型综合多个点，估算铰链位置、把手位置和瓶子宽度，再根据铰链和把手规划拉门的弧形轨迹。

## 第 3 步：运动与检查 {#step-3-move-and-check}

1. **开门。** 机械臂将闭合的指尖钩在把手后方，沿弧线拉开。机械臂未到达预期位置时，模型重新测量并修正倾角。
2. **放置瓶子。** 机械臂抓住瓶子，同时监测夹爪的开口。只要手指未合拢，即表明瓶子仍在夹爪中。机械臂在下层搁板上松开瓶子，再拍摄图像检查结果。
3. **关门。** 第一次观察门时未找到任何点，模型改在其他位置观察，估算门的开启角度，再分若干小步将门推上。

判定程序始终掌握真实位置，并确认了结果；Robonix 从未获得这些位置。

Robonix 还可利用[其现有服务](robonix-services.md)完成建图、导航和机械臂规划。
