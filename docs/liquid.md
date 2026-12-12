# Liquid in EmbodiedOSWorld

The optional liquid component advances equal-mass water samples at the MuJoCo
step rate. The default scene stays dry. A minimal episode can add this key.

```json
{"liquid": {"source": "cup", "volume_ml": 80, "particles": 512, "backend": "cpu"}}
```

For the real kitchen, select `"kitchen": "real"` and use `"source": "glass"`
at the Panda station. Use 5,000 or 10,000 particles with explicit
`"backend": "cuda"` for GPU trials. These examples show how to configure a trial.
The legacy top-level `particles` option still loads old bead episodes. It
cannot be combined with liquid.

```python
from embodiedosworld.sdk import Simulation

with Simulation(liquid={"particles": 512, "volume_ml": 80, "backend": "cpu"}) as sim:
    sim.step(100)
    print(sim.liquid.volumes())
    print(sim.liquid.wrenches["cup"])
    vertices, normals, faces = sim.liquid.mesh()
```

## Public Python names

- `Simulation(..., liquid=True)` uses `source="cup"`, `particles=1024`,
  `volume_ml=110.`, `backend="auto"`. Pass a dictionary to override them.
  `sim.liquid` is `None` when disabled.
- `embodiedosworld.liquid.Liquid(model, data, *, particles, volume_ml, backend, source)`
  also works directly on initialized, forwarded MuJoCo data. All keyword
  arguments have the same defaults. `step()` advances **both** systems one
  timestep. Call `mj_forward` before querying exact post-integration rigid
  transforms, as `Simulation.step()` does. `reset()` refills the source at
  its current pose without resetting MuJoCo. `close()` releases native buffers.
- `model`, `data`, `particles`, `volume_ml`, `source`, `backend` (resolved),
  `spacing` (metres), `positions` (read-only N × 3 float32 view in world
  metres) and `wrenches` (per-vessel force then torque around the current
  inertial centre, world axes, N and N·m) describe the live solver.
  Copy arrays to keep snapshots across steps.
- `counts()` and `volumes()` return dictionaries keyed by vessel body name,
  `spilled` and `flight`. Each particle counts exactly once. Small vessels
  take precedence over a surrounding sink. Outside containers, a centre
  within one spacing of a work surface or the floor counts as spilled.
  The rest count as in flight. These bins are instantaneous. Reentry and
  the thickness of a puddle can change the spilled count.
- `Predicates.volume_ml(container)` reads these same volumes. `filled`
  requires 80% of the total samples, `no_spill` all samples in the named
  container, `spilled water` any current spill, and `volume_at_least`
  compares the named container to a threshold in mL.
- `Liquid.mesh()` shares one cached mesh per step across views.
  `embodiedosworld.liquid.surface(positions, spacing)` reconstructs a
  snapshot directly. Both return vertices in world metres, unit normals
  (float32) and zero-based triangle indices (int32).

## Build and solver

The first active scene compiles `src/embodiedosworld/pbf.cpp` in a private
temporary directory. A process shares the loaded code across simulations
and allocates independent state for each. CPU requires a C++17 compiler
(`CXX`, default `c++`). CUDA uses `nvcc` on PATH or in
`/usr/local/cuda/bin`, with `-arch=native`. Auto selects CUDA on Linux with
nvcc unless `CUDA_VISIBLE_DEVICES` is empty or `-1`. Other systems use CPU. Select CPU explicitly on a Linux host that has a
toolkit but no usable device. Choose the device via `CUDA_VISIBLE_DEVICES`
before starting the process. Native `initialize`, `step`, `destroy` are
internal C entry points, with no new services or wire messages.

The position-based fluids solver predicts motion under gravity, hashes
samples into a grid, then performs four density and wall projection passes
and a velocity smoothing pass. A sample represents `volume_ml/particles`
mL at 1,000 kg/m³. The spacing is the cube root of this volume in m³.
Between `mj_step1` and `mj_step2`, the solver reads the current body poses,
sums each wall displacement with opposite sign, and scales by sample mass
over timestep squared. It sums the matching moments and adds the resulting
wrenches to `xfrc_applied` for that step, preserving other external forces.
Fixed bodies register reactions but cannot move.

Signed distances use the compiled **collision** geometry. Each mesh geom
uses its convex hull, transformed by the compiled mesh and body frames.
Inside a hull the closest supporting plane determines penetration. Outside,
contacts use the nearest triangle, edge or vertex. Open vessels require
separate convex panels so the cavity stays open. Boxes, disks, capsules
and planes use analytical signed distances. Cabinetry, robot links,
fabric and unrelated props are outside the fluid contact set. The solver
assumes the scene timestep and gravity remain constant until reset.
The projection is discrete, so an abrupt teleport or high-speed impact
can cross a thin wall. A neighbour-list overflow raises an exception.

For a segmented wall the inward-facing hull planes define the polygon at
each height, including a tapered bowl. The interior site sets the bottom
and rim, or the legacy cylinder and box segments supply them. The sink
uses its box site. Volume is measured from particle centres, independent
of visual surface reconstruction.

## Surface check

Surface nets fit an indexed mesh to a sampled density field. A wide
horizontal Gaussian suppresses radial particle-packing ridges within a
pool. Thin streams and isolated drops retain a narrower kernel. Normals
interpolate the negative density gradient to avoid diagonal highlights.
The threshold targets nominal occupied volume. Fine droplets may disappear
and mesh volume can differ from the equal-sample total.

Run `uv run pytest -q tests/test_pbf.py` for an isolated tapered four-panel
mesh, sink and floor membership, two-way coupling, independent handles and a
two-layer pool with a synthetic radial disturbance. The episode and checker
tests are in `tests/test_liquid_episode.py`.
