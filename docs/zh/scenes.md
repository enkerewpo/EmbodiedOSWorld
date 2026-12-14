# 场景

**室内和室外是同一个世界。** 街道、入口、电梯和楼上的办公室都在同一个物理场景里，所以机器人一次运行就能从斑马线走到三楼的办公桌前，途中不加载任何东西。

**场景由你设计。** 按测试需要，把[积木](blocks.md)自由组合：一条街、一栋多层建筑、一家咖啡馆、一个车间，或者还没有人搭过的地方。只要写一个简短的文本文件，也可以[让编程智能体来写](author.md)。下面的场景都是示例，可以直接用，可以改，也可以完全从零开始。

| 场景 | 怎样启动 | 适合 |
| --- | --- | --- |
| [街道与办公楼](#street-and-office) | `examples/street/visit.py` | 从室外走到楼上 |
| [图书馆](#library) | `examples/town_library/visit.py` | 走遍一栋由文字生成的建筑 |
| [公寓](#apartment) | `--scene apartment` | 在房间之间行驶 |
| [露台](#patio) | `--scene patio` | 阳光和户外杂物 |
| [室内外连通](#indoors-to-outdoors) | `--scene connected` | 拿着东西穿过门口 |
| [建模厨房](#modeled-kitchen) | `--kitchen modeled` | 电器、橱柜和台面操作 |
| [贴图厨房](#textured-kitchen) | 在测试文件里写 `"kitchen": "real"` | RoboCasa 的电器和容器 |
| [精简厨房](#compact-kitchen) | `./quickstart` | 最初的测试、布料 |
| [桌面](#tabletop) | `Simulation("panda")` | 只做抓取 |

以 `--` 开头的选项可以加在 `./quickstart` 后面，例如：

```sh
./quickstart --scene apartment
```

## 街道与办公楼 {#street-and-office}

<Plate photo="street" alt="十字路口，办公楼剖开露出各个楼层，旁边有咖啡馆、红绿灯和树，一台机器人走在斑马线上" caption="街角全景，办公楼的正面没有画出。远处的房子是为了这张图片加上的" />

这是一个连续的世界。TIAGo 从斑马线出发，走坡道，穿过自动门，用手指按电梯，在三楼走出来。途中不加载任何东西，机器人也不会瞬间跳位。

```sh
uv run python examples/street/visit.py
```

```text
On the third floor, 7.14 m above the street, after 175 simulated seconds
```

街角用到的积木都列在 [`scene.json`](../../examples/street/scene.json) 里，改一改就是你自己的街道。第一次运行时会下载办公楼的贴图。

| 途中 | 机器人要应对什么 |
| --- | --- |
| 路口 | 车辆和行人的信号灯，带请求按钮 |
| 路缘和台阶 | 轮式机器人要找坡道，机器狗直接上台阶 |
| 入口 | 能感应到机器人的自动玻璃门 |
| 大堂 | 家具、绿植和前台 |
| 电梯或楼梯 | 要用手指按下的电梯按钮，或者每级不超过 17 cm 的楼梯 |
| 三楼 | 走廊、会议室和办公室 |

### 机器狗走楼梯 {#the-robot-dog-takes-the-stairs}

<Plate clip="stairs" alt="Go2 在办公楼里爬楼梯" caption="宇树 Go2 在同一栋办公楼的楼梯间" />

[宇树 Go2](robots.md#unitree-go2) 从同一条街出发，走上门口的台阶，穿过自动门，沿楼梯爬到二楼，再走下来。

```sh
uv run python examples/street/go2_stairs.py
```

背上机械臂后，它还能[开门、取快递、乘电梯](robots.md#with-an-arm)。

### 卫星定位 {#satellite-positioning}

在室外，机器人有带 RTK 的卫星定位。靠近建筑时定位变差，到门口就没有了，系统必须换一种方法确定自己的位置。[户外定位](positioning.md)给出了一次行驶的完整记录，并说明怎样在你自己的场景里启用。

## 图书馆 {#library}

<Plate photo="library" alt="街边一座两层的红砖图书馆，门口有台阶和坡道，TIAGo 停在门前" caption="从街上看到的图书馆" />

两层楼，十二个房间，两个出入口，一部电梯和一段楼梯。整栋建筑都来自 [`scene.json`](../../examples/town_library/scene.json) 里的房间和门的列表，没有为它写任何代码。在[任务](../../examples/town_library/kids_room.bddl)里，TIAGo 从街上出发，走坡道进门，穿过大堂，乘电梯到楼上的儿童室。

<Plate clip="library" alt="去掉屋顶的图书馆：TIAGo 驶上坡道，穿过玻璃门和大堂，来到电梯前" caption="前半段路程，8.5 倍速，画面中隐藏了屋顶" />

```sh
uv run eow try examples/town_library/scene.json \
  examples/town_library/kids_room.bddl \
  examples/town_library/visit.py --output out/library
```

怎样描述这样的建筑，见[逐层描述一栋建筑](author.md#a-building)。

## 公寓 {#apartment}

<Plate clip="room" alt="Panda 在客厅的桌上移动方块" caption="客厅" />

一条 1.53 m 宽的走廊连接客厅和书房。书房的门宽 1.18 m，位置错开，所以移动机器人必须在走廊里转弯。

<div class="catalog pair">

<Plate photo="apartment-hall" alt="沿走廊望去，经过两个门口" caption="走廊" />

<Plate photo="apartment-study" alt="书房里的书桌、显示器和书架" caption="书房" />

</div>

## 露台 {#patio}

<Plate clip="patio" alt="Panda 在露台的工作台上移动杯子" caption="露台和工作台" />

花盆、立柱和家具是实心的。树叶和遮阳伞会出现在相机图像和深度里，但机器人可以直接穿过。地面水平，各处的抓地力相同。

## 室内外连通 {#indoors-to-outdoors}

<Plate clip="leave" alt="TIAGo 夹着方块穿过敞开的门口" caption="从餐厅走到露台" />

餐厅通过一个宽 1.80 m、高 2.26 m 的门口通向露台，没有台阶。在[搬运任务](../../tasks/scenes/deliver_block.bddl)中，TIAGo 把一个黄色方块送到室外的桌子上，然后回到室内。

<div class="catalog pair">

<Plate photo="connected-garden" alt="从花园看到的外墙、门口和木桌" caption="从花园看过来" />

<figure class="plate">
<Movie name="crossing" picture="connected-delivery" label="TIAGo 拿着方块穿过门口，放到室外的桌子上，然后返回" />
<figcaption>由脚本完成的搬运，播放速度略快于实际速度</figcaption>
</figure>

</div>

::: details 怎样才算送到？
1. 底盘和夹着的方块都穿过门口，到达放置区域。
2. 夹爪松开时，方块直立在桌子上方，离桌面最多 30 mm。
3. 夹爪上移至少 70 mm，并且不再碰到方块。
4. 在最后 200 ms 内，机器人已经回到室内，方块静止在桌上。

测试还会检查错误的做法是否被判为失败：拿错成红色方块、留在室外、把方块掉在石板地上，或者松手时位置太高。
:::

## 建模厨房 {#modeled-kitchen}

<Plate photo="modeled" alt="TIAGo 站在厨房中岛旁，厨房里有绿色橱柜和一扇打开的窗" caption="厨房和中岛旁的 TIAGo" />

专门为本项目制作的厨房，5.6 × 5.9 m。冰箱、冷冻柜、烤箱、微波炉、抽屉和橱柜都能打开，窗外是花园。全部关节和行程见[建模厨房](modeled-kitchen.md)。

## 贴图厨房 {#textured-kitchen}

<Plate photo="textured" alt="Panda 在铺着木地板的厨房里，旁边有冰箱和炉灶" caption="带 RoboCasa 电器的厨房" />

电器、杯子、瓶子和碗改编自 RoboCasa 和 Objaverse。尺寸、名称和署名见[物体列表](kitchen-assets.md)。

## 精简厨房 {#compact-kitchen}

<Plate photo="compact" alt="Panda 身后有橱柜、水槽和抽屉" caption="精简厨房" />

[第一次测试](first-episode.md)用的就是这个厨房。里面有一个橱柜、两个抽屉、一台冰箱、一个水槽和一条布毛巾，下载量最小。关节列表见[精简厨房](kitchen.md)。

## 桌面 {#tabletop}

<Plate photo="tabletop" alt="Panda 旁边有一张矮桌，桌上有两个方块和三个容器" caption="只有一张桌子" />

适合用 [Python API](motion.md) 做抓取测试。

## 搭建自己的房间 {#build-your-own-room}

场景也可以是一个简短的 JSON 文件，写明[一个房间](author.md#the-scene)或[多层的建筑](author.md#a-building)，以及里面的积木。

## 在自己的测试里使用场景 {#use-a-scene-in-your-own-test}

在测试文件里设置 `"scene": "apartment"` 或 `"kitchen": "modeled"`。在 Python 中，把同样的名称传给 `Simulation`。

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="apartment") as sim:
    sim.step(250)
    image = Camera(sim, "observer").render()
```

三个较大的场景各有一次由脚本完成的参考运行，以及几次必须失败的运行。下面的命令检查全部运行。

```sh
uv run scripts/fetch_assets.py
uv run python -m scripts.check_scenes --output out/scene-tasks
```

## 素材和许可证 {#assets-and-licenses}

公寓、露台和室内外连通场景使用 [Poly Haven](https://polyhaven.com/license) 的模型、扫描数据和贴图，按 CC0 发布。各个厨房的来源写在各自的页面上：[建模厨房](modeled-kitchen.md)、[贴图厨房](kitchen-assets.md#attribution-and-modifications)和[精简厨房](kitchen.md#attribution-and-modifications)。

| 用途 | 来源 |
| --- | --- |
| 座椅和靠垫 | [Sofa 02](https://polyhaven.com/a/sofa_02)、[Throw Pillows 01](https://polyhaven.com/a/throw_pillows_01)、[Modern Arm Chair 01](https://polyhaven.com/a/modern_arm_chair_01)、[Dining Chair 02](https://polyhaven.com/a/dining_chair_02)、[Painted Wooden Bench](https://polyhaven.com/a/painted_wooden_bench) |
| 桌子和收纳 | [Dining Table](https://polyhaven.com/a/dining_table)、[Modern Coffee Table 01](https://polyhaven.com/a/modern_coffee_table_01)、[Wooden Bookshelf Worn](https://polyhaven.com/a/wooden_bookshelf_worn)、[Outdoor Table Chair Set 01](https://polyhaven.com/a/outdoor_table_chair_set_01) |
| 绿植 | [Potted Plant 01](https://polyhaven.com/a/potted_plant_01)、[Potted Plant 02](https://polyhaven.com/a/potted_plant_02)、[Planter Box 01](https://polyhaven.com/a/planter_box_01) |
| 托板上的食物扫描模型 | [Croissant](https://polyhaven.com/a/croissant)、[Lemon](https://polyhaven.com/a/lemon)、[Food Apple 01](https://polyhaven.com/a/food_apple_01) |
| 墙面和屋顶 | [White Plaster 02](https://polyhaven.com/a/white_plaster_02)、[Grey Plaster 02](https://polyhaven.com/a/grey_plaster_02)、[Clay Roof Tiles 02](https://polyhaven.com/a/clay_roof_tiles_02) |
| 木材和铺装 | [Wood Floor](https://polyhaven.com/a/wood_floor)、[Herringbone Parquet](https://polyhaven.com/a/herringbone_parquet)、[Floor Tiles 06](https://polyhaven.com/a/floor_tiles_06)、[Precast Stone Paving](https://polyhaven.com/a/precast_stone_paving)、[Wood Table 001](https://polyhaven.com/a/wood_table_001) |
| 草坪和土壤 | [Grass Ground](https://polyhaven.com/a/grass_ground)、[Farm Soil](https://polyhaven.com/a/farm_soil) |
| 日光 HDR 和备用的影棚 HDR | [Rooitou Park](https://polyhaven.com/a/rooitou_park)、[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) |

我们的[导出文件](../../src/embodiedosworld/render_assets/scenes)简化了网格，并调整了贴图尺寸。建筑结构、碰撞体和任务几何是本项目的一部分，使用 [Apache-2.0](../../LICENSE)。机器人模型保留[各自的许可证](robots.md#model-licenses)。
