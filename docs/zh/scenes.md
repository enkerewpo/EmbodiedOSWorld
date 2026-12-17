# 场景

**室内与室外属于同一个世界。** 街道、入口、电梯和楼上的办公室处于同一个物理场景，机器人一次运行即可从斑马线到达三楼的办公桌前，途中无需加载其他内容。

**场景由用户设计。** 可按测试需要自由组合[积木](blocks.md)，构建街道、多层建筑、咖啡馆、车间，或尚无人构建过的场景。一个简短的文本文件即可描述场景，也可由[编程智能体编写](author.md)。以下场景为示例，可直接使用、修改，或从零开始构建。

| 场景 | 启动方式 | 适用于 |
| --- | --- | --- |
| [街道与办公楼](#street-and-office) | `examples/street/visit.py` | 从室外到达楼上 |
| [图书馆](#library) | `examples/town_library/visit.py` | 在由文本生成的建筑中寻找房间 |
| [公寓](#apartment) | `--scene apartment` | 在房间之间行驶 |
| [露台](#patio) | `--scene patio` | 阳光与户外杂物 |
| [室内外连通](#indoors-to-outdoors) | `--scene connected` | 携带物体穿过门口 |
| [建模厨房](#modeled-kitchen) | `--kitchen modeled` | 电器、橱柜与台面操作 |
| [贴图厨房](#textured-kitchen) | 在测试文件中设置 `"kitchen": "real"` | RoboCasa 电器与容器 |
| [精简厨房](#compact-kitchen) | `eosworld quickstart` | 初次测试、布料 |
| [桌面](#tabletop) | `Simulation("panda")` | 仅抓取 |

以 `--` 开头的选项可附加在 `eosworld quickstart` 之后，示例如下：

```sh
eosworld quickstart --scene apartment
```

## 街道与办公楼 {#street-and-office}

<Plate photo="street" alt="十字路口：办公楼以剖视方式显示各楼层，周围有咖啡馆、红绿灯和树木，一台机器人位于斑马线上" caption="街角全景，图中省略了办公楼的正立面" />

该场景是一个连续的世界。TIAGo 从斑马线出发，经坡道和自动门，用手指呼叫电梯，在三楼离开电梯。途中不加载新场景，机器人位置也不发生跳变。

```sh
eosworld run examples/street/visit.py
```

```text
On the third floor, 7.14 m above the street, after 175 simulated seconds
```

街角所用积木列于 [`scene.json`](../../examples/street/scene.json)，修改该文件即可得到新的街道场景。办公楼的贴图在首次运行时下载。

| 路段 | 机器人需处理的情况 |
| --- | --- |
| 路口 | 车辆与行人信号灯，设有请求按钮 |
| 路缘和台阶 | 轮式机器人需使用坡道，机器狗可直接登上台阶 |
| 入口 | 可感应机器人的自动玻璃门 |
| 大堂 | 家具、绿植与前台 |
| 电梯或楼梯 | 需用手指按下的电梯按钮，或台阶高度不超过 17 cm 的楼梯 |
| 三楼 | 走廊、会议室与办公室 |

### 机器狗走楼梯 {#the-robot-dog-takes-the-stairs}

<Plate clip="stairs" alt="Go2 在办公楼内爬楼梯" caption="宇树 Go2 位于同一办公楼的楼梯间" />

[宇树 Go2](robots.md#unitree-go2) 从同一条街出发，登上入口台阶，穿过自动门，经楼梯上至二楼，随后返回。

```sh
eosworld run examples/street/go2_stairs.py
```

加装机械臂后，Go2 还可以[开门、取包裹并乘坐电梯](robots.md#with-an-arm)。

### 卫星定位 {#satellite-positioning}

在室外，机器人具备支持 RTK 的卫星定位。靠近建筑时定位精度下降，到达门口后定位终止，系统须改用其他方式确定位置。[户外定位](positioning.md)提供了一次行驶的记录，并说明在自建场景中启用该功能的方法。

## 图书馆 {#library}

<Plate photo="library" alt="街边的两层红砖图书馆，入口处有台阶和坡道，TIAGo 位于门前" caption="从街道一侧观察的图书馆" />

该建筑共两层，设有十二个房间、两个入口、一部电梯和一段楼梯。整栋建筑由 [`scene.json`](../../examples/town_library/scene.json) 中的房间和门的列表生成，未编写任何代码。在[任务](../../examples/town_library/kids_room.bddl)中，TIAGo 从街道出发，经坡道进入，穿过大堂，乘电梯到达楼上的儿童室。

<Plate clip="library" alt="去除屋顶的图书馆：TIAGo 驶上坡道，穿过玻璃门和大堂，到达电梯" caption="前半段路程，8.5 倍速。画面中隐藏了屋顶" />

```sh
eosworld try examples/town_library/scene.json \
  examples/town_library/kids_room.bddl \
  examples/town_library/visit.py --output out/library
```

此类建筑的描述方法见[按层描述建筑](author.md#a-building)。

## 公寓 {#apartment}

<Plate clip="room" alt="Panda 在客厅的桌面上移动方块" caption="客厅" />

宽 1.53 m 的走廊连接客厅与书房。书房门宽 1.18 m，且位置错开，因此移动机器人须在走廊内转向。

<div class="catalog pair">

<Plate photo="apartment-hall" alt="沿走廊方向观察，可见两个门口" caption="走廊" />

<Plate photo="apartment-study" alt="书房内的书桌、显示器和书架" caption="书房" />

</div>

## 露台 {#patio}

<Plate clip="patio" alt="Panda 在露台的工作台上移动杯子" caption="带工作台的露台" />

花盆、立柱和家具为实体。树叶和遮阳伞出现在相机图像和深度图中，但机器人可穿过。地面水平，各处摩擦条件相同。

## 室内外连通 {#indoors-to-outdoors}

<Plate clip="leave" alt="TIAGo 以夹爪持方块穿过敞开的门口" caption="从餐厅到露台" />

餐厅经一个宽 1.80 m、高 2.26 m 的门口通向露台，无台阶。在[搬运任务](../../tasks/scenes/deliver_block.bddl)中，TIAGo 将黄色方块送至室外的桌子上，随后返回室内。

<div class="catalog pair">

<Plate photo="connected-garden" alt="从花园一侧观察的外墙、门口和木桌" caption="从花园一侧观察" />

<figure class="plate">
<Movie name="crossing" picture="connected-delivery" label="TIAGo 持方块穿过门口，将其放置在室外的桌子上，随后返回" />
<figcaption>脚本控制的搬运过程，播放速度略快于实时</figcaption>
</figure>

</div>

::: details 搬运的判定条件
1. 底盘和被夹持的方块均穿过门口，到达放置区域。
2. 夹爪松开时，方块直立于桌面上方，距桌面不超过 30 mm。
3. 夹爪上移至少 70 mm，且不再接触方块。
4. 在最后 200 ms 内，机器人已返回室内，方块静止于桌面。

测试还检查错误操作是否被判为失败，包括搬运红色方块、停留在室外、将方块掉落在铺装地面上，以及松手位置过高。
:::

## 建模厨房 {#modeled-kitchen}

<Plate photo="modeled" alt="TIAGo 位于厨房中岛旁，厨房设有绿色橱柜和一扇敞开的窗" caption="厨房与中岛旁的 TIAGo" />

为本项目专门制作的厨房，尺寸为 5.6 × 5.9 m。冰箱、冷冻柜、烤箱、微波炉、抽屉和橱柜均可打开，窗外为花园。全部关节及其行程见[建模厨房](modeled-kitchen.md)。

## 贴图厨房 {#textured-kitchen}

<Plate photo="textured" alt="Panda 位于铺设木地板的厨房中，旁边有冰箱和灶具" caption="配有 RoboCasa 电器的厨房" />

电器、杯子、瓶子和碗改编自 RoboCasa 和 Objaverse。尺寸、名称和署名信息见[物体列表](kitchen-assets.md)。

## 精简厨房 {#compact-kitchen}

<Plate photo="compact" alt="Panda 身后设有橱柜、水槽和抽屉" caption="精简厨房" />

[第一个测试](first-episode.md)使用该厨房。厨房内有一个橱柜、两个抽屉、一台冰箱、一个水槽和一条布毛巾，所需下载量最小。关节列表见[精简厨房](kitchen.md)。

## 桌面 {#tabletop}

<Plate photo="tabletop" alt="Panda 旁有一张矮桌，桌上放有两个方块和三个容器" caption="仅含一张桌子" />

适用于通过 [Python API](motion.md) 进行的抓取测试。

## 构建自定义房间 {#build-your-own-room}

场景也可以是一个简短的 JSON 文件，其中描述[一个房间](author.md#the-scene)或[多层建筑](author.md#a-building)，以及其中的积木。

## 在自定义测试中使用场景 {#use-a-scene-in-your-own-test}

在测试文件中设置 `"scene": "apartment"` 或 `"kitchen": "modeled"`。在 Python 中，将相同名称传给 `Simulation`。

```python
from embodiedosworld.camera import Camera
from embodiedosworld.simulation import Simulation

with Simulation("tiago", scene="apartment") as sim:
    sim.step(250)
    image = Camera(sim, "observer").render()
```

三个较大的场景各设有一次脚本控制的参考运行，以及若干必须失败的运行。以下命令检查全部运行：

```sh
eosworld run -m embodiedosworld.downloads.fetch_assets
eosworld run -m scripts.check_scenes --output out/scene-tasks
```

## 素材与许可证 {#assets-and-licenses}

公寓、露台和室内外连通场景使用 [Poly Haven](https://polyhaven.com/license) 的模型、扫描数据和贴图，按 CC0 发布。各厨房的来源在其各自页面中说明：[建模厨房](modeled-kitchen.md)、[贴图厨房](kitchen-assets.md#attribution-and-modifications)和[精简厨房](kitchen.md#attribution-and-modifications)。

| 用途 | 来源 |
| --- | --- |
| 座椅与靠垫 | [Sofa 02](https://polyhaven.com/a/sofa_02)、[Throw Pillows 01](https://polyhaven.com/a/throw_pillows_01)、[Modern Arm Chair 01](https://polyhaven.com/a/modern_arm_chair_01)、[Dining Chair 02](https://polyhaven.com/a/dining_chair_02)、[Painted Wooden Bench](https://polyhaven.com/a/painted_wooden_bench) |
| 桌子与收纳 | [Dining Table](https://polyhaven.com/a/dining_table)、[Modern Coffee Table 01](https://polyhaven.com/a/modern_coffee_table_01)、[Wooden Bookshelf Worn](https://polyhaven.com/a/wooden_bookshelf_worn)、[Outdoor Table Chair Set 01](https://polyhaven.com/a/outdoor_table_chair_set_01) |
| 绿植 | [Potted Plant 01](https://polyhaven.com/a/potted_plant_01)、[Potted Plant 02](https://polyhaven.com/a/potted_plant_02)、[Planter Box 01](https://polyhaven.com/a/planter_box_01) |
| 托板上的食物扫描模型 | [Croissant](https://polyhaven.com/a/croissant)、[Lemon](https://polyhaven.com/a/lemon)、[Food Apple 01](https://polyhaven.com/a/food_apple_01) |
| 墙面与屋顶 | [White Plaster 02](https://polyhaven.com/a/white_plaster_02)、[Grey Plaster 02](https://polyhaven.com/a/grey_plaster_02)、[Clay Roof Tiles 02](https://polyhaven.com/a/clay_roof_tiles_02) |
| 木材与铺装 | [Wood Floor](https://polyhaven.com/a/wood_floor)、[Herringbone Parquet](https://polyhaven.com/a/herringbone_parquet)、[Floor Tiles 06](https://polyhaven.com/a/floor_tiles_06)、[Precast Stone Paving](https://polyhaven.com/a/precast_stone_paving)、[Wood Table 001](https://polyhaven.com/a/wood_table_001) |
| 草坪与土壤 | [Grass Ground](https://polyhaven.com/a/grass_ground)、[Farm Soil](https://polyhaven.com/a/farm_soil) |
| 日光 HDR 与备用影棚 HDR | [Rooitou Park](https://polyhaven.com/a/rooitou_park)、[Brown Photostudio 02](https://polyhaven.com/a/brown_photostudio_02) |

本项目的[导出文件](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2)对网格进行了简化，并调整了贴图尺寸。建筑结构、碰撞体和任务几何属于本项目，使用 [Apache-2.0](../../LICENSE) 许可。机器人模型保留[各自的许可证](robots.md#model-licenses)。

场景光照、太阳时钟、运行时修改和预览命令见[昼夜光照](author.md#day-and-night)。
