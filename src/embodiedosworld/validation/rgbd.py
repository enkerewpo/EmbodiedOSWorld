"""Export and compare calibrated, fixed-state RGB-D observations offline."""

from __future__ import annotations

import argparse
import json
import math
import re
import zipfile
import zlib
from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

_SCHEMA = 1
_IDENTITY = {"scene_id", "scene_sha256", "state_sha256", "camera_id"}
_PROVENANCE = {"renderer", "render_profile", "mujoco_version", "revision"}
_MEMBERS = {"metadata", "rgb", "depth_m", "intrinsics", "world_from_camera"}
# One bounded frame; sufficient for RGB-D through 4K, even with float64 depth.
_MAX_ARRAY_BYTES = 112 * 1024**2
_MAX_METADATA_BYTES = 16 * 1024


@dataclass(frozen=True)
class Tolerances:
    """Predeclared limits; fractions refer to pixels, never individual RGB channels."""

    rgb_absolute: int
    max_bad_rgb_fraction: float
    depth_absolute_m: float
    max_bad_depth_fraction: float
    max_depth_mask_mismatch_fraction: float
    min_joint_depth_fraction: float

    def __post_init__(self):
        if type(self.rgb_absolute) is not int or not 0 <= self.rgb_absolute <= 255:
            raise ValueError("rgb_absolute must be an integer in [0, 255]")
        for field in fields(self):
            if field.name == "rgb_absolute":
                continue
            value = getattr(self, field.name)
            maximum = float(np.finfo(np.float64).max) if field.name == "depth_absolute_m" else 1
            if type(value) not in (int, float) or not 0 <= value <= maximum:
                raise ValueError(f"{field.name} must be finite and in [0, {maximum}]")


@dataclass(frozen=True)
class Observation:
    """A single RGB image, metric depth map, exact calibration and capture identity."""

    rgb: np.ndarray
    depth_m: np.ndarray
    intrinsics: np.ndarray
    world_from_camera: np.ndarray
    metadata: dict

    def __post_init__(self):
        rgb, depth = self.rgb, self.depth_m
        if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[-1] != 3 or not rgb.size:
            raise ValueError("RGB must be a nonempty H×W×3 uint8 array")
        if depth.shape != rgb.shape[:2] or depth.dtype.kind != "f" or depth.itemsize not in (4, 8):
            raise ValueError("depth_m must be an H×W float32 or float64 array")
        if rgb.nbytes + depth.nbytes > _MAX_ARRAY_BYTES - 4096:
            raise ValueError("RGB-D frame exceeds the size limit")
        if np.any(np.isinf(depth)) or np.any(depth < 0):
            raise ValueError("depth_m must contain positive metric depths, zero, or NaN")
        k, pose = self.intrinsics, self.world_from_camera
        if (
            k.shape != (3, 3)
            or not np.all(np.isfinite(k))
            or k[0, 0] <= 0
            or k[1, 1] <= 0
            or not np.array_equal(k[2], (0, 0, 1))
        ):
            raise ValueError("intrinsics must be a finite 3×3 camera matrix with positive focal lengths")
        if (
            pose.shape != (4, 4)
            or not np.all(np.isfinite(pose))
            or not np.array_equal(pose[3], (0, 0, 0, 1))
        ):
            raise ValueError("world_from_camera must be a finite 4×4 homogeneous pose")
        rotation = pose[:3, :3]
        if (
            np.max(np.abs(rotation)) > 1 + 1e-6
            or not np.allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=1e-6)
            or not np.isclose(np.linalg.det(rotation), 1, rtol=0, atol=1e-6)
        ):
            raise ValueError("world_from_camera must contain a proper rotation")
        metadata = self.metadata
        if (
            not isinstance(metadata, dict)
            or set(metadata) != _IDENTITY | {"schema_version", "provenance"}
            or type(metadata["schema_version"]) is not int
            or metadata["schema_version"] != _SCHEMA
        ):
            raise ValueError("missing or unsupported observation metadata")
        for key in ("scene_id", "camera_id"):
            if not isinstance(metadata[key], str) or not metadata[key].strip():
                raise ValueError(f"{key} must be a nonempty string")
        for key in ("scene_sha256", "state_sha256"):
            if not isinstance(metadata[key], str) or not re.fullmatch("[0-9a-f]{64}", metadata[key]):
                raise ValueError(f"{key} must be a lowercase SHA-256 digest")
        provenance = metadata["provenance"]
        if (
            not isinstance(provenance, dict)
            or not _PROVENANCE <= set(provenance)
            or not all(
                isinstance(key, str) and key.strip() and isinstance(value, str) and value.strip()
                for key, value in provenance.items()
            )
        ):
            raise ValueError(f"provenance must include nonempty strings for {', '.join(sorted(_PROVENANCE))}")


