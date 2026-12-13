"""Put both blocks into the basket. The mug stays where it is."""


def solve(sim, where):
    down = sim.arm.get_tcp_pose()[1]
    basket = where("basket.n.01_1")
    for name, side in (("block.n.01_1", -.04), ("block.n.01_2", .04)):
        block = where(name)
        goal = basket + [side, 0, 0]
        sim.gripper.open()
        sim.arm.move_tcp(block + [0, 0, .15], down)
        sim.arm.move_tcp(block, down)
        sim.gripper.close()
        sim.arm.move_tcp(block + [0, 0, .25], down)
        sim.arm.move_tcp(goal + [0, 0, .25], down)
        sim.arm.move_tcp(goal + [0, 0, .12], down)
        sim.gripper.open()
        sim.arm.move_tcp(goal + [0, 0, .25], down)
    sim.step(300)
