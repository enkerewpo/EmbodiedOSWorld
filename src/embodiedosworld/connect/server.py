"""One private simulation per process and a bidirectional public gRPC stream."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from queue import Queue
import secrets
import signal
import sys
from threading import Event, Lock, Thread
import traceback

import grpc

from .. import console
from ..camera import wait
from ..episodes import driving, realtime
from ..episodes.collection import Collection
from ..episodes.episode import Checker, load_episode, scene_options
from ..episodes.hardware import Hardware
from ..episodes.record import Recorder, settle, sharp_video
from ..episodes.trial import Trial
from ..episodes import verdict
from ..simulation import Simulation
from . import world_pb2_grpc as rpc


def _read(requests, inbox):
    try:
        for message in requests:
            inbox.put(message)
    except grpc.RpcError:
        pass
    finally:
        inbox.put(None)


class World(rpc.WorldServicer):
    """Single-use worker. A new process gives the next attempt fresh queues."""
    def __init__(self, episode, output, clock=None, timeout=60, *, modeled=False, scene=None, layout=1,
                 record_fps=None, privileged=False, source="os", observer_video=True,
                 window=False):
        self.path, self.output = Path(episode), Path(output)
        self.cfg = load_episode(episode, modeled=modeled, scene=scene, layout=layout)
        # A recording for training keeps the cameras and the rates of the episode.
        self.driving = source == "teleop" and not record_fps
        if self.driving:
            self.cfg = driving.settings(self.cfg)
            timeout = None  # a person may pause for as long as they like
        self.clock = clock or self.cfg.get("clock", "lockstep")
        if window and self.clock == "realtime":
            raise ValueError("The window needs the lockstep clock, because drawing it would delay real time")
        self.timeout = timeout
        self.record_fps, self.privileged, self.source = record_fps, privileged, source
        self.observer_video, self.window = observer_video, window
        self.used, self.done = Lock(), Event()
        self.error = None

    def Run(self, request_iterator, context):
        if not self.used.acquire(blocking=False):
            context.abort(grpc.StatusCode.ALREADY_EXISTS, "worker already used")
        inbox = Queue(maxsize=64)
        Thread(target=_read, args=(request_iterator, inbox), daemon=True).start()
        try:
            trial = self._trial(inbox)
            if self.clock == "realtime":
                yield from realtime.stream(trial)
            else:
                yield from trial
        except Exception as exc:
            self.error = exc
            traceback.print_exc()
            reason = str(exc)
            public = isinstance(exc, ValueError) and reason.startswith((
                "realtime-rt", "OVRTX realtime-rt", "ovrtx observation failed"))
            message = "realtime-rt failed; see the worker log" if public else "trial aborted"
            context.abort(grpc.StatusCode.ABORTED, message)
        finally:
            self.done.set()

    def _trial(self, inbox):
        if self.driving:
            console.built = lambda percent: console.say(f"Building the scene, {percent} %", stderr=True)
            console.building(2)
        with Simulation(self.cfg["robot"], **scene_options(self.cfg)) as sim:
            if self.window:
                sim.open_window()
            console.building(14)
            state = settle(sim, self.cfg)
            hardware = Hardware(sim, self.cfg, self.clock, every_camera=self.driving)
            console.building(24)
            if self.driving:
                hardware.views = driving.Views(sim, hardware.cameras)
                if not sys.stdin.isatty():
                    Thread(target=hardware.views.listen, args=(sys.stdin,), daemon=True).start()
            checker = Checker(sim, self.cfg, self.path.parent)
            epoch = secrets.randbits(63) + 1
            with Recorder(self.output, self.path, self.cfg, sim, state,
                          hardware.hello, epoch, observer_video=self.observer_video,
                          sharp=self.clock == "lockstep" and self.source != "teleop" and sharp_video()) as recorder:
                if self.record_fps is not None:
                    recorder.collection = recorder.enter_context(Collection(
                        self.output / "recording", hardware, checker, self.record_fps,
                        self.source, self.privileged))
                finished = yield from Trial(self.cfg, inbox, hardware, checker, recorder, epoch,
                                            self.clock, self.timeout).run()
        # Client may close the stream as soon as it sees finished. Release
        # GPU contexts and flush the recording before advertising completion.
        yield finished


def serve(world, address):
    server = grpc.server(ThreadPoolExecutor(max_workers=2))
    rpc.add_WorldServicer_to_server(world, server)
    port = server.add_insecure_port(address)
    server.start()
    return server, port


def _give_up(percent):
    raise RuntimeError("stopped while the scene was built")


def run(args):
    if args.output.exists():
        raise console.Problem(f"{args.output} already exists", "Choose a new folder for this recording.")
    world = World(args.episode, args.output, args.clock,
                  modeled=args.kitchen == "modeled", scene=args.scene, layout=args.layout,
                  record_fps=args.record_fps, privileged=args.privileged, source=args.source,
                  observer_video=not getattr(args, "no_observer_video", False), window=args.window)
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    server, port = serve(world, f"127.0.0.1:{args.port}")
    address = f"127.0.0.1:{port}"
    if args.json:
        print(json.dumps(dict(status="listening", address=address)), flush=True)
    else:
        print(f"Listening on {address}", flush=True)
        console.rows([("episode", str(args.episode)), ("robot", world.cfg["robot"]),
                      ("clock", f"{world.clock}, {world.cfg['end_tick']/world.cfg['physics_hz']:g} s"),
                      ("next", "Connect your system to this address. To drive the robot yourself, run this in a second terminal: "
                               f"uv run scripts/teleop.py --address {address}"),
                      ("stop", "Ctrl+C")], stderr=True)
    try:
        wait(world.done)
    finally:
        server.stop(5 if world.done.is_set() else 0).wait()
        if world.used.locked():
            # The trial notices that its client is gone. Let it write its files and delete the temporary ones.
            console.built = _give_up
            wait(world.done, 20)
    if world.error:
        raise console.Problem(f"The episode stopped: {world.error}", "Start it again with a new output folder.")
    result = verdict.summary(world.output)
    if args.json:
        print(json.dumps(result))
    else:
        verdict.show(result)
    return result["exit_code"]

