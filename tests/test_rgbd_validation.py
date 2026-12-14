"""Fixed-state RGB-D parity is a measurement, not a renderer claim."""

import json
import sys
from dataclasses import asdict, replace
from subprocess import run

import numpy as np
import pytest

from embodiedosworld.validation.rgbd import (
    Tolerances,
    compare,
    load_observation,
    save_observation,
)

LIMITS = Tolerances(
    rgb_absolute=2,
    max_bad_rgb_fraction=0.0,
    depth_absolute_m=0.125,
    max_bad_depth_fraction=0.0,
    max_depth_mask_mismatch_fraction=0.0,
    min_joint_depth_fraction=0.5,
)


def _capture(tmp_path, name, **changes):
    path = tmp_path / f"{name}.npz"
    kwargs = {
        "rgb": np.full((2, 2, 3), 100, dtype=np.uint8),
        "depth_m": np.full((2, 2), 1, dtype=np.float32),
        "intrinsics": np.array([[12, 0, 0.5], [0, 12, 0.5], [0, 0, 1]]),
        "world_from_camera": np.eye(4),
        "scene_id": "drawer",
        "scene_sha256": "a" * 64,
        "state_sha256": "b" * 64,
        "camera_id": "center",
        "provenance": {
            "render_profile": "benchmark",
            "renderer": name,
            "revision": "example-revision",
            "mujoco_version": "example-version",
        },
    }
    kwargs.update(changes)
    save_observation(path, **kwargs)
    return path


def test_round_trip_uses_portable_arrays_and_sorted_provenance(tmp_path):
    path = _capture(tmp_path, "reference")
    with np.load(path, allow_pickle=False) as arrays:
        metadata = json.loads(arrays["metadata"].tobytes())
        assert list(metadata["provenance"]) == sorted(metadata["provenance"])
    saved = load_observation(path)
    assert saved.rgb.dtype == np.uint8
    assert saved.depth_m.dtype == np.float32
    assert saved.intrinsics.dtype == saved.world_from_camera.dtype == np.float64
    with pytest.raises(FileExistsError):
        _capture(tmp_path, "reference")


def test_exact_rgbd_and_threshold_equalities_pass(tmp_path):
    left = load_observation(_capture(tmp_path, "reference"))
    candidate = _capture(tmp_path, "candidate", rgb=left.rgb + 2, depth_m=left.depth_m + 0.125)
    result = compare(left, load_observation(candidate), LIMITS)
    assert result["status"] == "pass"
    assert result["metrics"]["rgb_max_channel_delta"] == 2
    assert result["metrics"]["depth_max_delta_m"] == 0.125
    assert result["reference"]["provenance"]["renderer"] != result["candidate"]["provenance"]["renderer"]


def test_rgb_uint8_subtraction_does_not_wrap_and_counts_pixels(tmp_path):
    reference = load_observation(_capture(tmp_path, "reference"))
    color = reference.rgb.copy()
    color[0, 0] = (0, 250, 250)
    candidate = load_observation(_capture(tmp_path, "candidate", rgb=color))
    failure = compare(reference, candidate, LIMITS)
    assert failure["status"] == "fail"
    assert failure["reasons"] == ["rgb_delta_exceeds_tolerance"]
    assert failure["metrics"]["bad_rgb_fraction"] == 0.25
    assert failure["metrics"]["rgb_max_channel_delta"] == 150
    assert compare(reference, candidate, replace(LIMITS, max_bad_rgb_fraction=0.25))["status"] == "pass"


def test_depth_errors_and_mask_errors_separate(tmp_path):
    reference = load_observation(_capture(tmp_path, "reference"))
    depth = np.array([[1, 1.5], [1, 0]], dtype=np.float64)
    candidate = load_observation(_capture(tmp_path, "candidate", depth_m=depth))
    report = compare(reference, candidate, LIMITS)
    assert report["status"] == "fail"
    assert report["reasons"] == [
        "depth_mask_mismatch_exceeds_tolerance",
        "depth_delta_exceeds_tolerance",
    ]
    assert report["metrics"]["bad_depth_fraction"] == pytest.approx(1 / 3)
    assert report["metrics"]["depth_mask_mismatch_fraction"] == 0.25
    assert report["metrics"]["joint_depth_fraction"] == 0.75


