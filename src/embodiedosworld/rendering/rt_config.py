"""Resolve rendering profiles without importing a renderer. Ray tracing is opt-in."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
import json
import os
import platform
import subprocess
import sys

PROFILES = ("nogpu", "gpu-fast", "gpu-pbr", "realtime-rt")
RT_BACKENDS = ("auto", "ovrtx")
RT_PROBE_TIMEOUT_S = 360
RT_INSTALL = "uv pip install ovrtx==0.7.0.1794596436 ovstage==0.4.0.1794520352"


@dataclass(frozen=True)
class RenderConfig:
    profile: str | None
    renderer: str
    quality: str
    backend: str | None = None

    @property
    def strict(self):
        return self.profile is not None


@dataclass(frozen=True)
class BackendCapability:
    requested: str
    selected: str | None
    available: bool
    reason: str | None
    metadata: dict = field(default_factory=dict)


def resolve_render_config(env: Mapping[str, str] | None = None) -> RenderConfig:
    """Explicit profiles override the old tunables; leaving one unset changes nothing."""
    env = os.environ if env is None else env
    profile = env.get("EOW_RENDER_PROFILE")
    if profile is None:
        return RenderConfig(None, env.get("EOW_RENDERER", "auto"), env.get("EOW_RENDER_QUALITY", "quality"))
    if profile == "realtime-rt":
        backend = env.get("EOW_RT_BACKEND", "auto")
        _check_backend(backend)
        return RenderConfig(profile, "ovrtx", "realtime-rt", backend)
    modes = {"nogpu": ("classic", "quality"), "gpu-fast": ("filament", "fast"),
             "gpu-pbr": ("filament", "realistic")}
    if profile not in modes:
        raise ValueError(f"EOW_RENDER_PROFILE must be one of {', '.join(PROFILES)}; got {profile!r}")
    return RenderConfig(profile, *modes[profile])


def _check_backend(backend):
    if backend not in RT_BACKENDS:
        raise ValueError(f"EOW_RT_BACKEND must be one of {', '.join(RT_BACKENDS)}; got {backend!r}")


def _ovrtx_probe_child():
    try:
        from .ovrtx_backend import probe
        result = probe()
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        result = {"available": False, "reason": f"Could not initialize OVRTX: {exc}. Optional setup: {RT_INSTALL}"}
    # The SDK can write to stdout, so tag our result independently of its logs.
    print("EOW_RT_PROBE " + json.dumps(result, allow_nan=False), flush=True)


@cache
def _probe_ovrtx():
    """Native initialization can abort the process; only trust the child's completed draw."""
    try:
        proc = subprocess.run([sys.executable, "-c",
                               "from embodiedosworld.rendering.rt_config import _ovrtx_probe_child; _ovrtx_probe_child()"],
                              capture_output=True, text=True, errors="replace", timeout=RT_PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return {"available": False, "reason": f"OVRTX render probe timed out ({RT_PROBE_TIMEOUT_S} s). "
                                              "Check the driver and shader-cache access, then retry."}
    except OSError as exc:
        return {"available": False, "reason": f"Cannot start the OVRTX probe: {exc}"}
    if proc.returncode != 0:
        detail = (proc.stderr.strip() or proc.stdout.strip())[-500:]
        return {"available": False, "reason": f"OVRTX render probe exited {proc.returncode}: {detail}"}
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("EOW_RT_PROBE "):
            try:
                result = json.loads(line[len("EOW_RT_PROBE "):])
            except ValueError:
                break
            if isinstance(result, dict) and type(result.get("available")) is bool:
                return result
            break
    return {"available": False, "reason": "OVRTX did not return a valid render probe result"}


def probe_rt_backend(backend: str = "auto") -> BackendCapability:
    """Only select a real ray-tracing backend that passes an independent draw probe."""
    _check_backend(backend)
    host = {"platform": sys.platform, "architecture": platform.machine()}
    if sys.platform != "linux":
        return BackendCapability(backend, None, False,
                                 "EmbodiedOSWorld’s OVRTX backend is enabled on Linux only. Use nogpu, gpu-fast or gpu-pbr.", host)
    result = _probe_ovrtx()
    available = result["available"]
    meta = {key: value for key, value in result.items() if key not in ("available", "reason")}
    return BackendCapability(backend, "ovrtx" if available else None, available,
                             None if available else result.get("reason") or "OVRTX render probe failed",
                             {**host, **meta})


def require_rt_backend(config: RenderConfig) -> BackendCapability:
    """A strict request cannot change renderer, even if no RT driver is present."""
    if config.profile != "realtime-rt" or config.backend is None:
        raise ValueError("Select EOW_RENDER_PROFILE=realtime-rt to require a ray-tracing backend")
    result = probe_rt_backend(config.backend)
    if not result.available:
        raise RuntimeError(f"realtime-rt ({result.requested}) unavailable: {result.reason}")
    return result


# A successful Filament/OpenGL context alone does not prove it uses hardware.
_SOFTWARE = ("llvmpipe", "lavapipe", "softpipe", "swiftshader", "software rasterizer",
             "gdi generic", "microsoft basic render", "apple software renderer", "swrast")


def is_software_device(device: str | None) -> bool:
    return any(name in (device or "").lower() for name in _SOFTWARE)


def reject_software_gpu(device: str | None, profile: str):
    """A known software renderer cannot satisfy an explicit GPU profile."""
    if is_software_device(device):
        raise RuntimeError(f"{profile} requires hardware graphics; got {device!r}. Choose nogpu instead.")
