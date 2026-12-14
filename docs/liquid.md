# Pour liquid

Water is simulated as particles that push on cups and can spill. On a CPU this needs a C++17 compiler. On Linux, an NVIDIA GPU with `nvcc` is faster.

This fills the cup with 80 mL and shows where the water is.

```python
from embodiedosworld.simulation import Simulation

water = {"particles": 512, "volume_ml": 80, "backend": "cpu"}
with Simulation(liquid=water) as sim:
    sim.step(100)
    print(sim.liquid.volumes())
    print(sim.liquid.wrenches["cup"])
    vertices, normals, faces = sim.liquid.mesh()
```

An episode file takes the same options.

```json
{
  "liquid": {
    "source": "cup",
    "volume_ml": 80,
    "particles": 512,
    "backend": "cpu"
  }
}
```

`liquid=True` defaults to `cup`, 1,024 samples, 110 mL and `auto`.
Use `source="glass"` at the [textured kitchen](kitchen-assets.md) station.
Dry scenes expose `sim.liquid = None`. Omit top-level `particles` (legacy beads)
when enabling liquid.

## Read the state

- `counts()` and `volumes()` assign each center once. Vessels take precedence
  over the sink. Remaining samples within one spacing of a work surface or
  floor count as `spilled`, others as `flight`. These counts can fall after reentry.
- `Predicates.volume_ml(container)` reads the same totals. `filled` requires
  80%, `no_spill` requires all samples in that container, `spilled water`
  detects any current spill and `volume_at_least` uses mL.
- Copy `positions` to retain the read-only N × 3 float32 world coordinates
  in meters. `wrenches` stores world force (N) then torque (N·m) about each
  vessel's inertial center.
- `mesh()` caches one surface per step. `embodiedosworld.liquid.surface(positions, spacing)`
  returns the same format of world vertices, unit normals (float32) and
  zero-based triangles (int32). Smoothing can hide droplets. Score by sample count.

## Solver

With forwarded data, `embodiedosworld.liquid.Liquid(model, data, **options)`
accepts the same settings. `step()` advances both systems. Call `mj_forward`
for updated transforms. `reset()` refills at the current pose and `close()`
releases buffers. Keep gravity and timestep fixed between resets.

The first use compiles `pbf.cpp`. On Linux `auto` picks CUDA with `nvcc`
unless `CUDA_VISIBLE_DEVICES` is empty or `-1`. Set the device before startup
or force `cpu` without a usable GPU. For 5,000 or 10,000 samples on CUDA,
set `backend="cuda"` explicitly.

Spacing equals the cube root of sample volume in m³ at 1,000 kg/m³.
Four density and wall projections precede velocity smoothing. Wall reactions
add to `xfrc_applied` between `mj_step1` and `mj_step2`. Separate convex
panels keep vessels open. Robot links, fabric, cabinetry and unrelated
props do not interact with water. Fast motion can cross thin walls.
Neighbor overflow raises an exception.

Run `uv run pytest -q tests/test_pbf.py` for coupling, membership and surface
checks. See [episode tests](../tests/test_liquid_episode.py) for scoring.
