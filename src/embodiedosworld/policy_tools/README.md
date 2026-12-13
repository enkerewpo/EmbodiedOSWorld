# Robot tools for Python policies

After [installing robot and textured kitchen assets](../../../docs/setup.md#more-examples),
run this trusted example from the repository root. It inspects a Panda frame,
advances the simulation by 100 ms and saves a **failed** no-motion trial.
Use a new output directory each time.

```sh
uv run python - <<'PY'
from pathlib import Path
from embodiedosworld.policy_tools.world import World
from embodiedosworld.policy_tools.kernel import decode
from embodiedosworld.policy_tools.geometry import backproject

world = World("stow_bottle", Path("out/bottle"))
try:
    frame = world.call("camera", {"name": "external"})
    depth = decode(frame["depth_png"]) * 0.001
    points = backproject(depth, frame["K"], T_world_camera=frame["T_base_camera"])
    print(points.shape, world.call("wait", {"ticks": 100}))
finally:
    print(world.finish())
PY
uv run python -m embodiedosworld.policy_tools.replay out/bottle
```

[World](world.py) accepts `state`, `camera`, `action` and `wait`. Read
`world.prompt` for units and budgets. Only `wait` advances the policy clock.
Finishing adds up to 250 settling ticks and writes a sampled video, actions
and verdict. [Replay](replay.py) runs the recorded actions again and checks
that the verdict matches. Both tools use the [task checker](../../../scripts/check_tasks.py)
from this checkout.

## Persistent kernel

In an isolated Linux process with libseccomp.so.2, `python -m embodiedosworld.policy_tools.kernel`
reads one JSON-encoded Python string per line. It emits `{"ready":true}`,
then tool requests (`method`, `params`) or cell results (`text`, `images`).
The parent answers each request with `{"ok":result}` or `{"error":"reason"}`.
Route robot requests to `world.call(method, params)`. The kernel keeps
variables across cells and can return up to four base64 PNGs via `show`.
The [protocol test](../../../tests/test_policy_tools_kernel.py) uses an in-memory parent.

The kernel executes arbitrary Python. Its Linux syscall filter alone cannot
protect host files. Run only trusted cells locally and keep credentials,
the checker and the simulator outside any untrusted process. This example
does not provision a model or launch an agent container.

Optional `detect` and `segment` requests go to [vision.call](vision.py).
They require a separate CUDA Python environment with PyTorch, Transformers
with SAM 2 support, Pillow and huggingface_hub. With the package installed
in that environment, run `python -m embodiedosworld.policy_tools.vision download`.
Set `EOW_VISION_PYTHON` to that interpreter for offline inference. Models
default to `~/.cache/embodiedosworld/vision`. To change the location, set
`EOW_VISION_MODEL_DIR` for both download and inference.
Geometry and the example above need no learned vision models.
