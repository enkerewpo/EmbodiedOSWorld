"""Profile steady tabletop physics. Sample MuJoCo timers separately from throughput."""
import argparse
import os
import time

import mujoco as mj
import numpy as np

from embodiedosworld.scenes.compose import build, particle_counts


def measure(n, steps, awake):
    m, d = build("panda", particles=n)
    if awake:
        m.opt.enableflags &= ~int(mj.mjtEnableBit.mjENBL_SLEEP)
    mj.mj_step(m, d, nstep=500)
    wall, cpu = [], []
    for _ in range(3):
        start, cost = time.perf_counter(), time.process_time()
        mj.mj_step(m, d, nstep=steps)
        wall.append(steps / (time.perf_counter()-start))
        cpu.append(steps / (time.process_time()-cost))
    assert particle_counts(d)["cup"] == n
    print(f"{n=} {awake=} wall/s={np.median(wall):.0f} cpu/s={np.median(cpu):.0f}",
          f"contacts={d.ncon} rows={d.nefc} max_iterations={max(d.solver_niter)}")
    # Use CPU time to reduce scheduler noise on shared hosts. Callbacks have overhead.
    mj.set_mjcb_time(lambda: 1000*time.process_time())
    try:
        mj.mj_step(m, d, nstep=200)
        for name in ("STEP", "POS_COLLISION", "CONSTRAINT"):
            t = d.timer[getattr(mj.mjtTimer, "mjTIMER_" + name)]
            print(f"  {name}: {1000*t.duration/200:.1f} us/step")
    finally:
        mj.set_mjcb_time(None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=2000)
    args = parser.parse_args()
    print(os.getloadavg())
    for n, awake in [(0, False), (48, True), (48, False)]:
        measure(n, args.steps, awake)
