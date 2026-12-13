"""Reachable two-drawer station and contact-driven motions for the kitchen."""
import mujoco as mj
import numpy as np


# World position of the closed top handle. Both cases move together, so a
# wrong-drawer trial starts from exactly the same scene as the nominal trial.
_TOP = {"panda": (.42, -.56, .615), "tiago": (.50, -.80, 1.08)}
_PITCH = .30
_FRONT = .39425  # Case origin to bar centre in kitchen._drawers.
_GRASP = (2**-.5, 2**-.5, 0., 0.)  # Approach along -Y, close vertically.

# TIAGo joint poses 10 cm in front of each bar. These elbow configurations
# keep the wrist clear of the forearm throughout the subsequent straight pull.
_TIAGO_APPROACH = {
    False: (1.0420, .8672, .8, 1.1190, .2804, -.3457, .2160),
    True: (1.0776, .3436, .8, 1.3568, -.5077, -.6082, 1.4897),
}


def _handle(sim, bottom):
    return np.array(_TOP[sim.robot.hand]) - [0, 0, _PITCH if bottom else 0]


def setup(sim, bottom=False):
    """Mount the fixed cases at the side of the station before settling."""
    if sim.data.time != 0:
        raise ValueError("Set up the drawer station before stepping the simulation")
    # Preserve the same world-space grasp target if the case depth changes.
    drawer = sim.model.body("drawer_top")
    front = _FRONT
    for i in range(drawer.geomadr[0], drawer.geomadr[0]+drawer.geomnum[0]):
        bar = sim.model.geom(i)
        if bar.name.startswith("fixture:brass:"):
            front = -bar.pos[1]
            break
    for lower, name in enumerate(("drawer_top_case", "drawer_bottom_case")):
        case = sim.model.body(name)
        case.pos[:] = _handle(sim, lower) - [0, front, 0]
        case.quat[:] = (0, 0, 0, 1)  # Face +Y, towards the robot.
    mj.mj_forward(sim.model, sim.data)


def open_drawer(sim, bottom=False):
    """Grasp the selected bar and hold the drawer open for evaluation."""
    handle = _handle(sim, bottom)
    if sim.robot.hand == "tiago":
        sim.arm.move_joints(_TIAGO_APPROACH[bottom], speed=1.3)
    else:
        sim.arm.move_tcp(handle + [0, .10, 0], _GRASP, speed=.25)
    sim.arm.move_tcp(handle, _GRASP, speed=.25)
    sim.gripper.close(20)
    sim.arm.move_tcp(handle + [0, .365, 0], _GRASP, speed=.25)


def close_drawer(sim, bottom=False):
    """Reverse the pull after cancellation, release the bar and back away."""
    handle = _handle(sim, bottom)
    sim.arm.move_tcp(handle, _GRASP, speed=.25)
    sim.gripper.open()
    sim.arm.move_tcp(handle + [0, .10, 0], _GRASP, speed=.25)