def save_observation(
    path, *, rgb, depth_m, intrinsics, world_from_camera,
    scene_id, scene_sha256, state_sha256, camera_id, provenance,
):
    """Write a portable NPZ to a new path with sorted JSON metadata and no pickle."""
    obs = Observation(
        np.asarray(rgb),
        np.asarray(depth_m),
        np.asarray(intrinsics, dtype=np.float64),
        np.asarray(world_from_camera, dtype=np.float64),
        {
            "schema_version": _SCHEMA,
            "scene_id": scene_id,
            "scene_sha256": scene_sha256,
            "state_sha256": state_sha256,
            "camera_id": camera_id,
            "provenance": dict(provenance),
        },
    )
    metadata = json.dumps(obs.metadata, sort_keys=True, separators=(",", ":")).encode("ascii")
    if len(metadata) > _MAX_METADATA_BYTES - 256:
        raise ValueError("observation metadata exceeds the size limit")
    with Path(path).open("xb") as stream:
        np.savez_compressed(
            stream,
            metadata=np.frombuffer(metadata, dtype=np.uint8),
            rgb=obs.rgb,
            depth_m=obs.depth_m,
            intrinsics=obs.intrinsics,
            world_from_camera=obs.world_from_camera,
        )


def _unique_json_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON field: {key}")
        obj[key] = value
    return obj


def load_observation(path) -> Observation:
    """Read and validate a capture, rejecting missing, oversized and object arrays."""
    with Path(path).open("rb") as stream:
        with zipfile.ZipFile(stream) as archive:
            members = archive.infolist()
            if sorted(x.filename for x in members) != sorted(f"{key}.npy" for key in _MEMBERS):
                raise ValueError("capture must contain exactly the five expected arrays")
            if (
                sum(x.file_size for x in members) > _MAX_ARRAY_BYTES
                or archive.getinfo("metadata.npy").file_size > _MAX_METADATA_BYTES
            ):
                raise ValueError("capture exceeds the size limit")
            # Check declared dtype/shape sizes before NumPy allocates arrays.
            readers = {(1, 0): np.lib.format.read_array_header_1_0,
                       (2, 0): np.lib.format.read_array_header_2_0}
            for info in members:
                with archive.open(info) as member:
                    reader = readers.get(np.lib.format.read_magic(member))
                    if reader is None:
                        raise ValueError("unsupported NPY header version")
                    shape, _, dtype = reader(member)
                    if dtype.hasobject or math.prod(shape) * dtype.itemsize != info.file_size - member.tell():
                        raise ValueError("capture contains an object array or invalid array size")
        stream.seek(0)
        with np.load(stream, allow_pickle=False) as archive:
            metadata = archive["metadata"]
            if metadata.dtype != np.uint8 or metadata.ndim != 1:
                raise ValueError("invalid capture metadata array")
            intrinsics, pose = archive["intrinsics"], archive["world_from_camera"]
            if any(x.dtype.kind != "f" or x.itemsize != 8 for x in (intrinsics, pose)):
                raise ValueError("calibration arrays must be float64")
            return Observation(
                archive["rgb"], archive["depth_m"], intrinsics, pose,
                json.loads(metadata.tobytes(), object_pairs_hook=_unique_json_object),
            )


