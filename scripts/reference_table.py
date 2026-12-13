"""Contact-driven tabletop motions for the legacy kitchen start pose."""
import mujoco as mj
import numpy as np


def _rotate(quat, axis, degrees):
    """Rotate the wrist around a world axis, using scalar-first quaternions."""
    half = np.deg2rad(degrees) / 2
    rotation = np.zeros(4)
    rotation[0], rotation[axis + 1] = np.cos(half), np.sin(half)
    result = np.empty(4)
    mj.mju_mulQuat(result, rotation, quat)
    return result


def run(sim, task, *, item=None):
    """Run after settling. The caller schedules the lift and its final hold.

    For the in_bowl negative control, pass item="mug" to place the wrong vessel.
    """
    if task not in ("move_mug", "lift_cup", "pour_water", "in_bowl"):
        raise ValueError(f"Unknown tabletop task {task}")
    if item is not None and (task != "in_bowl" or item not in ("cup", "mug")):
        raise ValueError("Only in_bowl accepts a cup or mug override")

    mug = task == "move_mug" or item == "mug"
    station = np.array(sim.robot.station)
    source = station + [-.11, .11, 0] if mug else station
    bowl = station + [.02, .235, 0]
    arm = sim.arm
    quat = arm.get_tcp_pose()[1]
    mobile = sim.base is not None
    if mobile and task == "pour_water":
        # Align the jaws with the world X axis before tipping the cup.
        quat = _rotate(quat, 2, 90)
    if task == "lift_cup" and sim.domain:
        source = station.copy()
        source[:2] = sim.data.body("cup").xpos[:2]
        arm.move_tcp(source + [0, 0, .145], quat, speed=.60)
    if mug or (mobile and task == "pour_water"):
        arm.move_tcp(source + [0, 0, .16], quat, speed=.32)
    # Slow down over the wider mug so both pads clear the rim.
    arm.move_tcp(source + [0, 0, .046], quat, speed=.13 if mug else (.25 if sim.domain else .32))
    sim.gripper.close(18)
    arm.move_tcp(source + [0, 0, .195], quat, speed=.42 if sim.domain else .28)
    if task == "lift_cup":
        return
    if task == "pour_water":
        # Approach from opposite sides to stay within each wrist's range.
        side = 1 if mobile else -1
        target = bowl + [0, side * .065, .225]
        arm.move_tcp(target, quat, speed=.32)
        for angle in (85, 113):
            arm.move_tcp(target, _rotate(quat, 0, side * angle))
        sim.step(800)
        return

    if task == "move_mug":
        target = bowl + [-.095, -.103, 0]
        height = .051
    else:
        target = bowl
        height = .082
    arm.move_tcp(target + [0, 0, .18], quat, speed=.32)
    arm.move_tcp(target + [0, 0, height], quat, speed=.32)
    sim.gripper.open()
    arm.move_tcp(target + [0, 0, .18], quat, speed=.32)
    sim.step(500)
