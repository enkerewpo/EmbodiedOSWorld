# Installation

EmbodiedOSWorld runs on Windows, macOS and Ubuntu. You do not need a graphics card or an AI account. Install it once, and the command `eosworld` works in every folder. That takes a few minutes and about 400 MB.

## 1. Install uv {#_1-install-the-tools}

On **Windows**, open PowerShell and install [uv](https://docs.astral.sh/uv/), which gets Python and the packages for you. Then open a new PowerShell window.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

On a **Mac** and on **Ubuntu**, install uv like this.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

Ubuntu also needs OSMesa, which draws the pictures without a screen.

```sh
sudo apt-get update
sudo apt-get install -y libosmesa6
```

## 2. Install EmbodiedOSWorld {#_2-run-the-first-episode}

```sh
uv tool install https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
eosworld quickstart
```

The second command runs a first episode. It downloads the Panda arm and the textures of a kitchen, checks their SHA-256 hashes and starts the episode. When you see `PASSED`, the installation works. [The next page](first-episode.md) explains what you just ran.

From now on, run `eosworld` in any folder. Results go to `out` in that folder. `eosworld --help` lists the commands. The examples are installed too, so `examples/street/scene.json` in a command works everywhere.

To update, install again with `--reinstall`.

```sh
uv tool install --reinstall https://github.com/enkerewpo/EmbodiedOSWorld/archive/main.tar.gz
```

Your own Python programs run with `eosworld run my_program.py`. It has the library and needs no other setup. Where a page says `export NAME=value`, write `$env:NAME = "value"` in PowerShell.

## 3. Try a grasp, and a nicer kitchen {#more-examples}

The other robots, models and textures are downloaded when you first use them. To fetch all robots and the compact kitchen now, run this.

```sh
eosworld run -m embodiedosworld.downloads.fetch_assets
eosworld run -m embodiedosworld.downloads.fetch_kitchen
```

Test a grasp. On Ubuntu, run `export MUJOCO_GL=osmesa` first.

```sh
export EOW_RENDERER=classic
eosworld run scripts/demo.py --robot panda
```

The script saves four pictures in `out/panda/` and prints how far the cup was lifted.

The textured and modeled kitchens need larger downloads.

```sh
eosworld run -m embodiedosworld.downloads.fetch_kitchen --real
eosworld run -m embodiedosworld.downloads.fetch_render
```

Check them by letting TIAGo pick up a mug.

```sh
eosworld run scripts/showcase.py --robot tiago --task pick \
  --output out/tiago-pick
```

Open `out/tiago-pick/observer.mp4` to watch it.

## 4. Watch it live {#watch-it-live}

<Plate photo="window-drive" alt="The window for driving: TIAGo on the street, the view from its wrist camera, the keys, its speed and the instruction" caption="Driving on the street, on a Mac with an M3 chip" />

Start the street corner and [drive the robot with the keyboard](data.md#drive-the-robot-yourself). The window shows the keys.

```sh
eosworld drive
```

The graphics processor is used automatically, on a Mac as well as on Linux with Vulkan. Building the street takes up to a minute before the first picture. [How fast the scenes run](rendering.md#speed) has the numbers for every scene.

## If something goes wrong

**A download stalls.** Check that `HTTPS_PROXY` is set if you need a proxy and that you can reach `raw.githubusercontent.com`. The textured kitchen downloads from Box.

**You cannot use sudo on Ubuntu.** Unpack OSMesa in your home folder, and set the variable in every new terminal.

```sh
mkdir -p ~/.local/mesa
(cd ~/.local/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
mesa="$HOME/.local/mesa/usr/lib/$(uname -m)-linux-gnu"
export LD_LIBRARY_PATH="$mesa:${LD_LIBRARY_PATH:-}"
```

**The machine is offline.** Install on a machine with a connection and run the first episode there. Then copy `~/.cache/embodiedosworld/` to the same place on the other machine, and uv's cache to install from.

**The liquid tests fail to build.** CPU liquid needs a C++17 compiler. In a [clone of the repository](#clone), `uv run pytest -q` tests everything.

## Change the code {#clone}

Clone the repository and install the command from there. It then runs your copy, and `git pull` updates it.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
uv tool install --force -e .
```
