"""CPU-only profile dispatch; these doubles do not qualify a native driver."""
import json
from types import SimpleNamespace

import pytest

from embodiedosworld.rendering import rt_config as config


def _icd(tmp_path, name="cpu.aarch64.json", library="libvulkan_lvp.so"):
    directory = tmp_path / "vulkan/icd.d"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps({"ICD": {"library_path": library}}))
    return str(path)


def test_discovers_architecture_independent_cpu_icd(monkeypatch, tmp_path):
    monkeypatch.setattr(config.sys, "platform", "linux")
    path = _icd(tmp_path)
    env = {"EOW_RENDER_PROFILE": "nogpu", "XDG_CONFIG_HOME": str(tmp_path)}
    before = dict(env)
    assert config.lavapipe_icds(env) == (path,)
    assert config.resolve_render_config(env) == config.RenderConfig("nogpu", "filament", "fast")
    assert env == before


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_other_platforms_use_classic(monkeypatch, tmp_path, platform):
    monkeypatch.setattr(config.sys, "platform", platform)
    env = {"EOW_RENDER_PROFILE": "nogpu", "VK_DRIVER_FILES": _icd(tmp_path)}
    assert config.resolve_render_config(env) == config.RenderConfig("nogpu", "classic", "quality")


@pytest.mark.parametrize("key", ["VK_DRIVER_FILES", "VK_ICD_FILENAMES"])
def test_preserves_explicit_driver_override(monkeypatch, tmp_path, key):
    monkeypatch.setattr(config.sys, "platform", "linux")
    for name in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(key, _icd(tmp_path))
    before = dict(config.os.environ)
    with config.nogpu_vulkan_environment() as available:
        assert available
        assert dict(config.os.environ) == before
    assert dict(config.os.environ) == before


@pytest.mark.parametrize("override", ["missing", "hardware", "mixed", "empty"])
def test_unverified_overrides_fall_back_without_replacing(monkeypatch, tmp_path, override):
    monkeypatch.setattr(config.sys, "platform", "linux")
    cpu = _icd(tmp_path)
    gpu = _icd(tmp_path, "gpu.json", "libvulkan_radeon.so")
    value = {"missing": str(tmp_path / "absent.json"), "hardware": gpu,
             "mixed": cpu + ":" + gpu, "empty": ""}[override]
    env = {"EOW_RENDER_PROFILE": "nogpu", "VK_DRIVER_FILES": value, "VK_ICD_FILENAMES": cpu}
    assert config.resolve_render_config(env) == config.RenderConfig("nogpu", "classic", "quality")
    assert env["VK_DRIVER_FILES"] == value


def test_different_old_loader_override_cannot_select_gpu(monkeypatch, tmp_path):
    monkeypatch.setattr(config.sys, "platform", "linux")
    env = {"VK_DRIVER_FILES": _icd(tmp_path),
           "VK_ICD_FILENAMES": _icd(tmp_path, "gpu.json", "libvulkan_radeon.so")}
    assert config.lavapipe_icds(env) == ()


def test_pins_discovered_icd_for_both_loader_versions(monkeypatch):
    env = {}
    monkeypatch.setattr(config.os, "environ", env)
    monkeypatch.setattr(config, "lavapipe_icds", lambda: ("/custom/cpu.json",))
    with config.nogpu_vulkan_environment() as available:
        assert available
        assert env == {"VK_DRIVER_FILES": "/custom/cpu.json", "VK_ICD_FILENAMES": "/custom/cpu.json"}
    assert env == {}


@pytest.mark.parametrize("profile", [None, "gpu-fast", "gpu-pbr", "realtime-rt"])
def test_other_profiles_do_not_discover_or_change_vulkan(monkeypatch, profile):
    monkeypatch.setattr(config, "lavapipe_icds", lambda *args: pytest.fail("CPU discovery outside nogpu"))
    env = {"VK_DRIVER_FILES": "/user/driver.json"}
    if profile:
        env["EOW_RENDER_PROFILE"] = profile
    before = dict(env)
    config.resolve_render_config(env)
    assert env == before


