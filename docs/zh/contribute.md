# 参与贡献

EmbodiedOSWorld 是一个随使用者增加而不断扩充的积木库。项目仅维护精简的基础部分，即事物的描述方式、检查方式和评分方式。街道、商店、机器、机器人和测试均由社区共同贡献。

贡献者无需精通 3D 美术或仿真。编程智能体可以依据描述编写积木，检查程序则判断其是否可用。

## 可提供的贡献 {#what-you-can-bring}

| 可投入的时间或资源 | 贡献内容 | 提交位置 |
| --- | --- | --- |
| 十分钟 | 一份问题报告，或可供他人使用的免费模型、材质 | [issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues/new/choose) |
| 一个晚上 | 一个积木：一种设备、一件家具或一间商店 | 提交 PR，或放入自己的仓库 |
| 一个周末 | 一个带任务的场所，或现有积木的改进版本 | 提交 PR |
| 一个待测系统 | 一次试验及其记录，或一个适配器 | 提交 PR |
| 一台机器人 | 其模型和控制器 | 先创建 issue，以便共同规划 |

如不确定做什么，[路线图](roadmap.md#help-wanted)列出了目前缺少的内容，并为每项给出第一步。

## 从构思到入库 {#from-an-idea-to-the-library}

1. **由智能体编写，或手工编写。** 在编程智能体中可输入：“阅读 AGENTS.md。制作一扇旋转门，有人触碰时停止转动。”手工编写时，复制 [`examples/blocks/wall_lamp`](../../examples/blocks/wall_lamp)，或[从 3D 模型开始](models.md)。
2. **检查。** 检查程序会按下按钮，并将结果与声明对照。输出中必须包含 `"ok": true`。

   ```sh
   eosworld block revolving_door --output out/revolving_door
   ```

3. **查看图片。** 检查程序保存三张图片。如果外观有误，所有人看到的都是同样的结果。
4. **将大文件存放在可长期访问的位置**，并登记在清单中，见下文。
5. **提交 PR**，并附上图片。其余所需信息由模板列出。

维护者运行相同的检查，查看图片并阅读代码。作者以署名形式保留在 `block.json` 中。

## 两种分享方式 {#two-ways-to-share}

| | 收入本仓库的积木库 | 放在自己的仓库 |
| --- | --- | --- |
| 适用于 | 众多用户都需要的内容：门、电梯、桌子 | 成套积木、专用机器、大型模型 |
| 他人的使用方式 | 在场景中写入其名称 | `eosworld add github.com/you/blocks/kiosk@v1.0` |
| 决定方式 | 与审阅者共同决定 | 全部由作者决定，包括许可证 |
| 查找位置 | [积木表](blocks.md#the-blocks-that-come-with-it) | 提交仅增加一行的 PR 后，列入[社区积木](blocks.md#community) |

两种方式遵循同一份[规范](block-spec.md)，因此积木可在二者之间迁移。

## 大文件的存放 {#where-large-files-go}

**文本放入 git，模型、贴图和声音不放入。** 否则每次克隆的体积将达到数 GB。

| 规则 | 说明 |
| --- | --- |
| 存放位置 | GitHub 仓库的 release、Hugging Face，或直接使用 [Poly Haven](https://polyhaven.com) 已有的素材 |
| 登记方式 | 在 `block.json` 中列出地址、SHA-256 校验和、许可证和作者 |
| 禁止事项 | 替换已在使用的地址上的文件。应在旁边上传新文件 |
| 许可证 | 本仓库中的积木使用 `CC0-1.0`、`CC-BY-4.0`、`Apache-2.0`、`MIT` 或 `BSD-3-Clause` |

合并之后，项目按校验和为每个文件保存一份副本，因此即使原地址失效，积木仍可使用。详见[规范](block-spec.md#assets)。

## 代码导览 {#find-your-way-around-the-code}

[代码和接口](code.md)说明每个文件夹和文件的用途，以及运行时的处理过程。`uv run pytest` 运行测试，`uvx ruff check` 必须通过。

## 审阅标准 {#what-a-reviewer-looks-for}

- **可用。** 检查通过，每个按钮的效果均与说明表一致。
- **行为接近真实设备。** 部件由电机和力驱动，不会瞬间跳变。
- **运行安全。** 不访问网络，不写入文件，不启动其他程序。
- **可自由分享。** 许可证允许分享，且未照搬品牌或受保护的设计。
- **精简。** 三角面少，图片小，代码短。

外观可在日后改进。外形朴素但可用的积木同样受欢迎。

## 协作方式 {#how-we-build-this-together}

- **积木设有负责人。** 他人需要修改某个积木时，须先征询添加该积木的人。
- **格式变更公开进行。** 修改 `block.v1` 或 `scene.v1`，须先创建附有示例的 issue。已有场景须继续可用，否则提升版本号。
- **优质贡献可获得决策权。** 有数次贡献被接受后，贡献者可在自己负责的领域审阅和合并。
- **结果须有依据。** 关于某个系统或某项速度的结论，须附上可证明它的记录或命令。
- **智能体可以编写，由人负责。** 提交之前，应先阅读智能体编写的内容。

如有问题，欢迎在 [issue](https://github.com/enkerewpo/EmbodiedOSWorld/issues) 中提出，中文和英文均可。

## 修改仿真器本身 {#change-the-simulator-itself}

以最少的代码解决问题。运行 `uv run pytest`，并在 PR 中说明运行了哪些内容。提交信息遵循 [Conventional Commits](https://www.conventionalcommits.org/)，例如 `feat: add a revolving door`。

PR 会自动检查：构建积木并按下按钮，在 Windows、macOS 和 Linux 上运行第一次测试。
