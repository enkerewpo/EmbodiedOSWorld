"""Drive the robot of an episode with the keyboard or a gamepad."""
import argparse
import json
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
import sys
from threading import Thread
import time

import grpc

from embodiedosworld import console
from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc


SHORT = [("W A S D", "hand"), ("R F", "hand up, down"), ("arrows", "drive"), ("O C", "open, close the hand")]


def command(reply, packet, hello, axes, grip):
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
        twist.linear_m_s = forward * min(.25, profile.max_linear_m_s)
        twist.angular_rad_s = yaw * min(.6, profile.max_angular_rad_s)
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


def inputs(pg, pad):
    keys = pg.key.get_pressed()
    if pad is None:
        def pair(a, b):
            return int(keys[a]) - int(keys[b])
        axes = [pair(pg.K_w, pg.K_s), pair(pg.K_a, pg.K_d), pair(pg.K_r, pg.K_f),
                pair(pg.K_UP, pg.K_DOWN), pair(pg.K_LEFT, pg.K_RIGHT)]
        return axes, True if keys[pg.K_o] else False if keys[pg.K_c] else None

    def axis(i):
        value = -pad.get_axis(i)
        return value if abs(value) > .15 else 0.
    axes = [axis(1), axis(0), pad.get_button(5)-pad.get_button(4), axis(3), axis(2)]
    return axes, True if pad.get_button(0) else False if pad.get_button(1) else None


def run(address, gamepad, log=None):
    import pygame as pg
    pg.init()
    pad = pg.joystick.Joystick(0) if gamepad else None
    window = pg.display.set_mode((1280, 550))
    pg.display.set_caption("EmbodiedOSWorld")
    font, large = pg.font.Font(None, 24), pg.font.Font(None, 44)
    clock = pg.time.Clock()
    replies, packets = Queue(), Queue()
    keys = "    ".join(f"{key}: {what}" for key, what in SHORT)

    def closed():
        return any(event.type == pg.QUIT for event in pg.event.get())

    def arriving(stream):
        """The packets. Keeps the window alive and says why it is empty while the scene is built."""
        def read():
            try:
                for packet in stream:
                    packets.put(packet)
            except grpc.RpcError as exc:
                packets.put(exc)
            packets.put(None)

        Thread(target=read, daemon=True).start()
        started, shown = time.monotonic(), False
        while True:
            try:
                packet = packets.get(timeout=.1)
            except Empty:
                if closed():
                    return
                if not shown:
                    window.fill("black")
                    lines = [line for line in log.read_text(encoding="utf-8").splitlines()
                             if line.startswith("Download")] if log else []
                    text = "Building the scene, up to a minute"
                    if lines and lines[-1].startswith("Downloading"):
                        text = lines[-1]
                        if amount := re.search(r"([\d.]+) of ([\d.]+) MB", text):
                            part = min(1., float(amount[1])/float(amount[2]))
                            window.fill("gray25", (60, 160, 800, 12))
                            window.fill("white", (60, 160, 800*part, 12))
                    text += f" ...  {time.monotonic()-started:.0f} s"
                    window.blit(large.render(text, True, "white"), (60, 200))
                    window.blit(font.render(keys, True, "gray"), (60, 260))
                    pg.display.flip()
                continue
            if packet is None:
                return
            if isinstance(packet, grpc.RpcError):
                raise packet
            shown = shown or bool(packet.sensors.images)
            yield packet
            if closed():
                return

    label = "Waiting for a task"
    options = [("grpc.max_receive_message_length", 8 << 20)]
    with grpc.insecure_channel(address, options=options) as channel:
        stream = rpc.WorldStub(channel).Run(iter(replies.get, None), wait_for_ready=True)
        try:
            for packet in arriving(stream):
                if packet.finished:
                    return
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    hello = packet.hello
                    if hello.clock != "lockstep" or hello.protocol != "embodiedosworld.v1":
                        raise ValueError("Expected lockstep v1 stream")
                    reply.ready.CopyFrom(pb.Ready(protocol=hello.protocol,
                                                  profile_sha256=hello.profile_sha256))
                else:
                    for event in packet.events:
                        reply.acks.add(event_id=event.event_id)
                        label = f"{event.op} {event.task} v{event.revision}  {event.text}"
                    for i, image in enumerate(packet.sensors.images):
                        rect = (640*i, 0, 640, 480)
                        window.fill("black", rect)
                        if image.valid:
                            window.blit(pg.image.frombytes(image.rgb8, rect[2:], "RGB"), rect)
                    tick = packet.header.sim_tick
                    window.fill("black", (0, 480, 1280, 70))
                    window.blit(font.render(f"{tick/1000:.1f} s   {label}", True, "white"), (10, 490))
                    window.blit(font.render(keys, True, "gray"), (10, 520))
                    pg.display.flip()
                    if tick % hello.profile.decision_ticks == 0:
                        command(reply, packet, hello, *inputs(pg, pad))
                        clock.tick(hello.profile.physics_hz / hello.profile.decision_ticks)
                replies.put(reply)
        finally:
            replies.put(None)
            pg.quit()


KEYS = [("W S", "move the hand forward and back"), ("A D", "move the hand left and right"),
        ("R F", "move the hand up and down"), ("arrow keys", "drive and turn a mobile robot"),
        ("O C", "open and close the hand"), ("close the window", "stop")]


def simulate(episode, gamepad):
    """Start the simulator for this episode, drive, and report."""
    output = Path("out", time.strftime("drive-%Y%m%d-%H%M%S"))
    output.parent.mkdir(exist_ok=True)
    log = output.with_suffix(".log")
    with log.open("w") as messages, subprocess.Popen(
            [sys.executable, "-m", "embodiedosworld.cli", "serve", str(episode), str(output), "--source", "teleop",
             "--port", "0", "--json"], stdout=subprocess.PIPE, stderr=messages, text=True) as worker:
        with console.working("Starting the simulator"):
            first = worker.stdout.readline()
        if not first:
            return console.fail(console.Problem("The simulator did not start", "Read the last lines of the log.", [log]))
        console.say("Click the window, then use the keys.", "bold")
        console.rows(KEYS)
        try:
            run(json.loads(first)["address"], gamepad, log)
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
