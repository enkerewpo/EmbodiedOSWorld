"""Resolve rendering profiles without importing a renderer. Ray tracing is opt-in."""
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib import import_module
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

RT_PROFILES = ("realtime-rt", "pathtrace-reference")
PROFILES = ("nogpu", "gpu-fast", "gpu-pbr", *RT_PROFILES)
RT_BACKENDS = ("auto", "ovrtx", "metal-rt", "vulkan-rt")
_PROBE_TIMEOUTS = {"ovrtx": 360, "metal-rt": 60, "vulkan-rt": 60}
_MODULES = {"ovrtx": "ovrtx_backend", "metal-rt": "metal_rt_backend", "vulkan-rt": "vulkan_backend"}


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
    if profile in RT_PROFILES:
        backend = env.get("EOW_RT_BACKEND", "auto")
        _check_backend(backend)
        return RenderConfig(profile, "raytrace", profile, backend)
    modes = {"nogpu": ("classic", "quality"), "gpu-fast": ("filament", "fast"),
             "gpu-pbr": ("filament", "realistic")}
    if profile not in modes:
        raise ValueError(f"EOW_RENDER_PROFILE must be one of {', '.join(PROFILES)}; got {profile!r}")
    return RenderConfig(profile, *modes[profile])


def _check_backend(backend):
    if backend not in RT_BACKENDS:
        raise ValueError(f"EOW_RT_BACKEND must be one of {', '.join(RT_BACKENDS)}; got {backend!r}")


def host_environment() -> dict:
    """Detect WSL without treating its virtual GPU as a certified hardware backend."""
    os_name = sys.platform
    release = platform.release()
    wsl = None
    if os_name == "linux":
        try:
            release = Path("/proc/sys/kernel/osrelease").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            pass
        kernel = release.lower()
        if "wsl2" in kernel or "microsoft-standard" in kernel:
            wsl = "wsl2"
        elif "microsoft" in kernel:
            # Some custom WSL kernels omit the version marker.
            wsl = "wsl"
    return {"platform": os_name, "architecture": platform.machine(), "wsl": wsl}


def _allowed_backend(backend: str, profile: str, host: Mapping) -> str | None:
    """Return the reason to skip a backend before attempting the native driver."""
    if profile == "pathtrace-reference" and backend != "ovrtx":
        return "The offline reference profile requires OVRTX PathTracing"
    system = host["platform"]
    if backend == "ovrtx":
        if system != "linux":
            return "This OVRTX integration requires native Linux"
        if host["wsl"]:
            return "OVRTX is not validated under WSL; use Vulkan RT if its draw probe passes"
    elif backend == "metal-rt":
        if system != "darwin" or host["architecture"].lower() not in ("arm64", "aarch64"):
            return "Metal RT requires a supported Apple Silicon macOS host"
    elif backend == "vulkan-rt" and system not in ("linux", "win32"):
        return "This Vulkan RT integration requires Linux or Windows"
    return None


def _probe_child(backend: str, profile: str):
    try:
        module = import_module(f".{_MODULES[backend]}", __package__)
        run = module.probe_pathtrace if profile == "pathtrace-reference" else module.probe
        result = run()
    except Exception as exc:
        result = {"available": False, "reason": f"Could not initialize {backend}: {exc}"}
    # Native runtimes may write to stdout; tag our result separately.
    print("EOW_RT_PROBE " + json.dumps(result, allow_nan=False), flush=True)


@cache
def _probe_native(backend: str, profile: str) -> dict:
    """Native initialization can abort the process; trust only a completed child draw."""
    call = f"from embodiedosworld.rendering.rt_config import _probe_child; _probe_child({backend!r}, {profile!r})"
    limit = _PROBE_TIMEOUTS[backend]
    try:
        proc = subprocess.run([sys.executable, "-c", call], capture_output=True, text=True,
                              errors="replace", timeout=limit)
    except subprocess.TimeoutExpired:
        return {"available": False, "reason": f"{backend} draw probe timed out after {limit} s; "
                                              "check the driver and shader-cache access"}
    except OSError as exc:
        return {"available": False, "reason": f"Cannot start the {backend} probe: {exc}"}
    if proc.returncode != 0:
        detail = (proc.stderr.strip() or proc.stdout.strip())[-500:]
        return {"available": False, "reason": f"{backend} draw probe exited {proc.returncode}: {detail}"}
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("EOW_RT_PROBE "):
            try:
                result = json.loads(line[len("EOW_RT_PROBE "):])
            except ValueError:
                break
            if isinstance(result, dict) and type(result.get("available")) is bool:
                return result
            break
    return {"available": False, "reason": f"{backend} did not return a valid render probe result"}


def probe_rt_backend(backend: str = "auto", profile: str = "realtime-rt") -> BackendCapability:
    """Select only a backend that draws successfully on this host and for this profile."""
    _check_backend(backend)
    if profile not in RT_PROFILES:
        raise ValueError(f"RT profile must be one of {', '.join(RT_PROFILES)}; got {profile!r}")
    host = host_environment()
    if backend != "auto":
        choices = (backend,)
    elif profile == "pathtrace-reference":
        choices = ("ovrtx",)
    else:
        choices = {"darwin": ("metal-rt",), "linux": ("ovrtx", "vulkan-rt"),
                   "win32": ("vulkan-rt",)}.get(host["platform"], ())
    attempts = []
    for choice in choices:
        skipped = _allowed_backend(choice, profile, host)
        result = {"available": False, "reason": skipped} if skipped else _probe_native(choice, profile)
        reason = result.get("reason") or (None if result["available"] else "Draw probe failed")
        attempts.append({"backend": choice, "available": result["available"], "reason": reason})
        if result["available"]:
            meta = {key: value for key, value in result.items() if key not in ("available", "reason")}
            return BackendCapability(backend, choice, True, None, {**meta, **host, "profile": profile,
                                                                  "attempts": attempts})
    reasons = "; ".join(f"{attempt['backend']}: {attempt['reason']}" for attempt in attempts)
    return BackendCapability(backend, None, False, reasons or "No RT backend for this platform",
                             {**host, "profile": profile, "attempts": attempts})


def require_rt_backend(config: RenderConfig) -> BackendCapability:
    """A strict request must never become a rasterized score."""
    if config.profile not in RT_PROFILES or config.backend is None:
        raise ValueError("Select an explicit ray-tracing profile")
    result = probe_rt_backend(config.backend, config.profile)
    if not result.available:
        raise RuntimeError(f"{config.profile} ({result.requested}) unavailable: {result.reason}")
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
