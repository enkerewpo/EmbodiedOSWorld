"""Scheduled hardware faults. A new fault is one entry in FAULTS."""
import math
from typing import Callable, NamedTuple

import numpy as np


class Fault(NamedTuple):
    """The hooks run while the fault is active. Each one is optional."""
    devices: tuple[str, ...]
    valid: Callable = lambda event: True  # checks the event's own fields
    picture: Callable | None = None  # last picture -> what the camera sends, or None for nothing
    delay: Callable | None = None  # event -> ticks added to the start of a new command
    tick: Callable | None = None  # (hardware, event), before the commands of every tick


def _drift(hw, event):
    yaw = hw.sim.base.get_odometry()[2]
    step = event["drift_m_s"]*hw.sim.model.opt.timestep
    hw.slip += step*np.cos(yaw), step*np.sin(yaw), 0


def _late(name):
    """Keep the receiver without satellites or corrections until the fault ends."""
    return lambda hw, event: setattr(hw.sim.gnss, name, hw.sim.data.time+2*hw.sim.model.opt.timestep)


_CAMERAS = ("external", "wrist", "head")
FAULTS = {
    "drop_frames": Fault(_CAMERAS, picture=lambda last: None),
    # There is no picture before tick 0 to repeat.
    "freeze": Fault(_CAMERAS, lambda e: e["tick"] > 0, picture=lambda last: last),
    "delay": Fault(("base",), lambda e: type(e["delay_ticks"]) is int and e["delay_ticks"] > 0,
                   delay=lambda e: e["delay_ticks"]),
    "stall": Fault(("base", "arm", "gripper"), tick=lambda hw, e: hw.stall(e["device"])),
    "drift": Fault(("odometry",), lambda e: (type(e["drift_m_s"]) in (int, float)
                                             and 0 < abs(e["drift_m_s"]) < math.inf), tick=_drift),
    "jam": Fault(("gnss",), tick=_late("sky_from")),
    "no_corrections": Fault(("gnss",), tick=_late("corrections_from")),
}
