# 怎样贡献

EmbodiedOSWorld 是一个积木库，用的人越多，里面的东西就越多。我们只维护很小的基础部分：怎样描述一个东西、怎样检查、怎样评分。街道、商店、机器、机器人和测试由大家一起来做。

你不需要是 3D 美术师，也不需要精通仿真。编程智能体可以按你的描述写出积木，检查程序会告诉你它能不能用。

## 你可以带来什么 {#what-you-can-bring}

| 如果你有 | 可以带来 | 交到哪里 |
| --- | --- | --- |
| 十分钟 | 一份问题报告，或者别人也用得上的免费模型、材质 | [一个 issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues/new/choose) |
| 一个晚上 | 一个积木：一种设备、一件家具、一间商店 | 提交 PR，或放在你自己的仓库 |
| 一个周末 | 一个带任务的地方，或者把已有的积木做得更好 | 提交 PR |
| 一个想测试的系统 | 一次测试及其记录，或者一个适配器 | 提交 PR |
| 一台机器人 | 它的模型和控制器 | 先开一个 issue，一起商量怎么做 |

不知道做什么？[路线图](roadmap.md#help-wanted)列出了还缺的东西，每一项都写了第一步怎么走。

## 从想法到入库 {#from-an-idea-to-the-library}

1. **让智能体写，或者自己写。** 在编程智能体里可以这样说：“阅读 AGENTS.md，做一扇旋转门，有人碰到时就停下。”自己动手就复制 [`examples/blocks/wall_lamp`](../../examples/blocks/wall_lamp)。
2. **检查。** 检查程序会按下按钮，把结果与说明对照。输出里必须有 `"ok": true`。

   ```sh
   uv run python -m embodiedosworld.author \
     block revolving_door --output out/revolving_door
   ```

3. **自己看一遍。** 检查程序会保存三张图片。你觉得不对，别人也会觉得不对。
4. **把大文件放到能长期访问的地方**，并登记到清单里。做法见下文。
5. **提交 PR**，附上图片。其余要填的内容，模板里都有。

维护者会运行同样的检查，查看图片，并阅读代码。你始终是这个积木的作者，名字写在 `block.json` 里。

## 两种分享方式 {#two-ways-to-share}

| | 放进这里的积木库 | 放在你自己的仓库 |
| --- | --- | --- |
| 适合 | 很多人都需要的东西：门、电梯、桌子 | 成套的积木、专用机器、大模型文件 |
| 别人怎样使用 | 在场景里写上它的名字 | `author add github.com/you/blocks/kiosk@v1.0` |
| 由谁决定 | 你和审阅者一起 | 全部由你决定，包括许可证 |
| 别人在哪里找到 | [积木表](blocks.md#the-blocks-that-come-with-it) | 提交一个只加一行的 PR，就会列入[社区的积木](blocks.md#community) |

两种方式遵循同一份[规范](block-spec.md)，所以积木可以从一边移到另一边。

## 大文件放在哪里 {#where-large-files-go}

**文本放进 git，模型、贴图和声音不放。** 否则每次克隆都要下载好几 GB。

| 规则 | 说明 |
| --- | --- |
| 放在哪里 | 你的 GitHub 仓库的 release、Hugging Face，或者直接使用 [Poly Haven](https://polyhaven.com) 已有的素材 |
| 怎样登记 | 写进 `block.json`，包括地址、SHA-256 校验和、许可证和作者 |
| 不要做 | 不要替换正在使用的地址上的文件。新文件另外上传，与旧文件并存 |
| 许可证 | 本仓库里的积木可以使用 `CC0-1.0`、`CC-BY-4.0`、`Apache-2.0`、`MIT` 或 `BSD-3-Clause` |

合并之后，我们会按校验和为每个文件保存一份副本。原来的地址失效了，你的积木也还能用。细节见[规范](block-spec.md#assets)。

## 代码在哪里 {#find-your-way-around-the-code}

| 目录 | 内容 |
| --- | --- |
| [`src/embodiedosworld`](../../src/embodiedosworld) | 供你导入的模块：`robot.py`、`sdk.py`、`camera.py`、`predicates.py`，以及命令 `server`、`cli` |
| [`blocks/library`](../../src/embodiedosworld/blocks/library) | 全部积木，每个一个文件夹，分为建筑、街道、家具、物品、设备和工业 |
| [`blocks`](../../src/embodiedosworld/blocks) | 积木由什么组成、怎样运转。[积木的原理](inside-a-block.md#where-this-is-in-the-code)逐个介绍这些文件 |
| [`author`](../../src/embodiedosworld/author) | 检查场景和积木、试跑解法、生成测试文件的命令 |
| [`scenes`](../../src/embodiedosworld/scenes) | 场景文件、房间、材质，以及 MuJoCo 运行的模型 |
| [`robots`](../../src/embodiedosworld/robots) | 机器人参数、夹爪、会走路的机器狗 |
| [`rendering`](../../src/embodiedosworld/rendering) | 画面、烘焙光照和导出 |
| [`episodes`](../../src/embodiedosworld/episodes) | 一次计分的测试：设备、指令、故障、录制和判定 |
| [`agents`](../../agents) | 在容器里测试编程智能体 |
| [`scripts`](../../scripts) | 下载、测量、录制和标准解法。软件包不会反过来导入这里的代码 |
| [`tests`](../../tests) | 用 `uv run pytest` 运行 |

`uvx ruff check` 必须通过。

## 审阅者看什么 {#what-a-reviewer-looks-for}

- **能用。** 检查通过，每个按钮的效果都与说明表一致。
- **像真的一样工作。** 部件由电机和力带动，不会瞬间跳位。
- **运行安全。** 不访问网络，不写文件，不启动其他程序。
- **可以自由分享。** 许可证允许分享，没有照搬品牌或受保护的设计。
- **小巧。** 三角面少，图片小，代码短。

外观可以以后再改进。样子朴素但能用的积木，我们也欢迎。

## 我们怎样一起建设 {#how-we-build-this-together}

- **每个积木都有负责人。** 谁添加了积木，别人想修改时就先问谁。
- **格式的变更公开讨论。** 修改 `block.v1` 或 `scene.v1`，要先开一个带示例的 issue。已有的场景要继续能用，否则就提升版本号。
- **贡献得好，就有发言权。** 有几次贡献被接受之后，你可以在自己熟悉的部分审阅和合并。
- **结果要有依据。** 关于某个系统或某项速度的说法，要附上能证明它的记录或命令。
- **可以让智能体写，但由人负责。** 提交之前，先读一遍智能体写的内容。

有问题欢迎开 [issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues)，中文、英文都可以。

## 修改仿真器本身 {#change-the-simulator-itself}

用最少的代码解决问题。运行 `uv run pytest`，并在 PR 里写明你运行了什么。提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)，例如 `feat: add a revolving door`。

PR 会自动接受检查：构建积木并按下按钮，再在 Linux 和 macOS 上运行第一次测试。
