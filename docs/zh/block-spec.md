# 积木规范

这是格式的第 1 版，`block.v1`。带例子的说明见[用积木搭建](blocks.md)。标有 ✓ 的规则由检查程序强制执行。

## 三个层次 {#three-layers}

| 层次 | 文件 | 写明什么 |
| --- | --- | --- |
| 积木 | `block.json` 和 `block.py` | 一个东西是什么、长什么样、能做什么 |
| 场景 | `scene.json` | 哪些积木放在哪里 |
| 任务 | `task.bddl` | 结束时什么必须成立 |

每一层只引用表中的上一层。积木不知道场景，场景不知道任务。

## 文件夹 {#the-folder}

```text
vending_machine/
    block.json    the sheet
    block.py      the shape and the logic
```

- 文件夹名就是积木名：小写，单词之间用 `_` 连接，用单数名词，不带品牌。
- 制作期间，模型和贴图可以放在 `block.py` 旁边，见[使用自己的模型和贴图](models.md)。
- 分享之前，超过 1 MB 的文件要[放到别处](#assets)，并在 `block.json` 里登记。本仓库里的积木只放文本。✓

## block.json {#block-json}

| 键 | 必填 | 值 |
| --- | :---: | --- |
| `schema` | ✓ | `"block.v1"` |
| `description` | ✓ | 用一行文字说明它是什么、能做什么 |
| `author` | ✓ | 你，或你的项目 |
| `license` | ✓ | 代码许可证的 [SPDX 名称](https://spdx.org/licenses/) |
| `parts` | | 场景可以起名的门、抽屉和搁板，写成 `{"drawer": "the upper drawer"}`。写了别的名字会报错 ✓ |
| `properties` | | 外界可以读取的状态，写成 `{"name": {"enum": [...]}}` 或 `{"name": {"type": "integer"}}` |
| `actions` | | 按钮，写成 `{"name": {"description", "result", "within"}}` |
| `files` | | 素材，见下文 |

出现不认识的键会报错，这样可以发现拼写错误。✓

## block.py {#block-py}

一个继承自 `Block` 的类，成员的含义对所有积木都一样：

| 成员 | 含义 |
| --- | --- |
| `size` | 宽、深、高，单位是米。搭出来的积木必须与它相符，误差不超过 5 cm ✓ |
| 你自己定义的小写属性 | 场景可以设置的选项，这里写默认值 |
| `build(self, a)` | 生成各个部件，只运行一次 |
| `step(self)` | 逻辑，在仿真时间里每毫秒运行一次 |
| `places()` | 场景可以在上面或里面放东西的表面和房间。名叫 `top` 的表面也可以直接用积木的名字 |
| `loose` | 能拿起来、会被碰倒的东西设为 `True`，例如杯子 |
| `flat` | 上面可以压别的东西时设为 `True`，例如地毯 |
| `main` | 任务提到这个积木时指的是哪个部件，例如冰箱的箱体 |
| `clearance` | 活动部件之间不会互相摩擦时设为 `True`，这样它们也会推开挡路的东西 |
| `origin` | 如果积木的位置不以地面为准，在这里写出那个点 |
| `state` | 一个 `dict`，包含说明表里的各项属性 ✓ |

它可以导入 `embodiedosworld`、`mujoco`、`numpy` 和 Python 标准库，不得连接网络、启动程序或写文件。

## 约定 {#conventions}

- 单位是米、千克和秒。`turn` 用度，转动的关节和电机用弧度。细节见[坐标系和单位](coordinates.md)。
- 原点在地面上，位于积木正中。`+z` 朝上，正面朝向 `-y`。
- 机器人能碰到的部分是实心的，装饰部分没有接触。
- 按钮用 4 N 的力可以按下，宽度至少 12 mm。按钮名就是动作名。
- 任何东西都不能靠直接设置位置来移动。真实世界里用手开的东西，就由机器人的手来拉，例如抽屉和冰箱门。只有真的会自己动的东西才用电机，并设最高速度和最大力。
- 积木每次的行为都相同。随机选择要使用种子，并把种子作为选项。

## 素材 {#assets}

**git 里放文本。素材放在能长期公开访问的地址，登记时写明校验和与许可证。**

```json
"files": [
  {"path": "snack.glb",
   "url": "https://github.com/someone/their-blocks/releases/download/v1.0/snack.glb",
   "sha256": "9c58254c099b2d211478f50a427fcdde622af24249ff2e94da41fb836f8c857f",
   "license": "CC-BY-4.0", "author": "Someone"}
]
```

`path` 是 `block.py` 里使用的名称：`self.files["snack.glb"]`，与文件夹里的文件用法相同。场景第一次用到这个文件时才下载，核对后保存在本机。校验和不符的文件会被拒绝。✓

### 放在哪里 {#where-to-put-them}

| 位置 | 适合 | 登记的地址 |
| --- | --- | --- |
| [Poly Haven](https://polyhaven.com) 这样的公共素材库 | 已经有的材质和扫描模型 | 素材库自己的文件地址 |
| 你自己的 GitHub 仓库的 release | 你做的模型，每个不超过 2 GB | `https://github.com/<you>/<repository>/releases/download/<tag>/<file>` |
| Hugging Face 数据集 | 大量文件 | `https://huggingface.co/datasets/<you>/<name>/resolve/<commit>/<file>` |

在 Hugging Face 上要写 commit，不要写 `main`，因为 `main` 会变。会过期或需要登录的链接不能用，例如 Google Drive、Dropbox 和 Discord。

**地址一旦使用就不再改变。** 不要替换积木已经登记的地址上的文件。把新文件另外上传，再修改 `url` 和 `sha256`。

积木被本仓库接受后，维护者还会把它的每个文件按校验和存进本项目的 [`assets` release](https://github.com/enkerewpo/EmbodiedOSWorld/releases/tag/assets)。原来的地址失效时，就使用这份副本。

### 对素材的要求 {#what-they-look-like}

- 模型使用 glTF 2.0，可以是 `.glb`，也可以是 `.gltf` 加贴图。其他格式要先转换。
- 贴图使用 JPEG，需要透明时使用 PNG。大多数东西用 1024 像素就够了，最大 2048。
- 一个积木尽量少于 50 000 个三角面、小于 20 MB，树或汽车可以到 150 000 个三角面。扫描模型上传前要先减面。

### 许可证 {#licenses}

`license` 填 [SPDX 名称](https://spdx.org/licenses/)。本仓库的积木接受 `CC0-1.0`、`CC-BY-4.0`、`Apache-2.0`、`MIT` 和 `BSD-3-Clause`。✓ 禁止商用或禁止修改的素材，可以用在你自己仓库的积木里，不能用在这里。许可证要求署名时，要写明作者。不要照搬商标，也不要照搬真实产品的原样设计。

## 版本 {#versions}

- 本仓库里的积木随 EmbodiedOSWorld 一起更新。
- 你仓库里的积木按标签或 commit 安装，例如 `…/vending_machine@v1.0`。每次改动都要使用新标签。
- 可以随时增加选项、属性或动作。重命名或删除会破坏别人的场景，需要换一个积木名，或者在 PR 里写明。
