"""One trial: the loop that steps the physics, sends observations and takes commands."""
from hashlib import sha256
import os
from queue import Empty
import secrets
import sys
import time

from google.protobuf.json_format import MessageToDict

from .. import console
from ..connect import world_pb2 as pb
from ..window import describe
from . import realtime
from .episode import due
from .hardware import PROTOCOL

_CLAIMS = ("running", "completed", "canceled", "blocked", "infeasible")


class Trial:
    def __init__(self, cfg, inbox, hardware, checker, recorder, epoch, clock, timeout):
        self.cfg, self.inbox = cfg, inbox
        self.hw, self.checker, self.rec = hardware, checker, recorder
        self.epoch, self.timeout = epoch, timeout
        self.episode_id = secrets.token_hex(12)
        self.lockstep = clock == "lockstep"
        self.clock = clock
        self.end = cfg["end_tick"]
        self.tick = 0
        self.sent, self.expected = 0, 1
        # A picture is drawn while the physics goes on. Its packet waits here.
        self.in_flight = None
        # Orders the robot has not acknowledged, device faults in force, and the revision of each task.
        self.pending, self.faults, self.revisions = {}, [], {}
        self.waiting = list(cfg["events"])
        self.lag_limit = cfg.get("max_lag_s", .1)
        self.lag = self.frame_delay = 0.

    def run(self):
        """Yield every packet for the client and return the last one."""
        self.warm_up()
        yield self.output(hello=self.hw.hello)
        ready = self.receive(True).ready
        if ready.protocol != PROTOCOL or ready.profile_sha256 != self.hw.hello.profile_sha256:
            raise ValueError("incompatible profile")
        self.hw.send(ready.sensors)
        self.start = time.monotonic()
        try:
            for self.tick in range(self.end+1):
                yield from self.step()
        except (TimeoutError, ConnectionError, ValueError, RuntimeError) as exc:
            result = self.checker.verdict()
            result.update(success=False, error=str(exc), stopped_tick=self.tick)
            self.rec.finish(result)
            raise
        result = self.result()
        if self.hw.sim.window:
            self.hw.sim.window.say(result="PASSED" if result["success"] else "FAILED")
        self.rec.finish(result)
        return self.output(finished=True, receipts=self.hw.receipts)

    def warm_up(self):
        """Load geometry, renderer and optional IK dependencies before the timed loop."""
        hw, rec = self.hw, self.rec
        if hw.sim.window:
            hw.sim.window.zero = hw.sim.data.time
        rec.sample(0)
        if hw.sim._renderer is None:
            # With no observer video, prime the actual sensor instead.
            hw.sim.camera.capture()
        renderer = hw.sim._renderer
        plain = hw.sim.liquid is None and renderer.filament is None and renderer.rt is None
        if not self.lockstep:
            import mink  # noqa: F401
            import daqp  # noqa: F401
            if plain:
                hw.capture = rec.enter_context(realtime.Capture(hw.sim, hw.cameras))
                rec.defer_video()
            else:
                hw.sim.camera.capture()
        elif (plain and os.getenv("EOW_PIPELINE_VIDEO") == "1" and sys.platform == "linux"
              and os.getenv("MUJOCO_GL") == "osmesa" and os.getenv("LP_NUM_THREADS") == "1"):
            rec.pipeline_video()

    def step(self):
        tick, cfg, hw = self.tick, self.cfg, self.hw
        if not self.lockstep:
            self.keep_time()
        decides = tick % cfg["decision_ticks"] == 0 or tick % cfg["camera_ticks"] == 0
        starting = due(self.waiting, tick, hw.begun)
        # Complete an earlier camera packet before any new observation.
        # Its scene, telemetry and receipts were frozen at capture_tick.
        if self.in_flight is not None and (
                hw.capture.ready() or tick == self.end or decides or starting):
            yield self.deliver(self.in_flight)
            self.in_flight = None
        news = self.advance_schedule(starting)
        self.checker.sample(tick)
        if tick:
            self.rec.sample(tick)
        observe = tick < self.end and (news or decides)
        if observe:
            packet = self.observe()
            if hw.capture and packet.sensors.images and not self.pending and tick:
                self.in_flight = packet
            else:
                yield self.deliver(packet)
        if tick < self.end and (observe or not self.lockstep):
            self.take_commands()
        hw.apply(tick, self.faults)
        for receipt in hw.receipts:
            if receipt.tick == tick:
                self.rec.log("commands", tick, receipt=MessageToDict(receipt))
        if tick == self.end:
            return
        hw.sim.step()
        if hw.sim.data.warning.number.any():
            raise RuntimeError("simulation warning")

    def keep_time(self):
        """Wait for the wall clock and remember how far the simulation ever fell behind it."""
        target = self.start + self.tick/self.cfg["physics_hz"]
        remaining = target-time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        lag = time.monotonic()-target
        if self.lag <= self.lag_limit < lag:
            console.say(f"This computer is too slow for real time: {lag*1000:.0f} ms late at {target-self.start:.2f} s, "
                        f"{self.lag_limit*1000:g} ms allowed. The run is invalid.", "yellow", stderr=True)
        self.lag = max(self.lag, lag)

    def advance_schedule(self, starting):
        """End and start what the episode plans for this tick. True if the robot has to hear of it."""
        tick, news = self.tick, False
        for fault in self.faults[:]:
            if tick == fault["until_tick"]:
                self.rec.log("events", tick, restored=fault["seq"])
                self.faults.remove(fault)
        for event in starting:
            self.checker.event(event)
            self.rec.log("events", tick, effective=event)
            if event["op"] == "light":
                self.hw.sim.light.set(**event["light"])
            elif event["op"] == "fault":
                self.faults.append(event)
            else:
                self.revisions[event["task"]] = event["rev"]
            if self.checker.outcomes[event["seq"]]["ack_required"]:
                self.pending[event["seq"]] = pb.TaskEvent(
                    event_id=event["seq"], effective_tick=event["tick"], op=event["op"],
                    task=event.get("task", ""), revision=event.get("rev", 0),
                    text=event.get("text", ""), deadline_tick=self.end,
                    device=event.get("device", ""), mode=event.get("mode", ""))
                if self.hw.sim.window and event.get("text"):
                    self.hw.sim.window.say(task=event["text"])
                news = True
        return news

    def observe(self):
        packet = self.output(sensors=self.hw.sensors(self.tick, self.faults),
                             events=list(self.pending.values()), receipts=self.hw.receipts)
        self.hw.receipts.clear()
        if self.pending:
            self.rec.log("events", self.tick, delivered=list(self.pending))
        return packet

    def output(self, **fields):
        self.sent += 1
        header = pb.Header(episode_id=self.episode_id, epoch=self.epoch, sim_tick=self.tick,
                           stream_seq=self.sent)
        return pb.Output(header=header, **fields)

    def deliver(self, packet):
        hw, rec, frame = self.hw, self.rec, packet.sensors
        frame.delivery_tick = self.tick
        if hw.capture and frame.images:
            hw.capture.finish(frame)
            hw.pictures.update({i.calibration.name: i for i in frame.images if i.valid})
        if rec.collection:
            rec.collection.frame = frame
        rec.log("sensors", self.tick, capture=frame.capture_tick, delivery=self.tick,
                images={i.calibration.name: i.valid for i in frame.images},
                sha256=sha256(frame.SerializeToString(deterministic=True)).hexdigest())
        if frame.images and not self.lockstep:
            delay = time.monotonic() - self.start - frame.capture_tick/self.cfg["physics_hz"]
            self.frame_delay = max(self.frame_delay, delay)
        return packet

    def _arrived(self, timeout):
        """The next message. While the robot waits for it, the window follows the person's view."""
        window = self.hw.sim.window
        while window and timeout:
            try:
                return self.inbox.get(timeout=.03)
            except Empty:
                window.idle()
                if (timeout := timeout-.03) <= 0:
                    raise
        return self.inbox.get(timeout=timeout)

    def receive(self, wait):
        """The next message of the client, or None. A message has to answer something already sent."""
        try:
            msg = self._arrived(self.timeout if wait else 0)
        except Empty:
            if wait:
                raise TimeoutError("response watchdog expired") from None
            return None
        if msg is None:
            raise ConnectionError("submission disconnected")
        h = msg.header
        issued = self.sent - int(self.in_flight is not None)
        if (h.episode_id != self.episode_id or h.epoch != self.epoch
                or h.stream_seq != self.expected or h.stream_seq > issued
                or h.sim_tick > self.tick or (wait and h.sim_tick != self.tick)):
            raise ValueError("out of order or stale response")
        self.expected += 1
        return msg

    def take_commands(self):
        """One answer per observation in lockstep. Whatever has arrived by now in real time."""
        while (msg := self.receive(self.lockstep)) is not None:
            for ack in msg.acks:
                if self.checker.ack(ack.event_id, self.tick):
                    self.pending.pop(ack.event_id, None)
                    self.rec.log("events", self.tick, ack=ack.event_id)
            for claim in msg.claims:
                valid = self.revisions.get(claim.task) == claim.revision and claim.state in _CLAIMS
                self.rec.log("events", self.tick, claim=MessageToDict(claim), valid=valid)
            if msg.commands and self.hw.sim.window:
                self.hw.sim.window.say(action=". ".join(map(describe, msg.commands)))
            for cmd in msg.commands:
                self.rec.log("commands", self.tick, command=MessageToDict(cmd))
                self.hw.submit(cmd, self.tick, self.faults)
            if self.lockstep:
                break

    def result(self):
        result = self.checker.verdict()
        if missed := [e["seq"] for e in self.waiting if e["op"] != "fault"]:
            result.update(success=False, missed=missed)
        elapsed = time.monotonic()-self.start
        if not self.lockstep:
            self.lag = max(self.lag, elapsed - self.end/self.cfg["physics_hz"])
        result.update(clock=self.clock, elapsed_s=elapsed, max_lag_s=self.lag)
        if self.rec.video_plane is not None:
            result["pipeline_video"] = True
        if not self.lockstep:
            result.update(lag_limit_s=self.lag_limit, max_frame_delay_s=self.frame_delay)
            if self.lag > self.lag_limit:
                result.update(invalid="worker clock overrun", success=False)
        return result
