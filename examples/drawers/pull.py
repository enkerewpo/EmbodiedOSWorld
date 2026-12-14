"""TIAGo takes the top drawer by its handle, backs away and so pulls it open."""

AHEAD = (.5, .5, .5, .5)     # the hand points ahead, and its fingers close from above and below
HANDLE = (-.277, 0, 0)       # from the middle of the cabinet to the bar


def solve(sim, where):
    handle = where("drawer.n.01_1") + HANDLE
    sim.gripper.open()
    sim.arm.move_tcp(handle - [.15, 0, 0], AHEAD)
    sim.arm.move_tcp(handle, AHEAD, speed=.1)
    if not sim.gripper.close(force=30):
        raise RuntimeError("missed the handle")
    sim.base.set_velocity(-.1, 0)
    sim.step(3100)
    sim.base.stop()
    sim.step(200)
    sim.gripper.open()
