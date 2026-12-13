"""One private simulation per process and a bidirectional public gRPC stream."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
import secrets
from threading import Event, Lock, Thread
import traceback

import grpc

from .episodes import realtime
from . import world_pb2_grpc as rpc
from .cli import add_scene_arguments
from .episodes.collection import Collection
from .episodes.episode import Checker, load_episode, scene_options
from .episodes.hardware import Hardware
from .episodes.record import Recorder, settle
from .sdk import Simulation
from .episodes.trial import Trial
from .episodes.verdict import report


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
    def __init__(self, episode, output, clock="lockstep", timeout=60, *, modeled=False, scene=None,
                 record_fps=None, privileged=False, source="os"):
        self.path, self.output, self.clock = Path(episode), Path(output), clock
        self.cfg = load_episode(episode, modeled=modeled, scene=scene)
        self.timeout = timeout
        self.record_fps, self.privileged, self.source = record_fps, privileged, source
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
            context.abort(grpc.StatusCode.ABORTED, "trial aborted")
        finally:
            self.done.set()

    def _trial(self, inbox):
        with Simulation(self.cfg["robot"], **scene_options(self.cfg)) as sim:
            state = settle(sim, self.cfg)
            hardware = Hardware(sim, self.cfg, self.clock)
            checker = Checker(sim, self.cfg, self.path.parent)
            epoch = secrets.randbits(63) + 1
            with Recorder(self.output, self.path, self.cfg, sim, state,
                          hardware.hello, epoch) as recorder:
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--clock", choices=("lockstep", "realtime"), default="lockstep")
    add_scene_arguments(parser)
    parser.add_argument("--record-fps", type=int, help="Also archive training transitions")
    parser.add_argument("--privileged", action="store_true", help="Include private poses and masks")
    parser.add_argument("--source", choices=("os", "teleop"), default="os")
    args = parser.parse_args()
    world = World(args.episode, args.output, args.clock,
                  modeled=args.kitchen == "modeled", scene=args.scene,
                  record_fps=args.record_fps, privileged=args.privileged, source=args.source)
    server, port = serve(world, f"127.0.0.1:{args.port}")
    print(f"Listening on 127.0.0.1:{port}", flush=True)
    try:
        world.done.wait()
    finally:
        server.stop(5).wait()
    if world.error:
        raise SystemExit(2)
    raise SystemExit(report(world.output))


if __name__ == "__main__":
    main()
