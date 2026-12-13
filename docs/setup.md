# Installation and examples

Install Git if needed (`xcode-select --install` on macOS or
`sudo apt-get install git curl` on Ubuntu). From a terminal, use the
[uv installer](https://docs.astral.sh/uv/) if `uv --version` fails.

```sh
curl --retry 3 -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
```

macOS includes OpenGL. On Ubuntu install OSMesa with
`sudo apt-get update && sudo apt-get install -y libosmesa6`.
Without sudo, use the following from the checkout. The launcher finds this
local copy on later runs. Keep the export for manual worker commands.

```sh
mkdir -p third_party/mesa
(cd third_party/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
export LD_LIBRARY_PATH="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu:${LD_LIBRARY_PATH:-}"
```

Run [the quick start](../README.md#quick-start). The launcher checks the host library, runs
`uv run --locked eow quickstart` with Python 3.12 and renders RGB and depth
before fetching scene assets. It checks the pinned [Panda model and meshes](../scripts/fetch_panda.py)
and [five kitchen files](../scripts/fetch_kitchen.py) by SHA-256. Each run
uses a free port and a fresh directory under `out/`. Find the adapter log
in `out/quickstart-*/client.log`.

If a download stalls, check access to `raw.githubusercontent.com` and
`HTTPS_PROXY`, then retry. With the Python environment installed, you can
also copy `third_party/quickstart/` and `third_party/kitchen/` from a
successful fresh run into the same locations. Run
`UV_OFFLINE=1 ./quickstart` with both caches in place. The launcher verifies
the files again before starting.

Lockstep waits for each reply. Try `./quickstart --clock realtime` for
wall-clock scheduling. **INVALID** means the run cannot be scored reliably.
Check max lag against the 100 ms limit before interpreting the goals.
Exit codes are 0 for a valid pass, 1 for a valid failure and 2 for an
invalid trial. Setup errors also return a nonzero status. The optional
[textured kitchen](kitchen-assets.md)
and [5,000-particle pour](../episodes/pour.json) are separate workloads.
Use lockstep for the pour on CPU.

## More examples

Fetch the other robots before running the full suite or other robot demos.

```sh
uv run scripts/fetch_assets.py
uv run scripts/fetch_kitchen.py
```

### CPU only

On Linux install the OSMesa runtime (the `libosmesa6` package on Ubuntu).
Run the following in one shell. On macOS omit the `MUJOCO_GL` line to use
the native OpenGL context.

```sh
export CUDA_VISIBLE_DEVICES="" EOW_RENDERER=classic
export MUJOCO_GL=osmesa
uv run scripts/demo.py --robot panda
```

Look for four images in `out/panda/` and a printed lift height and placement
error. For physics alone, skip the rendering setup and run this after the
downloads. MuJoCo 4.1 accepts `disable` for this mode and rejects `none`.

```sh
MUJOCO_GL=disable uv run python - <<'PY'
from embodiedosworld.sdk import Simulation
with Simulation("panda") as sim:
    sim.step(1000)
    print(round(sim.data.time, 3), sim.arm.get_tcp_pose()[0])
PY
```

This advances one simulated second. Camera capture, video and the full test
suite require a working graphics context.

### Linux GPU

In a fresh shell with a headless Vulkan driver, EGL and MuJoCo Studio
available, select Filament for live RGB and classic MuJoCo for depth.

```sh
unset DISPLAY WAYLAND_DISPLAY
export MUJOCO_GL=egl EGL_PLATFORM=surfaceless EOW_RENDERER=filament
uv run scripts/demo.py --robot panda
```

Use `EOW_RENDERER=auto` to allow a classic fallback. EGL selects the OpenGL
context. Liquid simulation has its own CPU or CUDA backend.

The locked environment includes MuJoCo and Studio 4.1.0. For a strict
GPU check run `./quickstart` with the exports above. It exercises a Vulkan
RGB draw and EGL depth read before fetching assets and reports the GL
device. A driver version alone cannot establish that both contexts work.
No minimum driver version has been qualified.

### Run a scored episode

See [the two-terminal run](connect.md#run-a-pair) for a custom client
or the no-motion control.

### Textured kitchen and tests

Use either rendering setup and a C++17 compiler for CPU liquid tests.
The recorder uses the FFmpeg binary bundled with `imageio-ffmpeg`.
The [additional assets](kitchen-assets.md) require HTTP range requests
to Box. If that download times out, run the first command on a connected
machine, copy its `third_party/kitchen/` directory to the same relative
location, then repeat the command to verify every file by SHA-256. You can
also set `EMBODIEDOSWORLD_KITCHEN` to the absolute path of the copied directory
for all commands.

```sh
uv run scripts/fetch_kitchen.py --real
uv run scripts/fetch_render.py
uv run scripts/showcase.py --robot tiago --task pick --output out/tiago-pick
uv run pytest -q
```

The [render asset fetcher](rendering.md#assets) is optional. The first
quality draw can take about 45 seconds with Blender on a laptop CPU. Set
`EOW_AUTO_BAKE=0` to skip baking and use real-time lighting on a cache miss.
See [baking and verification](rendering.md#bake-and-verify) for GPU setup.

Open `out/tiago-pick/observer.mp4` and `result.json`. The mug must stay grasped,
upright and at least 60 mm off the table for the final 200 ms. Use a fresh
directory for every take. See [showcase recipes](showcase.md) for
pouring and stacking, and [replay](replay.md) for Blender 4.x.

### Check scoring before comparing systems

After fetching the assets above, run `uv run scripts/check_tasks.py`. Open
`out/known-answers/results.md` for strict verdicts, negative controls and reference videos.
Use `uv run pytest -q tests/test_known_answers.py` for a fast CPU subset.
The [known answers](known-answers.md) use seed 17 and include dedicated
drawer and fridge stations for fixed-base reach.
