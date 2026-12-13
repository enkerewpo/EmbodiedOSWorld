"""EmbodiedOSWorld simulator."""
import os as _os
import sys as _sys

if _sys.platform.startswith("linux") and not _os.getenv("DISPLAY"):
    # MuJoCo chooses its classic GL context at import time.
    _os.environ.setdefault("MUJOCO_GL", "egl")
    _os.environ.setdefault("EGL_PLATFORM", "surfaceless")

SCENES = ("apartment", "patio", "connected")
