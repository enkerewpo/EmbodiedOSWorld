"""Pure NumPy helpers for masked RGB-D and vertical parallel-jaw proposals."""

import numpy as np


def backproject(depth, K, mask=None, T_world_camera=None):
    """Return Nx3 points from rectified Z depth in metres and pixel intrinsics.

    Convert a millimetre depth PNG to metres first. Pass T_base_camera as
    T_world_camera to express points in the robot base. Omit it for OpenCV
    coordinates (right, down, forward). Missing and nonpositive depth is skipped.
    """
    z = np.asarray(depth, dtype=float)
    k = np.asarray(K, dtype=float)
    if z.ndim != 2 or k.shape != (3, 3) or not np.isfinite(k).all():
        raise ValueError("expected HxW metric depth and finite 3x3 K")
    if min(k[0, 0], k[1, 1]) <= 0 or not np.allclose(k[2], [0, 0, 1]):
        raise ValueError("invalid pinhole intrinsics")
    keep = np.isfinite(z) & (z > 0)
    if mask is not None:
        selected = np.asarray(mask, dtype=bool)
        if selected.shape != z.shape:
            raise ValueError("mask and depth must be aligned")
        keep &= selected
    v, u = np.nonzero(keep)
    pixels = np.column_stack((u, v, np.ones(len(u))))
    points = (pixels @ np.linalg.inv(k).T) * z[v, u, None]
    if T_world_camera is not None:
        t = np.asarray(T_world_camera, dtype=float)
        if (t.shape != (4, 4) or not np.isfinite(t).all()
                or not np.allclose(t[3], [0, 0, 0, 1])):
            raise ValueError("expected a finite 4x4 camera transform")
        points = points @ t[:3, :3].T + t[:3, 3]
    return points


def propose_grasps(points, max_width=0.09, count=5):
    """Rank top-down closures on a segmented object in a Z-up metric frame.

    Positions are jaw centres. Rotation columns are closing, lateral, approach
    axes. Width is the observed span, without opening clearance. Scores rank
    narrow, well-supported spans. Partial views can underestimate thickness.
    Check gripper alignment, clearance and reach before executing any proposal.
    """
    cloud = np.asarray(points, dtype=float)
    if not np.isfinite(max_width) or max_width <= 0 or type(count) is not int or count <= 0:
        raise ValueError("expected positive max_width and integer count")
    if cloud.size == 0:
        return []
    if cloud.ndim != 2 or cloud.shape[1] != 3:
        raise ValueError("expected Nx3 points")
    cloud = cloud[np.isfinite(cloud).all(axis=1)]
    if len(cloud) < 8:
        return []
    lower, upper = np.quantile(cloud[:, 2], [0.02, 0.98])
    height = upper - lower
    # Sample the upper body to avoid the support plane and keep fingers near the top.
    z = upper - min(0.035, 0.45 * height)
    band = cloud[np.abs(cloud[:, 2] - z) <= max(0.01, 0.15 * height), :2]
    if len(band) < 8:
        band = cloud[:, :2]
    center = np.median(band, axis=0)
    xy = band - center
    values, axes = np.linalg.eigh(xy.T @ xy / len(xy))
    if values[0] < 1e-8:
        return []
    angle = np.arctan2(axes[1, 0], axes[0, 0])
    candidates = []
    for theta in angle + np.arange(12) * (np.pi / 12):
        c, s = np.cos(theta), np.sin(theta)
        rotation = np.array([[c, s, 0], [s, -c, 0], [0, 0, -1]])
        local = xy @ rotation[:2, :2]
        low, high = np.quantile(local, [0.01, 0.99], axis=0)
        width = float(high[0] - low[0])
        if not 0.001 < width <= max_width:
            continue
        midpoint = center + rotation[:2, :2] @ ((low + high) / 2)
        edges = np.minimum(local[:, 0] - low[0], high[0] - local[:, 0])
        support = np.mean(edges <= 0.1 * width)
        score = (1.0 - width / max_width) + 0.15 * support
        candidates.append(dict(position=[*midpoint.tolist(), float(z)], rotation=rotation.tolist(),
                               width=width, score=float(score)))
    return sorted(candidates, key=lambda x: x["score"], reverse=True)[:count]
