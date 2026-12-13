"""Single-environment CPU probes. See docs/comparison.md for the scope of each."""
import argparse
import json
import os
import platform
import statistics
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

os.environ.update(CUDA_VISIBLE_DEVICES="", JAX_PLATFORMS="cpu", MUJOCO_GL="osmesa",
                  PYNPUT_BACKEND="dummy", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                  LP_NUM_THREADS="1")


def blocks(count, steps, advance):
    rates = []
    for _ in range(count):
        start = time.perf_counter()
        advance(steps)
        rates.append(steps / (time.perf_counter() - start))
    return dict(steps=steps, rates=rates, median=statistics.median(rates))


def lockstep(scene=None, kitchen="legacy", robot="panda"):
    from embodiedosworld.cli import trial

    Path("out").mkdir(exist_ok=True)
    pipeline_video = os.getenv("EOW_PIPELINE_VIDEO") == "1"
    records = []
    for _ in range(5):
        folder = Path(tempfile.mkdtemp(prefix="quickstart-", dir="out"))
        episode = Path("episodes/changes.json")
        if robot != "panda":
            cfg = json.loads(episode.read_text())
            cfg["robot"] = robot
            for check in cfg["checks"]:
                if "final" in check:
                    check["final"] = os.path.relpath(episode.parent / check["final"], folder)
            episode = folder / "changes.json"
            episode.write_text(json.dumps(cfg, indent=2) + "\n")
        if trial("lockstep", kitchen, scene=scene, episode=episode, root=folder):
            raise RuntimeError(f"trial failed in {folder}")
        result = json.loads((folder / "trial/result.json").read_text())
        cfg = json.loads((folder / "trial/manifest.json").read_text())["episode"]
        if not result["success"] or result.get("invalid") or result["clock"] != "lockstep":
            raise RuntimeError(result)
        if bool(result.get("pipeline_video")) != pipeline_video:
            raise RuntimeError(f"Unexpected observer rendering mode in {folder}")
        if cfg["robot"] != robot or cfg.get("scene") != scene or (
                cfg.get("kitchen") == "modeled") != (kitchen == "modeled"):
            raise RuntimeError(f"Unexpected episode in {folder}")
        records.append(dict(run=folder.name, ticks=cfg["end_tick"], elapsed=result["elapsed_s"],
                            rate=cfg["end_tick"] / result["elapsed_s"]))
    return dict(robot=robot, scene=scene or kitchen, pipeline_video=pipeline_video,
                records=records, median=statistics.median(r["rate"] for r in records))


def genesis():
    import genesis as gs

    gs.init(backend=gs.cpu, seed=17, logging_level="warning")
    scene = gs.Scene(show_viewer=False, sim_options=gs.options.SimOptions(dt=0.001))
    scene.add_entity(gs.morphs.Plane())
    scene.add_entity(gs.morphs.MJCF(file="xml/franka_emika_panda/panda.xml"))
    cube = scene.add_entity(gs.morphs.Box(pos=(0.45, 0, 0.03), size=(0.05,) * 3))
    scene.build()

    def run(n):
        for _ in range(n):
            scene.step()
        if not cube.get_pos().isfinite().all().item():
            raise RuntimeError("invalid state")

    run(100)
    return dict(scene_step=blocks(5, 500, run), dt=0.001, genesis=version("genesis-world"))