def compare(reference: Observation, candidate: Observation, limits: Tolerances) -> dict:
    """Return a JSON-ready result; missing evidence and mismatches cannot pass."""
    report = {
        "status": "incompatible",
        "tolerances": {field.name: getattr(limits, field.name) for field in fields(limits)},
        "reference": reference.metadata,
        "candidate": candidate.metadata,
    }
    mismatches = [
        key for key in sorted(_IDENTITY) if reference.metadata[key] != candidate.metadata[key]
    ]
    if reference.rgb.shape != candidate.rgb.shape:
        mismatches.append("resolution")
    for key in ("intrinsics", "world_from_camera"):
        if not np.array_equal(getattr(reference, key), getattr(candidate, key)):
            mismatches.append(key)
    ref_profile = reference.metadata["provenance"]["render_profile"]
    cand_profile = candidate.metadata["provenance"]["render_profile"]
    if ref_profile != cand_profile:
        mismatches.append("render_profile")
    if mismatches:
        report["reasons"] = mismatches
        return report

    rgb_delta = np.abs(reference.rgb.astype(np.int16) - candidate.rgb)
    pixel_delta = np.max(rgb_delta, axis=-1)
    left_valid, right_valid = reference.depth_m > 0, candidate.depth_m > 0
    joint = left_valid & right_valid
    joint_fraction = float(joint.mean())
    mask_fraction = float((left_valid ^ right_valid).mean())
    # Cast before subtracting mixed float32/float64 inputs to avoid rounding at the gate.
    depth_delta = np.abs(reference.depth_m[joint].astype(np.float64) - candidate.depth_m[joint])
    depth_bad_fraction = float((depth_delta > limits.depth_absolute_m).mean()) if depth_delta.size else None
    rgb_bad_fraction = float((pixel_delta > limits.rgb_absolute).mean())
    report["metrics"] = {
        "total_pixels": int(pixel_delta.size),
        "rgb_max_channel_delta": int(pixel_delta.max()),
        "rgb_mean_channel_delta": float(rgb_delta.mean()),
        "bad_rgb_fraction": rgb_bad_fraction,
        "joint_depth_fraction": joint_fraction,
        "depth_mask_mismatch_fraction": mask_fraction,
        "depth_max_delta_m": float(depth_delta.max()) if depth_delta.size else None,
        "bad_depth_fraction": depth_bad_fraction,
    }
    failures = []
    if rgb_bad_fraction > limits.max_bad_rgb_fraction:
        failures.append("rgb_delta_exceeds_tolerance")
    if mask_fraction > limits.max_depth_mask_mismatch_fraction:
        failures.append("depth_mask_mismatch_exceeds_tolerance")
    if depth_bad_fraction is not None and depth_bad_fraction > limits.max_bad_depth_fraction:
        failures.append("depth_delta_exceeds_tolerance")
    if not depth_delta.size or joint_fraction < limits.min_joint_depth_fraction:
        report["status"] = "insufficient_evidence"
        failures.append("insufficient_joint_valid_depth")
    else:
        report["status"] = "fail" if failures else "pass"
    report["reasons"] = failures
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="reference observation NPZ")
    parser.add_argument("candidate", type=Path, help="candidate observation NPZ")
    parser.add_argument("--tolerances", type=Path, required=True, help="predeclared JSON limits")
    args = parser.parse_args(argv)
    stage = "tolerances"
    try:
        config = json.loads(args.tolerances.read_text(encoding="utf-8"), object_pairs_hook=_unique_json_object)
        limits = Tolerances(**config)
        stage = "reference"
        reference = load_observation(args.reference)
        stage = "candidate"
        candidate = load_observation(args.candidate)
        report = compare(reference, candidate, limits)
    except (OSError, ValueError, TypeError, OverflowError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
        report = {"status": "invalid_input", "input": stage, "reasons": [str(exc)]}
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return {"pass": 0, "fail": 1}.get(report["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
