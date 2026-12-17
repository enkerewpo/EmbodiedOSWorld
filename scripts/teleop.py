"""Drive the robot of an episode with the keyboard or a gamepad."""
import argparse
import json
import os
from pathlib import Path
from queue import Queue
import re
import subprocess
import sys
from threading import Event, Thread
import time

import grpc

from embodiedosworld import console
from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc
from embodiedosworld.panel import KEYS, Panel


def command(reply, packet, hello, axes, grip, speed=.5):
    """Turn normalized axes and an optional open/close request into device commands."""
    tick = packet.header.sim_tick
    profile = hello.profile
    seconds = profile.decision_ticks / profile.physics_hz
    expiry = min(hello.end_tick, tick + profile.decision_ticks)

    def add(name):
        return reply.commands.add(id=f"{name}-{tick}", target_tick=tick, expiry_tick=expiry)

    x, y, z, forward, yaw = axes
    if profile.max_linear_m_s:
        twist = add("drive").base
        twist.linear_m_s = forward * min(speed, profile.max_linear_m_s)
        twist.angular_rad_s = yaw * min(2*speed, profile.max_angular_rad_s)
    if any((x, y, z)) and not (forward or yaw):
        current = packet.sensors.tcp
        tcp = add("reach").tcp
        tcp.speed_m_s = .3
        tcp.pose.xyz_m.extend(p + .12 * seconds * d for p, d in zip(current.xyz_m, (x, y, z)))
        tcp.pose.wxyz.extend(current.wxyz)
    if grip is not None:
        jaw = add("grip").gripper
        jaw.width_m = profile.max_width_m if grip else 0.
        jaw.force_n = 18.


def drive(address, panel):
    """Answer every packet with what the person does. Runs beside the window."""
    options = [("grpc.max_receive_message_length", 8 << 20)]
    replies, shown, due = Queue(), False, 0.
    with grpc.insecure_channel(address, options=options) as channel:
        stream = rpc.WorldStub(channel).Run(iter(replies.get, None), wait_for_ready=True)
        Thread(target=lambda: (panel.over.wait(), stream.cancel()), daemon=True).start()
        try:
            for packet in stream:
                if packet.finished:
                    return
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    hello = packet.hello
                    if hello.clock != "lockstep" or hello.protocol != "embodiedosworld.v1":
                        raise ValueError("Expected lockstep v1 stream")
                    reply.ready.CopyFrom(pb.Ready(protocol=hello.protocol,
                                                  profile_sha256=hello.profile_sha256))
                    panel.receive(cameras=[camera.name for camera in hello.profile.cameras])
                    replies.put(reply)
                    continue
                for event in packet.events:
                    reply.acks.add(event_id=event.event_id)
                    if event.text:
                        panel.receive(task=event.text)
                shown = shown or bool(packet.sensors.images)
                panel.receive(pictures={image.calibration.name: (image.rgb8, 640, 480)
                                        for image in packet.sensors.images if image.valid},
                              state=state(packet, hello.profile) if shown else None)
                if packet.header.sim_tick % hello.profile.decision_ticks == 0:
                    while panel.paused and not panel.closed:
                        time.sleep(.01)
                    command(reply, packet, hello, panel.axes, panel.grip, panel.speed)
                    time.sleep(max(0., due-time.monotonic()))
                    due = max(due, time.monotonic()-.1)+hello.profile.decision_ticks/hello.profile.physics_hz
                replies.put(reply)
        except grpc.RpcError:
            if not panel.over.is_set():
                raise
        finally:
            replies.put(None)


def state(packet, profile):
    """The numbers that the panel shows."""
    sensors, numbers = packet.sensors, dict(time=packet.header.sim_tick/1000)
    if sensors.position_rad:
        numbers.update(joints=list(sensors.position_rad), hand=list(sensors.tcp.xyz_m))
    if profile.max_width_m:
        numbers["gripper"] = sensors.width_m
    if profile.max_linear_m_s:
        numbers["base"] = [sensors.odometry.linear_m_s, sensors.odometry.angular_rad_s]
    return numbers


def progress(panel, log):
    """Say why there is no picture yet. The simulator writes it to its log."""
    while panel.waiting and not panel.closed:
        lines = [line for line in log.read_text(encoding="utf-8").splitlines() if line.startswith(("Download", "Building"))]
        text, part = lines[-1] if lines else "Starting the simulator", None
        if amount := re.search(r"([\d.]+) of ([\d.]+) MB", text):
            part = min(1., float(amount[1])/float(amount[2]))
        elif percent := re.search(r"(\d+) %", text):
            text, part = "Building the scene", int(percent[1])/100
        panel.receive(waiting=text, part=part)
        time.sleep(.1)


def run(address, gamepad, log=None, wishes=None):
    """Show the window and drive until the person quits or the episode ends. False if there was no picture yet."""
    def control(**wish):
        if wishes:
            try:
                print(json.dumps(wish), file=wishes, flush=True)
            except OSError:
                pass

    panel, failed = Panel(control, driving=True, gamepad=gamepad), []
    panel.over = Event()

    def work():
        try:
            drive(address, panel)
        except (grpc.RpcError, ValueError) as exc:
            failed.append(exc)
        panel.close()

    threads = [Thread(target=work)]
    if log:
        threads.append(Thread(target=progress, args=(panel, log), daemon=True))
    for thread in threads:
        thread.start()
    try:
        panel.run()
    finally:
        panel.closed = True
        panel.over.set()
        threads[0].join()
    if failed:
        raise failed[0]
    return not panel.waiting


def simulate(episode, gamepad):
    """Start the simulator for this episode, drive, and report."""
    output = Path("out", time.strftime("drive-%Y%m%d-%H%M%S"))
    output.parent.mkdir(exist_ok=True)
    log = output.with_suffix(".log")
    with log.open("w") as messages, subprocess.Popen(
            [sys.executable, "-m", "embodiedosworld.cli", "serve", str(episode), str(output), "--source", "teleop",
             "--port", "0", "--json"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=messages, text=True,
            env={"EOW_RENDER_QUALITY": "fast", **os.environ}) as worker:
        with console.working("Starting the simulator"):
            first = worker.stdout.readline()
        if not first:
            return console.fail(console.Problem("The simulator did not start", "Read the last lines of the log.", [log]))
        console.say("Click the window, then use the keys.", "bold")
        console.rows(KEYS)
        try:
            if not run(json.loads(first)["address"], gamepad, log, worker.stdin):
                worker.terminate()  # It would finish the scene first.
        except KeyboardInterrupt:
            pass  # Ctrl+C in the terminal stops, like Esc in the window.
        finally:
            try:
                last = worker.communicate(timeout=30)[0]
            except subprocess.TimeoutExpired:
                worker.terminate()
                last = ""
    if '"timeline"' in last:
        from embodiedosworld.episodes import verdict
        verdict.show(json.loads(last))
    else:
        console.say(f"\nStopped before the end of the episode, so there is no score. Files are in {output}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    place = parser.add_mutually_exclusive_group()
    place.add_argument("--episode", type=Path, help="start the simulator with this episode file and drive in it")
    place.add_argument("--address", default="127.0.0.1:50051", help="of a running `eow serve`")
    parser.add_argument("--gamepad", action="store_true")
    args = parser.parse_args()
    if args.episode:
        sys.exit(simulate(args.episode, args.gamepad))
    run(args.address, args.gamepad)
