# 安装

EmbodiedOSWorld 支持 Windows、macOS 和 Ubuntu，无需 GPU 或 AI 服务账号。仅需安装一次，之后可在任意目录下使用 `eosworld` 命令。安装约需数分钟，占用约 400 MB。

## 1. 安装 uv {#_1-install-the-tools}

**Windows** 须在 PowerShell 中安装 [uv](https://docs.astral.sh/uv/)，由 uv 安装 Python 和所需的软件包。安装完成后，打开新的 PowerShell 窗口。

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

在 **macOS** 和 **Ubuntu** 上，按以下方式安装 uv：

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

**Ubuntu** 还需安装 OSMesa，用于在无显示器时绘制图像：

```sh
sudo apt-get update
sudo apt-get install -y libosmesa6
```

## 2. 安装 EmbodiedOSWorld {#_2-run-the-first-episode}

```sh
uv tool install https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
eosworld quickstart
```

第二条命令运行第一个测试。首次运行时下载 Panda 机械臂和厨房贴图，核对其 SHA-256 校验和，然后开始测试。出现 `PASSED` 即表示安装成功。[下一页](first-episode.md)说明刚才运行的内容。

此后可在任意目录下运行 `eosworld`，结果保存在该目录的 `out` 中。`eosworld --help` 列出全部命令。示例已随软件一并安装，因此命令中的 `examples/street/scene.json` 等路径在任意目录下均有效。

如需更新，附加 `--reinstall` 重新安装：

```sh
uv tool install --reinstall https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
```

自行编写的 Python 程序用 `eosworld run my_program.py` 运行，其中已包含 EmbodiedOSWorld 的库，无需其他配置。文档中的 `export NAME=value` 在 PowerShell 中写作 `$env:NAME = "value"`。

## 3. 抓取测试与更精细的厨房 {#more-examples}

其他机器人、模型和贴图在首次使用时自动下载。如需立即下载全部机器人和精简厨房，运行以下命令：

```sh
eosworld run -m embodiedosworld.downloads.fetch_assets
eosworld run -m embodiedosworld.downloads.fetch_kitchen
```

运行抓取测试。在 Ubuntu 上须先运行 `export MUJOCO_GL=osmesa`。

```sh
export EOW_RENDERER=classic
eosworld run scripts/demo.py --robot panda
```

脚本在 `out/panda/` 中保存四张图片，并打印杯子被提起的高度。

贴图厨房和建模厨房需要下载更多文件：

```sh
eosworld run -m embodiedosworld.downloads.fetch_kitchen --real
eosworld run -m embodiedosworld.downloads.fetch_render
```

通过让 TIAGo 拿起一个马克杯，检查这两个厨房是否可用：

```sh
eosworld run scripts/showcase.py --robot tiago --task pick \
  --output out/tiago-pick
```

打开 `out/tiago-pick/observer.mp4` 可观看过程。

## 4. 实时观察 {#watch-it-live}

<Plate photo="window-drive" alt="操控窗口：街道上的 TIAGo、腕部相机画面、按键说明、速度曲线和指令" caption="在搭载 M3 芯片的 Mac 上操控街道中的机器人" />

以下命令启动街角场景，并可[用键盘操控机器人](data.md#drive-the-robot-yourself)。窗口中显示按键说明。

```sh
eosworld drive
```

GPU 自动启用，在 macOS 以及支持 Vulkan 的 Linux 上均如此。首张画面出现前需构建街道，最长约一分钟。各场景的运行速度数据见[场景运行速度](rendering.md#speed)。

## 常见问题 {#if-something-goes-wrong}

**下载停滞。** 如需使用代理，检查是否已设置 `HTTPS_PROXY`，并确认可访问 `raw.githubusercontent.com`。贴图厨房从 Box 下载。

**在 Ubuntu 上无 sudo 权限。** 将 OSMesa 解压到用户目录，并在每个新终端中设置该变量。

```sh
mkdir -p ~/.local/mesa
(cd ~/.local/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
mesa="$HOME/.local/mesa/usr/lib/$(uname -m)-linux-gnu"
export LD_LIBRARY_PATH="$mesa:${LD_LIBRARY_PATH:-}"
```

**机器无法联网。** 先在可联网的机器上完成安装并运行第一个测试，再将 `~/.cache/embodiedosworld/` 以及 uv 的缓存复制到该机器的相同位置，然后离线安装。

**液体测试编译失败。** 在 CPU 上模拟液体需要支持 C++17 的编译器。在[克隆的仓库](#clone)中运行 `uv run pytest -q` 可执行全部测试。

## 修改代码 {#clone}

克隆仓库，并从该目录安装命令。此后 `eosworld` 运行的是这份代码，`git pull` 即可更新。

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
uv tool install --force -e .
```
