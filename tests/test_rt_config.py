"""The profile resolver never imports a renderer or claims optional RT is installed."""
import json

import pytest

from embodiedosworld import cli
from embodiedosworld.rendering import rt_config as config


def test_unset_keeps_legacy():
    assert config.resolve_render_config({}) == config.RenderConfig(None, "auto", "quality")
    assert config.resolve_render_config({"EOW_RENDERER": "classic", "EOW_RENDER_QUALITY": "fast"}) == (
        config.RenderConfig(None, "classic", "fast"))


@pytest.mark.parametrize("profile,renderer,quality", [
    ("nogpu", "classic", "quality"),
    ("gpu-fast", "filament", "fast"),
    ("gpu-pbr", "filament", "realistic"),
    ("realtime-rt", "raytrace", "realtime-rt"),
    ("pathtrace-reference", "raytrace", "pathtrace-reference"),
])
def test_explicit_profile_overrides_legacy(monkeypatch, profile, renderer, quality):
    monkeypatch.setattr(config, "lavapipe_icds", lambda env=None: ())
    env = {"EOW_RENDER_PROFILE": profile, "EOW_RENDERER": "garbage", "EOW_RENDER_QUALITY": "garbage"}
    resolved = config.resolve_render_config(env)
    assert resolved == config.RenderConfig(profile, renderer, quality, "auto" if profile in config.RT_PROFILES else None)
    assert resolved.strict
    assert env["EOW_RENDERER"] == "garbage"


@pytest.mark.parametrize("profile", ["", "auto", "offline", "cpu-fast"])
def test_bad_profile_fails(profile):
    with pytest.raises(ValueError, match="EOW_RENDER_PROFILE"):
        config.resolve_render_config({"EOW_RENDER_PROFILE": profile})


def test_unimplemented_backend_is_rejected():
    with pytest.raises(ValueError, match="EOW_RT_BACKEND"):
        config.resolve_render_config({"EOW_RENDER_PROFILE": "realtime-rt", "EOW_RT_BACKEND": "metal"})


def _host(os_name, machine="x86_64", wsl=None):
    return {"platform": os_name, "architecture": machine, "wsl": wsl}


@pytest.mark.parametrize("host,profile,expected", [
    (_host("darwin", "arm64"), "realtime-rt", ["metal-rt"]),
    (_host("linux"), "realtime-rt", ["ovrtx", "vulkan-rt"]),
    (_host("linux", wsl="wsl2"), "realtime-rt", ["vulkan-rt"]),
    (_host("win32"), "realtime-rt", ["vulkan-rt"]),
    (_host("linux"), "pathtrace-reference", ["ovrtx"]),
    (_host("darwin", "arm64"), "pathtrace-reference", []),
    (_host("linux", wsl="wsl2"), "pathtrace-reference", []),
    (_host("darwin", "x86_64"), "realtime-rt", []),
    (_host("freebsd"), "realtime-rt", []),
])
def test_native_probe_order_and_eligibility(monkeypatch, host, profile, expected):
    monkeypatch.setattr(config, "host_environment", lambda: host)
    attempts = []

    def deny(backend, mode):
        assert mode == profile
        attempts.append(backend)
        return {"available": False, "reason": "driver not found"}

    monkeypatch.setattr(config, "_probe_native", deny)
    result = config.probe_rt_backend(profile=profile)
    assert attempts == expected
    assert not result.available and result.selected is None and result.reason
    assert result.metadata["wsl"] == host["wsl"]


@pytest.mark.parametrize("release, expected", [
    ("5.15.167.4-microsoft-standard-WSL2", "wsl2"),
    ("4.4.0-19041-Microsoft", "wsl"),
    ("6.8.0-61-generic", None),
])
def test_wsl_kernel_classification(monkeypatch, release, expected):
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setattr(config.Path, "read_text", lambda self, **kwargs: release)
    assert config.host_environment()["wsl"] == expected


def test_rt_explicit_backend_does_not_fall_back(monkeypatch):
    monkeypatch.setattr(config, "host_environment", lambda: _host("linux"))

    def draw(backend, profile):
        if backend != "ovrtx":
            pytest.fail("explicit OVRTX must not probe an alternative")
        return {"available": False, "reason": "no RTX device"}

    monkeypatch.setattr(config, "_probe_native", draw)
    env = {"EOW_RENDER_PROFILE": "realtime-rt", "EOW_RT_BACKEND": "ovrtx"}
    with pytest.raises(RuntimeError, match="no RTX device"):
        config.require_rt_backend(config.resolve_render_config(env))


def test_path_reference_never_substitutes_a_realtime_backend(monkeypatch):
    monkeypatch.setattr(config, "host_environment", lambda: _host("linux"))
    monkeypatch.setattr(config, "_probe_native", lambda *a: pytest.fail("not an offline renderer"))
    result = config.probe_rt_backend("vulkan-rt", "pathtrace-reference")
    assert not result.available and "requires OVRTX PathTracing" in result.reason


