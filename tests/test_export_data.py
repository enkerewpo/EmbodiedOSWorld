"""Exercise the exporter's numeric and camera round trips with optional readers."""
import json
from pathlib import Path
import runpy

import numpy as np
import pytest


export = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "export_data.py"))


def recording(root, seed, success=True):
    path = root / f"run-{seed}"
    (path / "frames").mkdir(parents=True)
    (path / "privileged").mkdir()
    (path / "privileged" / "truth.bin").write_bytes(b"private")
    meta = dict(schema="recording.v1", robot="panda", joints=["j1", "j2"], cameras=["wrist"],
                fps=10, success=success, seed=seed, frames=4, privileged=True)
    (path / "episode.json").write_text(json.dumps(meta), encoding="utf-8")
    rng = np.random.default_rng(seed)
    q = rng.normal(size=(4, 2))
    q[0, 0] = np.nextafter(1., 2.)
    np.savez(path / "samples.npz", tick=np.arange(4)*100, q=q, gripper=rng.random((4, 1)),
             action=rng.normal(size=(4, 5)), progress=np.array([np.nan, -0., .25, 1.]),
             tcp_valid=np.array([True, False, False, True]),
             instruction=np.array(["pick", "pick", "move", "move"]))
    for j in range(4):
        np.savez(path / "frames" / f"{j:06d}.npz", wrist_valid=j != 1,
                 wrist_rgb=np.full((64, 64, 3), j*50, np.uint8),
                 wrist_depth=rng.random((64, 64), dtype=np.float32),
                 wrist_K=np.eye(3), wrist_T_world_camera=np.eye(4))


def test_public_originals(tmp_path):
    recording(tmp_path, 1, False)
    recording(tmp_path, 2)
    recording(tmp_path / "run-2" / "privileged", 3)
    episodes = export["recordings"](tmp_path, True)
    assert [ep.meta["seed"] for ep in episodes] == [2]
    assert [ep.meta["seed"] for ep in export["recordings"](tmp_path, failure_only=True)] == [1]
    dest = tmp_path / "converted"
    export["originals"](episodes, dest)
    export["verify_originals"](episodes, dest)
    assert not list(dest.rglob("privileged"))
    # A single lost bit must be detected, even when default allclose passes.
    path = dest / "originals/000000/samples.npz"
    with np.load(path) as data:
        samples = dict(data)
    samples["q"][0, 0] = 1.
    np.savez(path, **samples)
    with pytest.raises(ValueError, match="0/q"):
        export["verify_originals"](episodes, dest)


@pytest.mark.parametrize("fmt,dependency", [
    ("lerobot", "lerobot.datasets.lerobot_dataset"),
    ("robomimic", "robomimic.utils.dataset"),
    ("rlds", "tensorflow_datasets"),
])
def test_official_roundtrip(tmp_path, fmt, dependency):
    pytest.importorskip(dependency)
    if fmt == "rlds":
        pytest.importorskip("tensorflow")
    recording(tmp_path, 1, False)
    recording(tmp_path, 2)
    output = tmp_path / fmt
    opts = {"width": 32, "preview": tmp_path / "preview.png"} if fmt == "lerobot" else {}
    report = export["convert"](tmp_path, output, fmt, verify=True, **opts)
    if fmt == "lerobot":
        assert report["rgb_shapes"] == {"wrist": (32, 32, 3)}
        assert opts["preview"].is_file()
    assert report["episodes"] == 2 and report["frames"] == 8
    assert report["lossless_originals"]
    assert not list(output.rglob("privileged"))
    with pytest.raises(FileExistsError):
        export["convert"](tmp_path, output, fmt)
