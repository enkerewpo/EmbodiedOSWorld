"""Private trial artifacts. Files are never served by the public RPC."""
from contextlib import ExitStack
from copy import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import monotonic_ns

from google.protobuf.json_format import MessageToDict
import imageio_ffmpeg
import mujoco as mj
import numpy as np

from ..camera import Camera, _Renderer
from ..rendering.rt_config import resolve_render_config
from ..rendering.export import Exporter


def _digest(path):
    with path.open("rb") as f:
        digest = sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def _input_hashes(package, episode, cfg, start):
    """Address inputs by role and relative path, never by basename alone."""
    code = [*package.rglob("*.py"), *package.rglob("*.cpp"), package/"connect/world.proto"]
    files = {f"code/{p.relative_to(package).as_posix()}": p for p in code}
    episode = Path(episode)
    files["inputs/episode.json"] = episode
    for index, rule in enumerate(cfg["checks"]):
        if "final" in rule:
            path = episode.parent/rule["final"]
            files[f"inputs/goals/{index}/{path.name}"] = path
    lock = package.parents[1]/"uv.lock"
    if lock.is_file():
        files["uv.lock"] = lock
    files["start.npy"] = start
    return {name: _digest(path) for name, path in sorted(files.items())}


def _save(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sharp_video():
    """A large video costs little on a GPU and much time on a processor."""
    config = resolve_render_config()
    return (os.getenv("MUJOCO_GL") != "osmesa" and config.profile != "nogpu"
            and config.renderer not in ("raytrace", "ovrtx"))


def integration(sim):
    kind = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(sim.model, kind))
    mj.mj_getState(sim.model, sim.data, state, kind)
    return state


def settle(sim, cfg):
    # Only kitchens have a randomized bottle position.
    if "scene" not in cfg:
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


class ShowcaseRecorder(ExitStack):
    """Capture sampled poses and RGB for an SDK trajectory, including replay assets."""

    def __init__(self, sim, output, camera="external", video_ticks=40, *, hd=False, observer_video=True):
        super().__init__()
        if video_ticks <= 0:
            raise ValueError("Expected positive video_ticks")
        self.root, self.sim, self.video_ticks = Path(output), sim, video_ticks
        self.camera = Camera(sim, camera)
        self.view = None
        self.hd = hd
        self.observer = self.video = None
        self.observer_video = observer_video
        self.root.mkdir(parents=True, exist_ok=False)

    def __enter__(self):
        try:
            self.export = Exporter(self.sim.model, self.root)
            self.callback(self.export.close)
            if not self.observer_video:
                return self
            if self.view:
                self.callback(self.view.close)
            hz = round(1 / self.sim.model.opt.timestep)
            width, height = self.view.size if self.view else (self.camera.width, self.camera.height)
            if self.hd:
                from ..rendering.filament import Filament
                width, height = 1280, 720
                self.observer = Filament(self.sim.model, self.sim.data, width, height)
                self.callback(setattr, self, "observer", None)
            self.video = self.enter_context(subprocess.Popen([
                imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error",
                "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", f"{width}x{height}", "-r",
                f"{hz}/{self.video_ticks}", "-i", "-",
                "-c:v", "libx264", "-threads", "1", "-preset", "veryfast", "-crf", "18",
                "-pix_fmt", "yuv420p", str(self.root/"observer.mp4")], stdin=subprocess.PIPE))
            return self
        except BaseException:
            self.close()
            raise

    def sample(self, tick):
        self.export.record(self.sim.data, tick, liquid=self.sim.liquid)
        if self.video is None:
            return
        rgb = (self.observer.render(self.sim.data, self.camera.name, self.sim.liquid)
               if self.observer else self.camera.render())
        self.video.stdin.write(rgb.tobytes())

    def _finalize(self):
        self.close()
        if self.video is not None and self.video.returncode:
            raise RuntimeError("Observer encoding failed")

    def _result(self, verdict):
        verdict["sha256"] = {p.relative_to(self.root).as_posix(): _digest(p)
                             for p in sorted(self.root.rglob("*")) if p.is_file()}
        _save(self.root/"result.json", verdict)

    def finish(self, verdict):
        self._finalize()
        self._result(verdict)


