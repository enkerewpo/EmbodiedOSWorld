# Installation

Run the [first episode](first-episode.md) on macOS or Ubuntu with Git, [uv](https://docs.astral.sh/uv/) and OpenGL. The launcher installs the locked Python 3.12 environment and verifies the Panda and kitchen assets by SHA-256.

```sh
git clone https://github.com/enkerewpo/EmbodiedOSWorld.git
cd EmbodiedOSWorld
./quickstart
```

Run subsequent commands from the checkout root. Look for **VALID — PASS**. No GPU or model account is required.

## Prerequisites

- **macOS** includes OpenGL. Install Git with `xcode-select --install` if needed.
- **Ubuntu** needs OSMesa for headless CPU rendering.

```sh
sudo apt-get update && sudo apt-get install -y git curl libosmesa6
```

If `uv --version` fails, install uv in the current shell.

```sh
curl --retry 3 -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

Without sudo, install OSMesa locally from the checkout. Keep the export for manual worker commands. The launcher detects this directory automatically.

```sh
mkdir -p third_party/mesa
(cd third_party/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
export LD_LIBRARY_PATH="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu:${LD_LIBRARY_PATH:-}"
```

## More examples

Install all six robots for SDK examples and tests. Use `uv run python` for Python snippets or activate the environment with `. .venv/bin/activate`.

```sh
uv sync --locked
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
export CUDA_VISIBLE_DEVICES="" EOW_RENDERER=classic
if [ "$(uname)" = Linux ]; then export MUJOCO_GL=osmesa; fi
uv run scripts/demo.py --robot panda
```

Check `out/panda/` for four images and the terminal for lift height and placement error. For physics alone, [disable rendering](world.md). For GPU rendering, see [Filament](rendering.md).

## Textured kitchen and tests

Use a C++17 compiler for CPU liquid tests. Video uses bundled FFmpeg. The [textured meshes](kitchen-assets.md) require HTTP range requests to Box. The render pack is optional.

```sh
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run scripts/showcase.py --robot tiago --task pick --output out/tiago-pick
uv run pytest -q
```

Open `out/tiago-pick/observer.mp4` and `result.json`. Use a fresh output directory for each [demonstration](showcase.md).

## Offline setup

If downloads stall, check `HTTPS_PROXY` and access to `raw.githubusercontent.com`. Copy `third_party/quickstart/` and `third_party/kitchen/` from a successful minimal install. With uv dependencies cached, run `UV_OFFLINE=1 ./quickstart` to verify the files again. For a copied full kitchen, set `EMBODIEDOSWORLD_KITCHEN` to its absolute directory and rerun the fetcher.