def native(name, output):
    import mujoco as mj
    import numpy as np

    np.random.seed(17)
    if name == "eow":
        from embodiedosworld.sdk import Simulation
        env = Simulation("panda")
        model, data = env.model, env.data
    elif name == "robosuite":
        import robosuite
        env = robosuite.make("Lift", robots="Panda", has_renderer=False,
                             has_offscreen_renderer=False, use_camera_obs=False)
        env.reset()
        model, data = env.sim.model._model, env.sim.data._data
    else:
        import jax
        from mujoco_playground import registry
        env = registry.load("PandaPickCube")
        state = jax.jit(env.reset)(jax.random.PRNGKey(17))
        model, data = env.mj_model, mj.MjData(env.mj_model)
        data.qpos[:] = np.asarray(state.data.qpos)
        data.qvel[:] = np.asarray(state.data.qvel)
        data.ctrl[:] = np.asarray(state.data.ctrl)
        mj.mj_forward(model, data)

    out = dict(mujoco=mj.__version__, dt=model.opt.timestep, nq=model.nq, geoms=model.ngeom)
    initial = data.qpos.copy()
    mj.mj_step(model, data, nstep=250)
    out["physics"] = blocks(5, 2000, lambda n: mj.mj_step(model, data, nstep=n))
    if data.warning.number.any() or not np.isfinite(data.qpos).all():
        raise RuntimeError("unstable model")

    # Render the reset pose, not an arm that has drifted under fixed controls.
    data.qpos[:] = initial
    data.qvel[:] = 0
    mj.mj_forward(model, data)
    link, = [i for i in range(model.nbody) if model.body(i).name.endswith("link0")]
    camera = mj.MjvCamera()
    camera.lookat[:] = data.xpos[link] + [0.36, 0, 0.26]
    camera.distance, camera.azimuth, camera.elevation = 1.6, 135, -25
    model.vis.global_.fovy = 45
    option = mj.MjvOption()
    if name == "robosuite":  # Match Lift's default render_collision_mesh=False.
        option.geomgroup[0] = 0
    model.vis.global_.offwidth, model.vis.global_.offheight = 1280, 720
    model.vis.quality.offsamples = 0
    with mj.Renderer(model, height=720, width=1280) as renderer:
        def pair():
            renderer.update_scene(data, camera=camera, scene_option=option)
            renderer.disable_depth_rendering()
            rgb = renderer.render()
            renderer.enable_depth_rendering()
            depth = renderer.render()
            return rgb, depth

        for _ in range(3):
            rgb, depth = pair()
        if rgb.shape != (720, 1280, 3) or not np.ptp(rgb) or not np.isfinite(depth).all():
            raise ValueError("invalid camera")
        times = []
        for _ in range(10):
            start = time.perf_counter()
            pair()
            times.append((time.perf_counter() - start) * 1000)
        output.with_suffix(".ppm").write_bytes(b"P6\n320 180\n255\n" + rgb[::4, ::4].tobytes())
        out["rgbd"] = dict(lookat=camera.lookat.tolist(), ms=times, median=statistics.median(times))
    if name == "playground":
        step = jax.jit(env.step)
        action = jax.numpy.zeros(env.action_size)
        def advance(n):
            nonlocal state
            for _ in range(n):
                state = step(state, action)
            jax.block_until_ready(state)
        advance(10)
        out["mjx_step"] = blocks(5, 100, advance)
        if not np.isfinite(np.asarray(state.data.qpos)).all():
            raise RuntimeError("unstable MJX state")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["lockstep", "eow", "robosuite", "playground", "genesis"])
    parser.add_argument("output", type=Path)
    room = parser.add_mutually_exclusive_group()
    room.add_argument("--scene", help="Built-in scene for the scored lockstep trial")
    room.add_argument("--kitchen", choices=["legacy", "modeled"])
    parser.add_argument("--robot", choices=["panda", "tiago"])
    parser.add_argument("--pipeline-video", action="store_true",
                        help="Overlap observer RGB with lockstep simulation on Linux OSMesa")
    args = parser.parse_args()
    if (args.scene or args.kitchen or args.robot or args.pipeline_video) and args.case != "lockstep":
        parser.error("--scene, --kitchen, --robot and --pipeline-video require lockstep")
    result = dict(case=args.case, python=platform.python_version(), machine=platform.machine(),
                  affinity=sorted(os.sched_getaffinity(0)), load=os.getloadavg())
    if args.case == "lockstep":
        os.environ.update(EOW_RENDERER="classic", EOW_PIPELINE_VIDEO=str(int(args.pipeline_video)))
        result.update(lockstep(args.scene, args.kitchen or "legacy", args.robot or "panda"))
    elif args.case == "genesis":
        result.update(genesis())
    else:
        result.update(native(args.case, args.output))
    args.output.write_text(json.dumps(result, indent=2) + "\n")
