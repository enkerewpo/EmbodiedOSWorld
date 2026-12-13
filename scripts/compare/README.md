# Reproduce the Panda CPU comparison

Run from the repository root. Use a fresh checkout with no other quickstart
process writing to its `out/` directory. The [reported results](../../docs/comparison.md)
use Linux aarch64, CPython 3.12.3, uv 0.13.15, OSMesa 25.1.7 and LLVM 20.1.2.
Use a host with Python development headers, a C compiler (evdev), Git and
`libosmesa6`. The pinned third-party environments and robot assets can take
several GB. Use a machine with space for them.

## Setup and timing

For a fresh download trial, start a wall timer before cloning. Use an empty
uv cache and time through the first printed VALID — PASS. Record failures,
preinstalled packages, any pauses and which caches were reused. A rerun from
an existing clone cannot reproduce this interval. See [the install record](results/install.txt).

```bash
export CUDA_VISIBLE_DEVICES="" MUJOCO_GL=osmesa JAX_PLATFORMS=cpu
./quickstart
d=$(mktemp -d "$PWD/out/compare.XXXXXXXX")
probe=scripts/compare/measure.py
for name in robosuite playground genesis; do
    uv venv --python /usr/bin/python3 "$d/$name"
    uv pip install --python "$d/$name/bin/python" -r "scripts/compare/results/$name.txt"
done
```

The quickstart provides Panda and kitchen assets for EmbodiedOSWorld. For
Playground 0.0.5, populate its package-local external dependency with the
Panda subtree from its own pinned Menagerie revision before importing it.
This avoids an automatic full clone.

```bash
models="$d/playground/lib/python3.12/site-packages/mujoco_playground/external_deps/mujoco_menagerie"
git init -q "$models"
git -C "$models" remote add origin https://github.com/google-deepmind/mujoco_menagerie.git
git -C "$models" sparse-checkout set franka_emika_panda
git -C "$models" fetch --depth 1 --filter=blob:none origin 14ceccf557cc47240202f2354d684eca58ff8de4
git -C "$models" checkout --detach FETCH_HEAD
```

On the measured host, Git timed out. We used the XML files from that
revision and checked the Git blob IDs of all 67 Panda assets against its
tree before reusing the identical local meshes.

Run sequentially. Select one available CPU in the affinity mask. The
published run used core 9. The lockstep run used normal OS scheduling.
Each native probe also writes a 320 × 180 PPM preview of the camera outside
the timed region. The published previews are lossless PNG conversions. Check the robot, table and object framing before comparing.

```bash
core=9
taskset -c "$core" .venv/bin/python "$probe" eow "$d/eow.json"
for name in robosuite playground genesis; do
    taskset -c "$core" "$d/$name/bin/python" "$probe" "$name" "$d/$name.json"
done
.venv/bin/python "$probe" lockstep "$d/lockstep.json"
```

The Playground probe calls JAX reset and copies the initial joint state
and controls into native MuJoCo. MJX timing is separate, with 10 warmup
actions and five blocks of 100. The JAX runtime emitted an overflow warning
during conversion and reported optional Warp modules missing. The CPU
path completed and the final joint positions were finite. Genesis uses
100 warmups then five blocks of 500, including one cube-state check per
block. The importer reported tendon approximations, a neutral position
outside joint limits and collision filtering. Neither probe validates a
controller or claims a successful pick.

The [example verdict](results/verdict.json) comes from the fourth
lockstep run. To rerun the cancellation test with the quickstart assets,
use `.venv/bin/python -m pytest -q tests/test_episode.py::test_superseded_goals_and_undone_violation`.
The full module also needs TIAGo from `scripts/fetch_assets.py`.

## Installation probes

On the same architecture the following dry runs test the selected PyPI
paths. A failure says nothing about building from source or another release.

```bash
uv venv --python /usr/bin/python3 "$d/probe"
py="$d/probe/bin/python"
uv pip install --python "$py" --dry-run mani-skill==3.0.1
for package in sapien==3.0.3 habitat-sim==0.3.3 omnigibson isaaclab==2.2.0; do
    uv pip install --python "$py" --dry-run --only-binary :all: "$package"
done
uv pip install --python "$py" --dry-run --only-binary :all: --python-version 3.11 isaaclab==2.2.0
```

RoboCasa 1.0.1 pins NumPy 2.2.5. The robosuite 1.5.2 PyPI package
pulls in mink 0.0.5, which requires NumPy below 2. The source snapshot
below makes mink optional. Use fresh checkouts of
[robosuite](https://github.com/ARISE-Initiative/robosuite/tree/5ce6643f3092639d08f7b0f90ed1c6a84f50552c)
and [RoboCasa](https://github.com/robocasa/robocasa/tree/8471065f52d088a0070d310c0d6ed599d099089e)
at those revisions. In a separate environment install both with
`uv pip install -e /path/to/robosuite -e /path/to/robocasa` and follow
their macro and asset setup instructions. The source installs succeeded.
The Box downloads failed on this network and this probe stopped at the
missing sink fixture.

```python
import robosuite
import robocasa
from robocasa.utils.env_utils import create_env

env = create_env("OpenDrawer", seed=17, layout_ids=[1], style_ids=[1])
env.reset()
```

## Chart and historical records

Run `python3 scripts/compare/chart.py` with Matplotlib 3.10.8 and IBM Plex
Sans Regular and SemiBold installed. The script reads the saved JSON,
checks the medians and writes both formats under `docs/media/`. SVG glyphs
are paths so readers need no installed fonts.

The two `.times` files record elapsed seconds from the start of each historical run
on a monotonic clock. The check counts and RGB timings
come from the modeled kitchen validation and [benchmark](../bench_modeled.py).
`paired.csv` pools three 40-frame runs per pose after five warmups per run.
`busy.json` preserves the separate 40-frame room sample. `timing.json`
and `seconds` contain earlier [training](../../docs/training.md) measurements.
The CPU probes do not launch those training or GPU workloads.
