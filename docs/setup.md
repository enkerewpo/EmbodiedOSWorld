# Installation

EmbodiedOSWorld runs on Windows, macOS and Ubuntu. You do not need a graphics card or an AI account. Installing it takes a few minutes and about 400 MB.

## 1. Install the tools

On **Windows**, open PowerShell and install Git and [uv](https://docs.astral.sh/uv/), which installs Python and the packages for you. Then open a new PowerShell window.

```powershell
winget install --id Git.Git -e
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

On a **Mac** you only need Git. If you do not have it yet, this installs it.

```sh
xcode-select --install
```

On **Ubuntu** you need Git and OSMesa, which draws the pictures without a screen.

```sh
sudo apt-get update
sudo apt-get install -y git curl libosmesa6
```

On a Mac and on Ubuntu, install uv like this.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

## 2. Run the first episode

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

The first run downloads the Panda arm and a small kitchen, checks their SHA-256 hashes and starts the episode. When you see `VALID — PASS`, the installation works. [The next page](first-episode.md) explains what you just ran.

Run every later command from this directory. Where a page says `export NAME=value`, write `$env:NAME = "value"` in PowerShell.

## 3. Try a grasp, and a nicer kitchen {#more-examples}

The other robots, models and textures are downloaded when you first use them. To fetch all robots and the compact kitchen now, run this.

```sh
uv sync --locked
uv run python -m embodiedosworld.downloads.fetch_assets
uv run python -m embodiedosworld.downloads.fetch_kitchen
```

Test a grasp. On Ubuntu, run `export MUJOCO_GL=osmesa` first.

```sh
export EOW_RENDERER=classic
uv run scripts/demo.py --robot panda
```

The script saves four pictures in `out/panda/` and prints how far the cup was lifted.

The textured and modeled kitchens need larger downloads.

```sh
uv run python -m embodiedosworld.downloads.fetch_kitchen --real
uv run python -m embodiedosworld.downloads.fetch_render
```

Check them by letting TIAGo pick up a mug.

```sh
uv run scripts/showcase.py --robot tiago --task pick \
  --output out/tiago-pick
```

Open `out/tiago-pick/observer.mp4` to watch it.

## 4. Watch it live {#watch-it-live}

<Plate photo="mac" alt="A window on a Mac: TIAGo on a crosswalk on the left, and the view from its wrist camera with both fingers on the right" caption="The street corner running live on a Mac with an M3 chip. Left the room camera, right the wrist camera" />

Start the street corner in one terminal. The folder at the end must be new.

```sh
uv run eow serve episodes/scenes/street.json out/drive-1 --source teleop
```

Open the window in a second terminal, and [drive the robot with the keyboard](data.md#drive-the-robot-yourself).

```sh
uv run --with pygame-ce scripts/teleop.py
```

The graphics processor is used automatically, on a Mac as well as on Linux with Vulkan. The first picture takes about 12 seconds. [How fast the scenes run](rendering.md#speed) has the numbers for every scene.

## If something goes wrong

**A download stalls.** Check that `HTTPS_PROXY` is set if you need a proxy and that you can reach `raw.githubusercontent.com`. The textured kitchen downloads from Box.

**You cannot use sudo on Ubuntu.** Unpack OSMesa inside the checkout. `./quickstart` finds it there.

```sh
mkdir -p third_party/mesa
cd third_party/mesa
apt-get download libosmesa6
dpkg-deb -x libosmesa6*.deb .
cd ../..
```

Commands other than `./quickstart` need the path as well.

```sh
mesa="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu"
export LD_LIBRARY_PATH="$mesa:${LD_LIBRARY_PATH:-}"
```

**The machine is offline.** Copy `third_party/quickstart/` and `third_party/kitchen/` from a machine where the first episode ran. If uv has the packages cached, run `UV_OFFLINE=1 ./quickstart`.

**The liquid tests fail to build.** CPU liquid needs a C++17 compiler. Run `uv run pytest -q` to test everything.
