"""Private trial artifacts. Files are never served by the public RPC."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from time import monotonic_ns

from google.protobuf.json_format import MessageToDict
import mujoco as mj
import numpy as np

from .camera import Camera
from .export import Exporter


def _digest(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def _save(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")


def integration(sim):
    kind = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(sim.model, kind))
    mj.mj_getState(sim.model, sim.data, state, kind)
    return state


def settle(sim, cfg):
    # One small layout variation. All other initialization is deterministic.
    rng = np.random.default_rng(cfg["seed"])
    joint = sim.model.body("bottle").jntadr[0]
    sim.data.joint(joint).qpos[:2] += rng.uniform(-.005, .005, 2)
    sim.step(cfg["settle_ticks"])
    state = integration(sim)
    mj.mj_resetData(sim.model, sim.data)
    mj.mj_setState(sim.model, sim.data, state, mj.mjtState.mjSTATE_INTEGRATION)
    mj.mj_forward(sim.model, sim.data)
    if sim.base:
        sim.base.reset_odometry()
    if not np.array_equal(state, integration(sim)):
        raise RuntimeError("Integration state changed during restore")
    return state


class Recorder(ExitStack):
    def __init__(self, root, episode, cfg, sim, state, hello, epoch):
        super().__init__()
        self.root, self.sim, self.cfg = Path(root), sim, cfg
        self.trace, self.ticks, self.logs = [], [], {}
        self.root.mkdir(parents=True, exist_ok=False)
        np.save(self.root/"start.npy", state)
        package = Path(__file__).parent
        files = [*package.glob("*.py"), package/"world.proto", Path(episode)]
        files.extend(Path(episode).parent/c["final"] for c in cfg["checks"] if "final" in c)
        lock = package.parents[1]/"uv.lock"
        if lock.is_file():
            files.append(lock)
        binary = np.empty(mj.mj_sizeModel(sim.model), dtype=np.uint8)
        mj.mj_saveModel(sim.model, None, binary)
        _save(self.root/"manifest.json", dict(
            episode=cfg, epoch=epoch, hello=MessageToDict(hello),
            mujoco=mj.__version__, model_sha256=sha256(binary).hexdigest(),
            sha256={p.name: _digest(p) for p in [*files, self.root/"start.npy"]}))
        self.camera = Camera(sim, "kitchen")

    def __enter__(self):
        try:
            self.export = Exporter(self.sim.model, self.root)
            self.callback(self.export.close)
            for name in ("events", "commands", "sensors"):
                self.logs[name] = self.enter_context((self.root/f"{name}.jsonl").open("w"))
            self.video = self.enter_context(subprocess.Popen([
                "ffmpeg", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{self.camera.width}x{self.camera.height}", "-r",
                f"{self.cfg['physics_hz']}/{self.cfg['video_ticks']}", "-i", "-",
                "-c:v", "libx264", "-threads", "1", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", str(self.root/"observer.mp4")], stdin=subprocess.PIPE))
            return self
        except BaseException:
            self.close()
            raise

    def log(self, name, tick, **payload):
        print(json.dumps(dict(tick=tick, monotonic_ns=monotonic_ns(), **payload)),
              file=self.logs[name])

    def sample(self, tick):
        self.export.record(self.sim.data, tick)
        if tick % self.cfg["trace_ticks"] == 0 or tick == self.cfg["end_tick"]:
            self.ticks.append(tick)
            self.trace.append(integration(self.sim))
        if tick % self.cfg["video_ticks"] == 0 and tick < self.cfg["end_tick"]:
            self.video.stdin.write(self.camera.render().tobytes())

    def finish(self, verdict):
        self.close()
        if self.video.returncode:
            raise RuntimeError("Observer encoding failed")
        np.savez_compressed(self.root/"truth.npz", tick=self.ticks, integration=self.trace)
        verdict["sha256"] = {p.name: _digest(p) for p in sorted(self.root.iterdir()) if p.is_file()}
        _save(self.root/"result.json", verdict)