def test_missing_depth_not_counted_as_success_and_high_rgb_delta_still_reported(tmp_path):
    reference = load_observation(_capture(tmp_path, "reference"))
    candidate = load_observation(_capture(
        tmp_path, "candidate", rgb=reference.rgb + 100,
        depth_m=np.full((2, 2), np.nan, dtype=np.float32),
    ))
    report = compare(reference, candidate, LIMITS)
    assert report["status"] == "insufficient_evidence"
    assert "insufficient_joint_valid_depth" in report["reasons"]
    assert "rgb_delta_exceeds_tolerance" in report["reasons"]
    assert report["metrics"]["bad_depth_fraction"] is None
    assert report["metrics"]["depth_max_delta_m"] is None


def test_common_invalid_pixels_do_not_hide_insufficient_coverage(tmp_path):
    depth = np.array([[0, np.nan], [0, 1]], dtype=np.float32)
    reference = load_observation(_capture(tmp_path, "reference", depth_m=depth))
    candidate = load_observation(_capture(tmp_path, "candidate", depth_m=depth))
    report = compare(reference, candidate, LIMITS)
    assert report["status"] == "insufficient_evidence"
    assert report["metrics"]["depth_mask_mismatch_fraction"] == 0
    assert report["metrics"]["joint_depth_fraction"] == 0.25


@pytest.mark.parametrize("field", ["intrinsics", "world_from_camera", "state_sha256", "scene_sha256",
                                   "resolution", "camera_id", "render_profile"])
def test_exact_setup_mismatch_blocks_pixel_comparison(tmp_path, field):
    reference = load_observation(_capture(tmp_path, "reference"))
    if field in {"intrinsics", "world_from_camera"}:
        changed = getattr(reference, field).copy()
        changed[0, -1] = np.nextafter(changed[0, -1], 1)
        changes = {field: changed}
    elif field == "resolution":
        changes = {"rgb": reference.rgb[:, :1], "depth_m": reference.depth_m[:, :1]}
    elif field == "camera_id":
        changes = {"camera_id": "side"}
    elif field == "render_profile":
        changes = {"provenance": {**reference.metadata["provenance"], "render_profile": "preview"}}
    else:
        changes = {field: "c" * 64}
    candidate = load_observation(_capture(tmp_path, "candidate", **changes))
    report = compare(reference, candidate, LIMITS)
    assert report["status"] == "incompatible"
    assert report["reasons"] == [field]
    assert "metrics" not in report


@pytest.mark.parametrize("kwargs,reason", [
    ({"rgb_absolute": True}, "rgb_absolute"),
    ({"max_bad_depth_fraction": float("nan")}, "max_bad_depth_fraction"),
    ({"depth_absolute_m": float("inf")}, "depth_absolute_m"),
    ({"min_joint_depth_fraction": -0.1}, "min_joint_depth_fraction"),
])
def test_invalid_thresholds_rejected(kwargs, reason):
    with pytest.raises(ValueError, match=reason):
        replace(LIMITS, **kwargs)


def test_invalid_capture_rejected_before_export(tmp_path):
    with pytest.raises(ValueError, match="world_from_camera"):
        _capture(tmp_path, "invalid", world_from_camera=np.diag([1, 1, -1, 1]))
    with pytest.raises(ValueError, match="depth_m"):
        _capture(tmp_path, "invalid", depth_m=np.full((2, 2), -1.0))
    assert not (tmp_path / "invalid.npz").exists()


def test_cli_pass_fail_and_missing_file(tmp_path):
    reference = _capture(tmp_path, "reference")
    candidate = _capture(tmp_path, "candidate", rgb=np.zeros((2, 2, 3), dtype=np.uint8))
    limits = tmp_path / "limits.json"
    limits.write_text(json.dumps(asdict(LIMITS)), encoding="utf-8")
    for path, code, status in [
        (reference, 0, "pass"),
        (candidate, 1, "fail"),
        (tmp_path / "missing.npz", 2, "invalid_input"),
    ]:
        proc = run(
            [sys.executable, "-m", "embodiedosworld.validation.rgbd",
             str(reference), str(path), "--tolerances", str(limits)],
            capture_output=True, text=True, check=False,
        )
        assert proc.returncode == code, proc.stderr
        assert json.loads(proc.stdout)["status"] == status


def test_missing_camera_calibration_rejected(tmp_path):
    reference = _capture(tmp_path, "reference")
    broken = tmp_path / "broken.npz"
    with np.load(reference, allow_pickle=False) as archive:
        members = {key: archive[key] for key in archive.files if key != "intrinsics"}
    np.savez(broken, **members)
    with pytest.raises(ValueError, match="five expected arrays"):
        load_observation(broken)
