"""EmbodiedOSWorld simulator."""
import os as _os
import sys as _sys

# Apply explicit profiles before MuJoCo (including standalone SDK callers).
_profile = _os.getenv("EOW_RENDER_PROFILE")
if _profile == "nogpu":
    if _sys.platform == "linux":
        _os.environ["MUJOCO_GL"] = "osmesa"
    elif _sys.platform == "win32":
        _os.environ["MUJOCO_GL"] = "wgl"
        _os.environ["GALLIUM_DRIVER"] = "llvmpipe"
    elif _sys.platform == "darwin":
        _os.environ["MUJOCO_GL"] = "cgl"
elif _profile in ("gpu-fast", "gpu-pbr") and _sys.platform == "linux":
    _os.environ["MUJOCO_GL"] = "egl"
    _os.environ.setdefault("EGL_PLATFORM", "surfaceless")
elif _profile != "realtime-rt" and _sys.platform.startswith("linux") and not _os.getenv("DISPLAY"):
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
