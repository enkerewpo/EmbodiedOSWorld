# Robonix 把瓶子放进冰箱

> 把盖着盖子的瓶子直立放进冰箱，松手，然后关上门。

[Robonix](https://github.com/syswonder/robonix) 收到了这个请求，面前是一台 Panda 机械臂和一个关着门的冰箱。没有人告诉它把手和瓶子在哪里，它也没有现成的抓取技能。本页说明它怎样根据相机图像完成任务。

<figure>
<video controls playsinline preload="none" width="1280" height="720" poster="../media/robonix.jpg" :src="withBase('/media/robonix.mp4')" aria-label="Robonix 打开冰箱，放入瓶子，然后关上门"></video>
<figcaption>2 分 47 秒。动作按仿真时间的速度播放，模型思考造成的停顿每次剪到 1.5 s。</figcaption>
</figure>

<script setup>
import { withBase } from 'vitepress'
</script>

## Robonix 有哪些条件 {#what-robonix-had-to-work-with}

Robonix 的规划器是一个编写 Python 的语言模型。它可以调用函数来拍照、读取深度、读取机械臂状态、计算关节角度，以及移动机械臂或夹爪。变量在多次调用之间保留在内存里，所以它可以在一步里测量，在下一步里使用结果。

它拿不到物体位置、抓取规划器和录好的动作，也看不到自己的评分。

## 第 1 步：在图像里找到物体 {#step-1-find-things-in-the-picture}

![外部相机的画面，标出了在冰箱门、把手和瓶子上取样的像素](../media/robonix-pixels.png)

模型看图选出 24 个像素，又沿三行像素读取深度，找到门的边缘。有了相机标定参数，每个带深度的像素都可以换算成相对于机器人的位置。

例如，像素 (382, 341) 到相机的距离是 1.346 m。换算后，这一点在机器人底座前方 447 mm、右侧 89 mm、上方 163 mm。

## 第 2 步：算出形状 {#step-2-work-out-the-shapes}

![俯视图，标出了估算的铰链、把手和瓶子](../media/robonix-geometry.png)

一个像素只对应表面上的一个点。模型综合多个点，估算出铰链的位置、把手的位置和瓶子的宽度，再根据铰链和把手规划出拉门的弧线。

## 第 3 步：移动并检查 {#step-3-move-and-check}

| 视频时间 | 过程 |
| --- | --- |
| 0:00 到 1:22 | 它把闭合的指尖伸到把手后面，钩住往外拉。机械臂停下时偏离目标 11 mm，于是它重新测量，并修正了倾角。 |
| 1:22 到 2:01 | 它估算出瓶子的半径是 31.9 mm，然后抓住瓶子。夹爪一直保持 59 到 66 mm 的开口，说明瓶子还在手里。它在下层搁板上松手，再查看结果。 |
| 2:01 到 2:40 | 它第一次查看门时没有找到任何点，于是换了一处再看。它估算门开着 35°，分六次移动把门推上。 |

完整过程见[结果页](agent-measurements.md#robonix-refrigerator)，其中也包括没能启动的那一次。
