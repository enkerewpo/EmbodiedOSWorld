# 安装

EmbodiedOSWorld 支持 Windows、macOS 和 Ubuntu，无需 GPU 或 AI 服务账号。安装约需数分钟，占用约 400 MB。

## 1. 安装工具 {#_1-install-the-tools}

**Windows** 须在 PowerShell 中安装 Git 和 [uv](https://docs.astral.sh/uv/)，由 uv 安装 Python 和所需的软件包。安装完成后，打开新的 PowerShell 窗口。

```powershell
winget install --id Git.Git -e
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**macOS** 仅需 Git。如尚未安装，运行以下命令安装：

```sh
xcode-select --install
```

**Ubuntu** 需要 Git 和 OSMesa。OSMesa 可在无显示器时绘制图像。

```sh
sudo apt-get update
sudo apt-get install -y git curl libosmesa6
```

在 macOS 和 Ubuntu 上，按以下方式安装 uv：

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## 2. 运行第一个测试 {#_2-run-the-first-episode}

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

首次运行时下载 Panda 机械臂和一个小型厨房，核对其 SHA-256 校验和，然后开始测试。出现 `VALID — PASS` 即表示安装成功。[下一页](first-episode.md)说明刚才运行的内容。

后续命令均在该目录下执行。文档中的 `export NAME=value` 在 PowerShell 中写作 `$env:NAME = "value"`。

## 3. 抓取测试与更精细的厨房 {#more-examples}

其他机器人、模型和贴图在首次使用时自动下载。如需立即下载全部机器人和精简厨房，运行以下命令：

```sh
uv sync --locked
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen
```

运行抓取测试。在 Ubuntu 上须先运行 `export MUJOCO_GL=osmesa`。

```sh
export EOW_RENDERER=classic
uv run scripts/demo.py --robot panda
```

脚本在 `out/panda/` 中保存四张图片，并打印杯子被提起的高度。

贴图厨房和建模厨房需要下载更多文件：

```sh
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run python -m embodiedosworld.downloads.fetch_render
```

通过让 TIAGo 拿起一个马克杯，检查这两个厨房是否可用：

```sh
uv run scripts/showcase.py --robot tiago --task pick \
  --output out/tiago-pick
```

打开 `out/tiago-pick/observer.mp4` 可观看过程。

## 4. 实时观察 {#watch-it-live}

<Plate photo="mac" alt="Mac 上的一个窗口：左侧为位于斑马线上的 TIAGo，右侧为其腕部相机的画面，两个手指均可见" caption="街角场景在搭载 M3 芯片的 Mac 上实时运行。左侧为旁观相机，右侧为腕部相机" />

在一个终端中启动街角场景。末尾的文件夹必须是新建的。

```sh
uv run eow serve episodes/scenes/street.json out/drive-1 --source teleop
```

在第二个终端中打开窗口，并[用键盘操控机器人](data.md#drive-the-robot-yourself)。

```sh
uv run --with pygame-ce scripts/teleop.py
```

GPU 自动启用，在 macOS 以及支持 Vulkan 的 Linux 上均如此。首张画面约需 12 s。各场景的运行速度数据见[场景运行速度](rendering.md#speed)。

## 常见问题 {#if-something-goes-wrong}

**下载停滞。** 如需使用代理，检查是否已设置 `HTTPS_PROXY`，并确认可访问 `raw.githubusercontent.com`。贴图厨房从 Box 下载。

**在 Ubuntu 上无 sudo 权限。** 将 OSMesa 解压到仓库目录中，`./quickstart` 会自动找到它。

```sh
mkdir -p third_party/mesa
cd third_party/mesa
apt-get download libosmesa6
dpkg-deb -x libosmesa6*.deb .
cd ../..
```

运行 `./quickstart` 以外的命令时，还须设置该路径：

```sh
mesa="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu"
export LD_LIBRARY_PATH="$mesa:${LD_LIBRARY_PATH:-}"
```

**机器无法联网。** 从已运行过第一个测试的机器上复制 `third_party/quickstart/` 和 `third_party/kitchen/`。若 uv 已缓存软件包，运行 `UV_OFFLINE=1 ./quickstart`。

**液体测试编译失败。** 在 CPU 上模拟液体需要支持 C++17 的编译器。运行 `uv run pytest -q` 可执行全部测试。
