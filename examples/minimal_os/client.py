"""Fixed-layout Panda and TIAGo adapter. Only the public bindings and gRPC are required."""
import asyncio
import sys

import grpc

from embodiedosworld.connect import world_pb2 as pb, world_pb2_grpc as rpc

# Known cup axis and table height in each robot's initial base frame.
STATIONS = {"panda": (.46, 0, .05), "tiago": (.57, -.2, .55)}


async def plan(event):
    # Stand in for a cancelable model request. Never block the stream reader.
    while True:
        await asyncio.sleep(.300)
        print("Still planning", event.task, event.revision)


async def run(address):
    seen, jobs, moves = set(), {}, {}
    options = [("grpc.max_receive_message_length", 8 << 20)]
    async with grpc.aio.insecure_channel(address, options=options) as channel:
        stream = rpc.WorldStub(channel).Run(timeout=120, wait_for_ready=True)
        try:
            async for packet in stream:
                tick = packet.header.sim_tick
                for r in packet.receipts:
                    print("Receipt", r.tick, r.id, r.state, r.reason, "delivered", tick)
                if packet.finished:
                    return
                reply = pb.Input(header=packet.header)
                if packet.HasField("hello"):
                    h = packet.hello
                    if h.protocol != "embodiedosworld.v1" or h.profile.robot not in STATIONS:
                        raise ValueError("Expected v1 Panda or TIAGo")
                    x, y, table = STATIONS[h.profile.robot]
                    reply.ready.CopyFrom(pb.Ready(protocol=h.protocol, profile_sha256=h.profile_sha256))
                    lead = h.profile.decision_ticks if h.clock == "realtime" else 0
                for e in packet.events:
                    reply.acks.add(event_id=e.event_id)
                    if e.event_id in seen:
                        continue
                    seen.add(e.event_id)
                    print(tick, e.op, e.task, e.revision, e.text)
                    if e.task in jobs:
                        jobs.pop(e.task).cancel()
                    moves.pop(e.task, None)
                    if e.op == "replace" and "lift the orange cup" in e.text:
                        # Use the known lift skill immediately instead of the planner.
                        moves[e.task] = [(tick, "reach", table+.046), (tick+1000, "close", None),
                                         (tick+1400, "lift", table+.146)]
                    elif e.op in ("add", "replace"):
                        jobs[e.task] = asyncio.create_task(plan(e))
                for image in packet.sensors.images:
                    if not image.valid:
                        print(packet.sensors.capture_tick, image.calibration.name, "missing")
                for actions in moves.values():
                    if actions and tick >= actions[0][0]:
                        _, name, z = actions.pop(0)
                        target = packet.sensors.delivery_tick + lead
                        cmd = reply.commands.add(id=name, target_tick=target, expiry_tick=h.end_tick)
                        if z is None:
                            cmd.gripper.force_n = 14
                        else:
                            cmd.tcp.pose.xyz_m.extend([x, y, z])
                            cmd.tcp.pose.wxyz.extend(packet.sensors.tcp.wxyz)
                            cmd.tcp.speed_m_s = .24
                await stream.write(reply)
            raise ConnectionError("Stream ended without finished")
        finally:
            for job in jobs.values():
                job.cancel()
            await asyncio.gather(*jobs.values(), return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1:50051"))
