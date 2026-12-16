"""Keep OpenGL contexts thread-local and transport waits off the physics thread."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, ExitStack
from queue import Full, Queue
from threading import Event

from ..camera import _classic


def stream(packets):
    """Bound queued packets even if the client stops reading during inference."""
    outgoing = Queue(maxsize=64)
    stopped = Event()

    def produce():
        try:
            with closing(packets):
                for packet in packets:
                    if stopped.is_set():
                        break
                    try:
                        outgoing.put_nowait(packet)
                    except Full:
                        raise RuntimeError("realtime output queue full") from None
        finally:
            while not stopped.is_set():
                try:
                    outgoing.put(None, timeout=.1)
                    break
                except Full:
                    continue

    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(produce)
        try:
            yield from iter(outgoing.get, None)
            worker.result()
        finally:
            stopped.set()


class Plane:
    """One classic RGB or depth pass, created, used and freed on one thread."""
    def __init__(self, stack, model, name, depth=False):
        self.name = name
        self.pool = stack.enter_context(ThreadPoolExecutor(1))
        self.renderer = self.pool.submit(_classic, model).result()
        stack.callback(self.close)
        self.depth = depth
        if depth:
            self.renderer.enable_depth_rendering()
        else:
            from ..rendering.lighting import build_lighting, build_display_settings
            self.lighting = build_lighting(model)
            self.display = build_display_settings(model)

    def close(self):
        self.pool.submit(self.renderer.close).result()

    def submit(self, data):
        # mjv_updateScene borrows the mjData stack. Only the simulation thread
        # may touch it. The GL pass reads its own completed MjvScene.
        self.renderer.update_scene(data, camera=self.name)
        if not self.depth:
            from ..rendering.classic import apply_classic
            apply_classic(self.renderer.scene, self.lighting, self.display)
        return self.pool.submit(self.draw)

    def draw(self):
        return self.renderer.render().tobytes()


class Capture(ExitStack):
    """At most one frozen RGB-D sample in flight. Tick zero doubles as warmup."""
    def __init__(self, sim, cameras):
        super().__init__()
        try:
            self.planes = {c.name: [Plane(self, sim.model, c.name, depth)
                                    for depth in (False, True)]
                           for c in cameras}
            self.start(sim.data, self.planes)
            for pair in self.jobs.values():
                for job in pair:
                    job.result()
        except BaseException:
            self.close()
            raise

    def start(self, data, names):
        self.jobs = {name: [plane.submit(data) for plane in self.planes[name]]
                     for name in names}

    def ready(self):
        return all(job.done() for pair in self.jobs.values() for job in pair)

    def finish(self, frame):
        for image in frame.images:
            # A frozen camera already carries its old pixels.
            if image.valid and not image.rgb8:
                rgb, depth = self.jobs[image.calibration.name]
                image.rgb8 = rgb.result()
                image.depth_f32_le = depth.result()
        self.jobs.clear()
