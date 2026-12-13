"""One private simulation per process and a bidirectional public gRPC stream."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from queue import Empty, Queue
import secrets
from threading import Event, Lock, Thread
import time
import traceback

from google.protobuf.json_format import MessageToDict
import grpc

from . import world_pb2 as pb, world_pb2_grpc as rpc
from .collection import Collection
from .episode import Checker, load_episode
from .hardware import Hardware, PROTOCOL
from .record import Recorder, settle
from .sdk import Simulation


def _read(requests, inbox):
    try:
        for message in requests:
            inbox.put(message)
    except grpc.RpcError:
        pass
    finally:
        inbox.put(None)


def _event(e, end):
    return pb.TaskEvent(event_id=e["seq"], effective_tick=e["tick"], op=e["op"],
                        task=e.get("task", ""), revision=e.get("rev", 0),
                        text=e.get("text", ""), deadline_tick=end,
                        device=e.get("device", ""), mode=e.get("mode", ""))


class World(rpc.WorldServicer):
    """Single-use worker. A new process gives the next attempt fresh queues."""
    def __init__(self, episode, output, clock="lockstep", timeout=60, *,
                 record_fps=None, privileged=False, source="os"):
        self.path, self.output, self.clock = Path(episode), Path(output), clock
        self.cfg = load_episode(episode)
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
            with Simulation(self.cfg["robot"], kitchen=self.cfg.get("kitchen", True),
                            liquid=self.cfg.get("liquid"),
                            particles=self.cfg.get("particles", 0)) as sim:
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
                    finished = yield from self._run(inbox, hardware, checker, recorder, epoch)
            # Client may close the stream as soon as it sees finished. Release
            # GPU contexts and flush the recording before advertising completion.
            yield finished
        except Exception as exc:
            self.error = exc
            traceback.print_exc()
            context.abort(grpc.StatusCode.ABORTED, "trial aborted")
        finally:
            self.done.set()

    def _run(self, inbox, hw, checker, rec, epoch):
        cfg = self.cfg
        end = cfg["end_tick"]
        sequence = 0
        episode_id = secrets.token_hex(12)

        def output(tick, **fields):
            nonlocal sequence
            sequence += 1
            header = pb.Header(episode_id=episode_id, epoch=epoch, sim_tick=tick,
                               stream_seq=sequence)
            return pb.Output(header=header, **fields)

        def receive(tick, wait):
            try:
                msg = inbox.get(timeout=self.timeout if wait else 0)
            except Empty:
                if wait:
                    raise TimeoutError("response watchdog expired") from None
                return None
            if msg is None:
                raise ConnectionError("submission disconnected")
            h = msg.header
            if (h.episode_id != episode_id or h.epoch != epoch
                    or h.stream_seq != receive.expected or h.stream_seq > sequence
                    or h.sim_tick > tick or (wait and h.sim_tick != tick)):
                raise ValueError("out of order or stale response")
            receive.expected += 1
            return msg

        # Load geometry, renderer and optional IK dependencies before the timed loop.
        rec.sample(0)
        if self.clock == "realtime":
            import mink  # noqa: F401
            import daqp  # noqa: F401
            hw.sim.camera.capture()
        receive.expected = 1
        yield output(0, hello=hw.hello)
        ready = receive(0, True).ready
        if ready.protocol != PROTOCOL or ready.profile_sha256 != hw.hello.profile_sha256:
            raise ValueError("incompatible profile")
        pending, faults, current = {}, [], {}
        schedule = iter(cfg["events"])
        event = next(schedule, None)
        start = time.monotonic()
        late = 0.
        lockstep = self.clock == "lockstep"
        try:
            for tick in range(end+1):
                if not lockstep:
                    target = start + tick/cfg["physics_hz"]
                    remaining = target-time.monotonic()
                    if remaining > 0:
                        time.sleep(remaining)
                    late = max(late, time.monotonic()-target)
                for fault in faults[:]:
                    if tick == fault["until_tick"]:
                        rec.log("events", tick, restored=fault["seq"])
                        faults.remove(fault)
                delivery = False
                while event and event["tick"] == tick:
                    checker.event(event)
                    rec.log("events", tick, effective=event)
                    if event["op"] == "fault":
                        faults.append(event)
                    else:
                        current[event["task"]] = event["rev"]
                    if checker.outcomes[event["seq"]]["ack_required"]:
                        pending[event["seq"]] = _event(event, end)
                        delivery = True
                    event = next(schedule, None)
                checker.sample(tick)
                if tick:
                    rec.sample(tick)
                send = tick < end and (delivery or tick % cfg["decision_ticks"] == 0
                                      or tick % cfg["camera_ticks"] == 0)
                if send:
                    frame = hw.sensors(tick, faults)
                    if rec.collection:
                        rec.collection.frame = frame
                    rec.log("sensors", tick, capture=frame.capture_tick, delivery=frame.delivery_tick,
                            images={i.calibration.name: i.valid for i in frame.images},
                            sha256=sha256(frame.SerializeToString(deterministic=True)).hexdigest())
                    if pending:
                        rec.log("events", tick, delivered=list(pending))
                    yield output(tick, sensors=frame, events=list(pending.values()),
                                 receipts=hw.receipts)
                    hw.receipts.clear()
                if tick < end and (send or not lockstep):
                    while (msg := receive(tick, lockstep)) is not None:
                        for ack in msg.acks:
                            if checker.ack(ack.event_id, tick):
                                pending.pop(ack.event_id, None)
                                rec.log("events", tick, ack=ack.event_id)
                        for claim in msg.claims:
                            valid = current.get(claim.task) == claim.revision and claim.state in (
                                "running", "completed", "cancelled", "blocked", "infeasible")
                            rec.log("events", tick, claim=MessageToDict(claim), valid=valid)
                        for cmd in msg.commands:
                            rec.log("commands", tick, command=MessageToDict(cmd))
                            hw.submit(cmd, tick, faults)
                        if lockstep:
                            break
                hw.apply(tick)
                for receipt in hw.receipts:
                    if receipt.tick == tick:
                        rec.log("commands", tick, receipt=MessageToDict(receipt))
                if tick == end:
                    break
                hw.sim.step()
                if hw.sim.data.warning.number.any():
                    raise RuntimeError("simulation warning")
        except (TimeoutError, ConnectionError, ValueError, RuntimeError) as exc:
            result = checker.verdict()
            result.update(success=False, error=str(exc), stopped_tick=tick)
            rec.finish(result)
            raise
        result = checker.verdict()
        result.update(clock=self.clock, elapsed_s=time.monotonic()-start, max_lag_s=late)
        if not lockstep and late > cfg.get("max_lag_s", .1):
            result.update(invalid="worker clock overrun", success=False)
        rec.finish(result)
        return output(end, finished=True, receipts=hw.receipts)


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
    parser.add_argument("--record-fps", type=int, help="Also archive training transitions")
    parser.add_argument("--privileged", action="store_true", help="Include private poses and masks")
    parser.add_argument("--source", choices=("os", "teleop"), default="os")
    args = parser.parse_args()
    world = World(args.episode, args.output, args.clock, record_fps=args.record_fps,
                  privileged=args.privileged, source=args.source)
    server, port = serve(world, f"127.0.0.1:{args.port}")
    print(f"Listening on 127.0.0.1:{port}", flush=True)
    try:
        world.done.wait()
    finally:
        server.stop(5).wait()
    if world.error:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
