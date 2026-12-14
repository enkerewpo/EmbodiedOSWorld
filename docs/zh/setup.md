# 安装

EmbodiedOSWorld 可以装在 Mac 或装了 Ubuntu 的电脑上，不需要显卡，也不需要 AI 账号。安装要几分钟，占用约 400 MB。

## 1. 安装工具 {#_1-install-the-tools}

**Mac** 上只需要 Git。如果还没有，用这条命令安装。

```sh
xcode-select --install
```

**Ubuntu** 上需要 Git 和 OSMesa。OSMesa 可以在没有显示器时绘制图像。

```sh
sudo apt-get update
sudo apt-get install -y git curl libosmesa6
```

两个系统都要安装 [uv](https://docs.astral.sh/uv/)，由它安装 Python 和所需的软件包。

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## 2. 运行第一次测试 {#_2-run-the-first-episode}

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

第一次运行会下载 Panda 机械臂和一个小厨房，核对 SHA-256 校验和，然后开始测试。看到 `VALID — PASS` 就说明安装成功。[下一页](first-episode.md)解释刚才运行了什么。

后面的命令都在这个目录下执行。

## 3. 试一次抓取，换一个更好看的厨房 {#more-examples}

其他机器人、模型和贴图在第一次用到时自动下载。想现在就下载全部机器人和精简厨房，运行下面的命令。

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
```

试一次抓取。在 Ubuntu 上先运行 `export MUJOCO_GL=osmesa`。

```sh
export EOW_RENDERER=classic
uv run scripts/demo.py --robot panda
```

脚本在 `out/panda/` 里保存四张图片，并打印杯子被提起的高度。

贴图厨房和建模厨房需要下载更多文件。

```sh
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
```

让 TIAGo 拿起一个马克杯，检查它们是否可用。

```sh
uv run scripts/showcase.py --robot tiago --task pick \
  --output out/tiago-pick
```

打开 `out/tiago-pick/observer.mp4` 查看过程。

## 遇到问题时 {#if-something-goes-wrong}

**下载卡住。** 如果你的网络需要代理，检查是否设置了 `HTTPS_PROXY`，并确认能访问 `raw.githubusercontent.com`。贴图厨房从 Box 下载。

**在 Ubuntu 上没有 sudo 权限。** 把 OSMesa 解压到仓库目录里，`./quickstart` 会自动找到它。

```sh
mkdir -p third_party/mesa
cd third_party/mesa
apt-get download libosmesa6
dpkg-deb -x libosmesa6*.deb .
cd ../..
```

运行 `./quickstart` 以外的命令时，还要自己设置路径。

```sh
mesa="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu"
export LD_LIBRARY_PATH="$mesa:${LD_LIBRARY_PATH:-}"
```

**机器不能联网。** 找一台跑通过第一次测试的机器，从上面复制 `third_party/quickstart/` 和 `third_party/kitchen/`。如果 uv 已经缓存了软件包，运行 `UV_OFFLINE=1 ./quickstart`。

**液体测试编译失败。** 在 CPU 上模拟液体需要支持 C++17 的编译器。运行 `uv run pytest -q` 可以执行全部测试。