class Recorder(ShowcaseRecorder):
    def __init__(self, root, episode, cfg, sim, state, hello, epoch, *, observer_video=True, sharp=False):
        camera = "observer" if "scene" in cfg else "kitchen"
        super().__init__(sim, root, camera, cfg["video_ticks"], observer_video=observer_video)
        self.snapshots = None
        if sharp and observer_video:
            # The video has a renderer of its own, so the pictures of the robot's cameras stay as they are.
            self.video_ticks = min(self.video_ticks, 40)
            screen = sim.model.vis.global_
            before = screen.offwidth, screen.offheight
            screen.offwidth, screen.offheight = 1280, 720
            self.view = _Renderer(sim.model, sim.data, size=(1280, 720))
            if self.view.filament is None:
                self.view._classic_scene(sim.data, camera)
            screen.offwidth, screen.offheight = before
        self.video_plane = self.pending_frame = None
        self.collection = None
        self.cfg = cfg
        self.trace, self.ticks, self.logs, self.volumes = [], [], {}, []
        np.save(self.root/"start.npy", state)
        package = Path(__file__).parents[1]
        binary = np.empty(mj.mj_sizeModel(sim.model), dtype=np.uint8)
        mj.mj_saveModel(sim.model, None, binary)
        _save(self.root/"manifest.json", dict(
            episode=cfg, epoch=epoch, hello=MessageToDict(hello),
            mujoco=mj.__version__, model_sha256=sha256(binary).hexdigest(),
            sha256=_input_hashes(package, episode, cfg, self.root/"start.npy")))

    def __enter__(self):
        super().__enter__()
        try:
            for name in ("events", "commands", "sensors"):
                self.logs[name] = self.enter_context((self.root/f"{name}.jsonl").open("w", encoding="utf-8"))
            return self
        except BaseException:
            self.close()
            raise

    def defer_video(self):
        # Short classic episodes can retain exact states and render after the
        # timed loop. Bound the snapshot count for longer recordings.
        if self.video is not None and self.cfg["end_tick"] <= 32 * self.video_ticks:
            self.snapshots = []
            self.callback(self._write_video)

    def pipeline_video(self):
        # Plane snapshots the scene on the simulation thread. Only the GL draw
        # runs on its own thread, using a separate context from the sensors.
        if self.video is None:
            return
        from .realtime import Plane
        self.video_plane = Plane(self, self.sim.model, self.camera.name)
        self.callback(self.drain_video)

    def drain_video(self):
        if self.pending_frame is not None:
            frame, self.pending_frame = self.pending_frame, None
            self.video.stdin.write(frame.result())

    def _write_video(self):
        renderer = self.sim._renderer.classic
        renderer.disable_depth_rendering()
        for data in self.snapshots:
            renderer.update_scene(data, camera=self.camera.name)
            self.video.stdin.write(renderer.render().tobytes())

    def log(self, name, tick, **payload):
        print(json.dumps(dict(tick=tick, monotonic_ns=monotonic_ns(), **payload)),
              file=self.logs[name])

    def sample(self, tick):
        video = tick % self.video_ticks == 0 and tick < self.cfg["end_tick"]
        last = tick == self.cfg["end_tick"]
        # A long episode stores poses less often than every millisecond. The speed of the video does not change them.
        full = last or tick % self.cfg["video_ticks"] == 0
        if full or tick % self.cfg.get("pose_ticks", 1) == 0:
            self.export.record(self.sim.data, tick, liquid=self.sim.liquid if full else None)
        if tick % self.cfg["trace_ticks"] == 0 or last:
            self.ticks.append(tick)
            self.trace.append(integration(self.sim))
            if self.sim.liquid is not None:
                self.volumes.append(self.sim.liquid.volumes())
        if video and self.video is not None:
            if self.snapshots is not None:
                self.snapshots.append(copy(self.sim.data))
            elif self.video_plane is not None:
                self.drain_video()
                self.pending_frame = self.video_plane.submit(self.sim.data)
            elif self.view is not None:
                self.video.stdin.write(self.view.render(self.sim, self.camera.name, False).tobytes())
            else:
                self.video.stdin.write(self.camera.render().tobytes())
        if last:
            # Include the last observer draw and pipe write in elapsed_s.
            self.drain_video()

    def finish(self, verdict):
        verdict["observer_video"] = self.observer_video
        if self.sim._renderer is not None:
            verdict["rendering"] = self.camera.render_profile()
        if self.collection:
            self.collection.finish(verdict.copy())
        self._finalize()
        np.savez_compressed(self.root/"truth.npz", tick=self.ticks, integration=self.trace)
        if self.volumes:
            _save(self.root/"volumes.json", dict(tick=self.ticks, volumes_ml=self.volumes))
        self._result(verdict)