@pytest.fixture
def camera_setup(monkeypatch):
    from embodiedosworld import camera
    from embodiedosworld.rendering import studio
    monkeypatch.setenv("EOW_RENDER_PROFILE", "nogpu")
    monkeypatch.setattr(config, "lavapipe_icds", lambda env=None: ("/cpu.json",))
    monkeypatch.setattr(studio, "modeled", lambda model: False)
    monkeypatch.setattr(camera, "_would_hang", lambda: False)
    monkeypatch.setattr(camera, "_filament_error", lambda *args: None)
    return camera


def test_reports_the_cpu_driver(monkeypatch, camera_setup):
    from embodiedosworld.rendering import filament
    fake = SimpleNamespace(device="filament", api="vulkan", preset="fast", msaa=1, scale=1,
                           sky_name="test", optics=None)
    monkeypatch.setattr(filament, "Filament", lambda *args, **kwargs: fake)
    renderer = camera_setup._Renderer(object(), object())
    sim = SimpleNamespace(_renderer=renderer)
    camera = camera_setup.Camera.__new__(camera_setup.Camera)
    camera._sim = sim
    report = camera.render_profile()
    assert report["software_backend"] == "lavapipe"
    assert report["rgb"] == "filament"


@pytest.mark.parametrize("failure", [ImportError, OSError, RuntimeError])
def test_constructor_failure_falls_back_to_classic(monkeypatch, camera_setup, failure):
    from embodiedosworld.rendering import filament
    def fail(*args, **kwargs):
        raise failure("driver unavailable")
    monkeypatch.setattr(filament, "Filament", fail)
    assert camera_setup._Renderer(object(), object()).filament is None


def test_missing_driver_uses_classic_without_initializing_filament(monkeypatch, camera_setup):
    monkeypatch.setattr(config, "lavapipe_icds", lambda env=None: ())
    monkeypatch.setattr(camera_setup, "_filament_error", lambda: pytest.fail("must remain classic"))
    assert camera_setup._Renderer(object(), object()).requested == "classic"


def test_wsl_nogpu_forces_vulkan(monkeypatch, camera_setup):
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setattr(camera_setup, "_wsl2", lambda: True)
    monkeypatch.setenv("EOW_FILAMENT_API", "opengl")
    assert camera_setup._filament_api() == "vulkan"


def test_probe_and_constructor_share_scoped_cpu_driver(monkeypatch, camera_setup):
    from embodiedosworld.rendering import filament
    for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES"):
        monkeypatch.delenv(key, raising=False)
    seen = []
    def probe(drivers):
        assert drivers == ("/cpu.json", "/cpu.json")
        assert config.os.environ["VK_DRIVER_FILES"] == "/cpu.json"
        seen.append("probe")
    def create(*args, **kwargs):
        assert config.os.environ["VK_ICD_FILENAMES"] == "/cpu.json"
        seen.append("constructor")
        raise RuntimeError("native setup failed")
    monkeypatch.setattr(camera_setup, "_filament_error", probe)
    monkeypatch.setattr(filament, "Filament", create)
    renderer = camera_setup._Renderer(object(), object())
    assert renderer.filament is None
    assert seen == ["probe", "constructor"]
    assert "VK_DRIVER_FILES" not in config.os.environ
    assert "VK_ICD_FILENAMES" not in config.os.environ


def test_auto_oserror_still_propagates(monkeypatch, camera_setup):
    from embodiedosworld.rendering import filament
    monkeypatch.delenv("EOW_RENDER_PROFILE")
    monkeypatch.delenv("EOW_RENDERER", raising=False)
    def fail(*args, **kwargs):
        raise OSError("same auto failure")
    monkeypatch.setattr(filament, "Filament", fail)
    with pytest.raises(OSError, match="same auto failure"):
        camera_setup._Renderer(object(), object())
