# 积木规范

本页为格式的第 1 版，即 `block.v1`。含示例的说明见[使用积木构建](blocks.md)。标有 ✓ 的规则由检查程序强制执行。

## 三个层次 {#three-layers}

| 层次 | 文件 | 描述内容 |
| --- | --- | --- |
| 积木 | `block.json` 和 `block.py` | 单个物体的构成、外观和功能 |
| 场景 | `scene.json` | 各积木的放置位置 |
| 任务 | `task.bddl` | 结束时必须成立的条件 |

每一层仅引用表中位于其上的一层。积木不涉及场景，场景不涉及任务。

## 文件夹 {#the-folder}

```text
vending_machine/
    block.json    the sheet
    block.py      the shape and the logic
```

- 文件夹名即积木名：小写，单词以 `_` 连接，使用单数名词，不含品牌名称。
- 制作期间，模型和贴图可放在 `block.py` 旁边，方法见[使用自定义模型](models.md)。
- 共享积木之前，超过 1 MB 的文件须[移至其他位置](#assets)，并在 `block.json` 中登记。本仓库中的积木仅包含文本。✓

## block.json {#block-json}

| 键 | 必填 | 值 |
| --- | :---: | --- |
| `schema` | ✓ | `"block.v1"` |
| `description` | ✓ | 一行文字，说明积木是什么、能做什么 |
| `author` | ✓ | 作者本人或其项目 |
| `license` | ✓ | 代码许可证的 [SPDX 名称](https://spdx.org/licenses/) |
| `parts` | | 场景可引用的门、抽屉和搁板，写作 `{"drawer": "the upper drawer"}`。使用其他名称将被拒绝 ✓ |
| `properties` | | 可供外部读取的状态，写作 `{"name": {"enum": [...]}}` 或 `{"name": {"type": "integer"}}` |
| `actions` | | 按钮，写作 `{"name": {"description", "result", "within"}}` |
| `files` | | 素材，见下文 |

未知的键将被拒绝，以便发现拼写错误。✓

## block.py {#block-py}

一个继承自 `Block` 的类，其成员的含义对所有积木相同：

| 成员 | 含义 |
| --- | --- |
| `size` | 宽、深、高，单位为米。构建出的积木须与之相符，误差不超过 5 cm ✓ |
| 自定义的小写属性 | 场景可设置的选项，此处给出默认值 |
| `build(self, a)` | 生成各部件，仅运行一次 |
| `step(self)` | 逻辑部分，在每 1 ms 仿真时间运行一次 |
| `places()` | 场景可放置物体的表面和房间。名为 `top` 的表面也可使用积木的名称引用 |
| `loose` | 可被拿起、可被碰倒的物体设为 `True`，例如杯子 |
| `flat` | 其上可放置其他物体时设为 `True`，例如地毯 |
| `main` | 任务提及该积木时所指的部件，例如冰箱的箱体 |
| `clearance` | 活动部件之间互不摩擦时设为 `True`，此时它们也会推开挡路的物体 |
| `origin` | 积木位置的基准点，不在地面时在此指定 |
| `state` | 一个 `dict`，包含说明表中的各项属性 ✓ |

该类可导入 `embodiedosworld`、`mujoco`、`numpy` 和 Python 标准库，不得建立网络连接、启动程序或写入文件。

## 约定 {#conventions}

- 单位为米、千克和秒。`turn` 使用度，转动的关节和电机使用弧度。详见[坐标系与单位](coordinates.md)。
- 原点位于地面上积木的正中。`+z` 朝上，正面朝向 `-y`。
- 机器人可接触的部分为实体，装饰部分无接触。
- 按钮在 4 N 的力作用下被按下，宽度至少 12 mm。按钮名即动作名。
- 任何部件均不通过直接设置位置来移动。现实中由手打开的部件，例如抽屉和冰箱门，须由机器人的手拉开。只有现实中可自行运动的部件才使用电机，并设定最高速度和最大力。
- 积木每次的行为相同。随机选择使用种子，种子作为选项提供。

## 素材 {#assets}

**git 仓库中仅存放文本。素材存放在可长期公开访问的地址，登记时写明校验和与许可证。**

```json
"files": [
  {"path": "snack.glb",
   "url": "https://github.com/someone/their-blocks/releases/download/v1.0/snack.glb",
   "sha256": "9c58254c099b2d211478f50a427fcdde622af24249ff2e94da41fb836f8c857f",
   "license": "CC-BY-4.0", "author": "Someone"}
]
```

`path` 是 `block.py` 中使用的名称，即 `self.files["snack.glb"]`，其用法与文件夹中的文件相同。文件在场景首次用到时下载，校验后保存在本机。校验和不一致的文件将被拒绝。✓

### 存放位置 {#where-to-put-them}

| 位置 | 适用于 | 登记的地址 |
| --- | --- | --- |
| [Poly Haven](https://polyhaven.com) 等公共素材库 | 已有的材质和扫描模型 | 素材库自身的文件地址 |
| 作者自己的 GitHub 仓库的 release | 作者自制的模型，每个不超过 2 GB | `https://github.com/<you>/<repository>/releases/download/<tag>/<file>` |
| Hugging Face 数据集 | 大型素材集 | `https://huggingface.co/datasets/<you>/<name>/resolve/<commit>/<file>` |

在 Hugging Face 上应写 commit 而非 `main`，因为 `main` 会变化。会过期或需要账号登录的链接不可用，例如 Google Drive、Dropbox 和 Discord。

**地址一经使用，其内容不得改变。** 不得替换积木已登记地址上的文件。应另行上传新文件，再修改 `url` 和 `sha256`。

积木被本仓库接受后，维护者还会将其每个文件以 `<积木名>-<文件名>` 命名，存入本项目的 [`assets-v2` release](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets-v2)。原地址失效时，使用该副本。

### 素材要求 {#what-they-look-like}

- 模型采用 glTF 2.0，格式为 `.glb`，或 `.gltf` 加贴图。其他格式须先转换。
- 贴图采用 JPEG，需要透明时采用 PNG。多数情况下 1024 像素已足够，最大为 2048 像素。
- 一个积木的三角面数应少于 50 000，大小应小于 20 MB；树或汽车的三角面数可达 150 000。扫描模型须在上传前减面。

### 许可证 {#licenses}

`license` 填写 [SPDX 名称](https://spdx.org/licenses/)。本仓库中的积木接受 `CC0-1.0`、`CC-BY-4.0`、`Apache-2.0`、`MIT` 和 `BSD-3-Clause`。✓ 禁止商用或禁止修改的素材可用于作者自有仓库中的积木，不可用于本仓库。许可证要求署名时，须写明作者姓名。不得复制徽标，也不得照搬真实产品的原样设计。

## 版本 {#versions}

- 本仓库中的积木随 EmbodiedOSWorld 一同更新。
- 作者自有仓库中的积木按标签或 commit 安装，例如 `…/vending_machine@v1.0`。每次变更均使用新标签。
- 增加选项、属性或动作可随时进行。重命名或删除选项、属性或动作会破坏其他用户的场景，须更换积木名称，或在 PR 中注明。
