"""Fixed-layout Panda script. Imports only the public wire contract."""
import argparse
from queue import Queue

import grpc

from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc


def run(address, noop=False):
    replies = Queue()
    start = None
    actions = []
    with grpc.insecure_channel(address, options=[("grpc.max_receive_message_length", 8 << 20)]) as channel:
        stream = rpc.WorldStub(channel).Run(iter(replies.get, None), wait_for_ready=True, timeout=600)
        try:
            for packet in stream:
                tick = packet.header.sim_tick
                for r in packet.receipts:
                    print(r.tick, r.id, r.state, r.reason, flush=True)
                if packet.finished:
                    print("Finished", tick)
                    return
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    h = packet.hello
                    if h.profile.robot != "panda" or h.protocol != "embodiedosworld.v1":
                        raise ValueError("This script expects the v1 Panda profile")
                    reply.ready.CopyFrom(pb.Ready(protocol=h.protocol, profile_sha256=h.profile_sha256))
                    end = h.end_tick
                    lead = 0 if h.clock == "lockstep" else h.profile.decision_ticks
                for e in packet.events:
                    print(tick, e.op, e.text, flush=True)
                    reply.acks.add(event_id=e.event_id)
                    if e.task:
                        reply.claims.add(task=e.task, revision=e.revision,
                                         state="canceled" if e.op == "cancel" else "running")
                    if e.op == "replace" and "lift the orange cup" in e.text and not noop:
                        start = tick
                        actions = [(0, "reach", .096), (1000, "close", None), (1400, "lift", .196)]
                for image in packet.sensors.images:
                    if not image.valid:
                        print(tick, image.calibration.name, "missing", flush=True)
                if actions and tick-start >= actions[0][0]:
                    _, name, height = actions.pop(0)
                    target = packet.sensors.delivery_tick + lead
                    cmd = reply.commands.add(id=name, target_tick=target, expiry_tick=end)
                    if height is None:
                        cmd.gripper.force_n = 14
                    else:
                        cmd.tcp.speed_m_s = .24
                        cmd.tcp.pose.xyz_m.extend([.46, 0, height])
                        cmd.tcp.pose.wxyz.extend(packet.sensors.tcp.wxyz)
                if start is not None and tick == start+2250 and .05 < packet.sensors.width_m < .07:
                    reply.claims.add(task="A", revision=2, state="completed")
                replies.put(reply)
        finally:
            replies.put(None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--address", default="127.0.0.1:50051")
    parser.add_argument("--noop", action="store_true")
    args = parser.parse_args()
    run(args.address, args.noop)