def test_auto_reports_actual_draw_and_failed_attempt(monkeypatch):
    monkeypatch.setattr(config, "host_environment", lambda: _host("linux"))

    def draw(backend, profile):
        if backend == "ovrtx":
            return {"available": False, "reason": "no RTX device"}
        return {"available": True, "device": "test Vulkan driver"}

    monkeypatch.setattr(config, "_probe_native", draw)
    result = config.probe_rt_backend()
    assert result.requested == "auto" and result.selected == "vulkan-rt"
    assert result.metadata["device"] == "test Vulkan driver"
    assert result.metadata["attempts"][0]["reason"] == "no RTX device"


def test_cli_has_scriptable_unavailable_result(monkeypatch, capsys):
    monkeypatch.setattr(config, "host_environment", lambda: _host("linux"))
    monkeypatch.setattr(config, "_probe_native", lambda *a: {"available": False, "reason": "driver not found"})
    assert cli.main(["render-capabilities", "--backend", "auto"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["available"] is False and report["selected"] is None
    assert "driver not found" in report["reason"]
    assert cli.main(["render-capabilities", "--require", "raytrace"]) == 2
    assert json.loads(capsys.readouterr().out)["available"] is False


def test_cli_reports_profile_backend_and_probe_metadata(monkeypatch, capsys):
    monkeypatch.setattr(config, "host_environment", lambda: _host("linux"))

    def draw(backend, profile):
        assert backend == "ovrtx" and profile == "pathtrace-reference"
        return {"available": True, "device": "test device"}

    monkeypatch.setattr(config, "_probe_native", draw)
    assert cli.main(["render-capabilities", "--require", "raytrace", "--backend", "ovrtx",
                     "--profile", "pathtrace-reference"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["available"] and report["selected"] == report["requested"] == "ovrtx"
    assert report["metadata"]["device"] == "test device"


def test_offline_profile_rejects_realtime_clock(monkeypatch, capsys):
    monkeypatch.setenv("EOW_RENDER_PROFILE", "pathtrace-reference")
    with pytest.raises(SystemExit, match="2"):
        cli.main(["serve", "e.json", "out", "--clock", "realtime"])
    assert "use --clock lockstep" in capsys.readouterr().err


@pytest.mark.parametrize("device", ["llvmpipe", "Mesa lavapipe (LLVM 19)", "Microsoft Basic Render Driver"])
def test_software_device_identification(device):
    assert config.is_software_device(device)
    with pytest.raises(RuntimeError, match="requires hardware"):
        config.reject_software_gpu(device, "gpu-pbr")
    assert not config.is_software_device("filament")  # generic is not proof of software or hardware


def test_probe_captures_child_failure(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(config.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=-6, stderr="native driver crash", stdout='EOW_RT_PROBE {"available": true}'))
    config._probe_native.cache_clear()
    try:
        result = config._probe_native("ovrtx", "realtime-rt")
        assert not result["available"] and "native driver crash" in result["reason"]
    finally:
        config._probe_native.cache_clear()


def test_child_probe_requires_a_valid_result(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(config.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stderr="", stdout='native logs\nEOW_RT_PROBE {"available":"true"}\n'))
    config._probe_native.cache_clear()
    try:
        assert not config._probe_native("ovrtx", "realtime-rt")["available"]
    finally:
        config._probe_native.cache_clear()


def test_serve_observer_video_defaults_to_enabled(monkeypatch):
    monkeypatch.setattr(cli, "serve", lambda args: args.no_observer_video)
    assert cli.main(["serve", "e.json", "out"]) is False
    assert cli.main(["serve", "e.json", "out", "--no-observer-video"]) is True


@pytest.mark.parametrize("cpus,threads", [(1, 1), (4, 3), (32, 8)])
def test_software_threads_reserve_one_and_cap(monkeypatch, cpus, threads):
    import embodiedosworld

    monkeypatch.setattr(config.os, "sched_getaffinity", lambda _: set(range(cpus)), raising=False)
    assert embodiedosworld._software_threads() == threads


def test_explicit_software_override_is_preserved(monkeypatch):
    import runpy
    from pathlib import Path
    import embodiedosworld

    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("EOW_RENDER_PROFILE", "nogpu")
    monkeypatch.setenv("LP_NUM_THREADS", "2")
    monkeypatch.setenv("MUJOCO_GL", "egl")
    runpy.run_path(str(Path(embodiedosworld.__file__)))
    assert config.os.environ["LP_NUM_THREADS"] == "2"
    assert config.os.environ["MUJOCO_GL"] == "osmesa"
