"""EmbodiedOSWorld simulator."""
import os as _os
import sys as _sys

def _software_threads():
    try:
        cpus = len(_os.sched_getaffinity(0))
    except (AttributeError, OSError):
        count = getattr(_os, "process_cpu_count", _os.cpu_count)
        cpus = count() or 1
    return max(1, min(8, cpus - 1))


def _load_osmesa():
    # PyOpenGL shares the symbols of OSMesa with the whole process. They replace those of lavapipe, which is
    # Mesa too, and the driver crashes.
    import ctypes
    from unittest.mock import patch
    _os.environ["PYOPENGL_PLATFORM"] = "osmesa"
    with patch.object(ctypes, "RTLD_GLOBAL", ctypes.RTLD_LOCAL):
        try:
            import OpenGL.platform  # noqa: F401
        except ImportError:
            pass  # MuJoCo reports the missing library when it draws.


# Apply explicit profiles before MuJoCo (including standalone SDK callers).
_profile = _os.getenv("EOW_RENDER_PROFILE")
if _profile == "nogpu":
    if _sys.platform in ("linux", "win32") and "LP_NUM_THREADS" not in _os.environ:
        # Leave room for simulation and I/O, without changing RGB-D settings.
        _os.environ["LP_NUM_THREADS"] = str(_software_threads())
    if _sys.platform == "linux":
        _os.environ["MUJOCO_GL"] = "osmesa"
        _load_osmesa()
    elif _sys.platform == "win32":
        _os.environ["MUJOCO_GL"] = "wgl"
        _os.environ["GALLIUM_DRIVER"] = "llvmpipe"
    elif _sys.platform == "darwin":
        _os.environ["MUJOCO_GL"] = "cgl"
elif _profile in ("gpu-fast", "gpu-pbr") and _sys.platform == "linux":
    _os.environ["MUJOCO_GL"] = "egl"
    _os.environ.setdefault("EGL_PLATFORM", "surfaceless")
elif _profile not in ("realtime-rt", "pathtrace-reference") and _sys.platform.startswith("linux") and not _os.getenv("DISPLAY"):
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
