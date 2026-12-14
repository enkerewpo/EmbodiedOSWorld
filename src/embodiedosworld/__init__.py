"""EmbodiedOSWorld simulator."""
import os as _os
import sys as _sys

if _sys.platform.startswith("linux") and not _os.getenv("DISPLAY"):
    # MuJoCo chooses its classic GL context at import time.
    from ctypes.util import find_library as _find
    _os.environ.setdefault("MUJOCO_GL", "egl" if _find("EGL") else "osmesa")
    _os.environ.setdefault("EGL_PLATFORM", "surfaceless")

SCENES = ("apartment", "patio", "connected")


def __getattr__(name):
    # Loaded on use, because the simulator takes a second to import and a trial does not have it.
    if name in ("Robot", "RobotError", "NewMessage", "Picture"):
        from . import robot
        return getattr(robot, name)
    if name == "Simulation":
        from .simulation import Simulation
        return Simulation
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
