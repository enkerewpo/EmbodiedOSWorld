"""Keyboard or gamepad control over a public lockstep World stream."""
import argparse
from queue import Queue

import grpc

from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc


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


def run(address, gamepad):
    import pygame as pg
    pg.init()
    pad = pg.joystick.Joystick(0) if gamepad else None
    window = pg.display.set_mode((1280, 520))
    pg.display.set_caption("EmbodiedOSWorld")
    font = pg.font.Font(None, 24)
    clock = pg.time.Clock()
    replies = Queue()
    label = "Waiting for a task"
    options = [("grpc.max_receive_message_length", 8 << 20)]
    with grpc.insecure_channel(address, options=options) as channel:
        stream = rpc.WorldStub(channel).Run(iter(replies.get, None), wait_for_ready=True)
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
                else:
                    for event in pg.event.get():
                        if event.type == pg.QUIT:
                            return
                    for event in packet.events:
                        reply.acks.add(event_id=event.event_id)
                        label = f"{event.op} {event.task} v{event.revision}  {event.text}"
                    for i, image in enumerate(packet.sensors.images):
                        rect = (640*i, 0, 640, 480)
                        window.fill("black", rect)
                        if image.valid:
                            window.blit(pg.image.frombytes(image.rgb8, rect[2:], "RGB"), rect)
                    tick = packet.header.sim_tick
                    window.fill("black", (0, 480, 1280, 40))
                    window.blit(font.render(f"{tick} ms   {label}", True, "white"), (10, 490))
                    pg.display.flip()
                    if tick % hello.profile.decision_ticks == 0:
                        command(reply, packet, hello, *inputs(pg, pad))
                        clock.tick(hello.profile.physics_hz / hello.profile.decision_ticks)
                replies.put(reply)
        finally:
            replies.put(None)
            pg.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default="127.0.0.1:50051")
    parser.add_argument("--gamepad", action="store_true")
    args = parser.parse_args()
    run(args.address, args.gamepad)
