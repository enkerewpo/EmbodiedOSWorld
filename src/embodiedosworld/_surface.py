"""Surface nets on a Gaussian-smoothed grid. Vertices are in world meters."""
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates


def surface(positions, spacing):
    """Indexed water mesh in meters, vertex normals and zero-based triangles."""
    x = np.asarray(positions, np.float64)
    if x.ndim != 2 or x.shape[1] != 3 or not np.isfinite(x).all():
        raise ValueError("Expected finite N by 3 liquid positions")
    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("Expected positive finite liquid spacing")
    if not len(x):
        return np.empty((0, 3), "f"), np.empty((0, 3), "f"), np.empty((0, 3), "i")
    h = spacing * .86
    # Separate remote splashes before allocating a density grid. Coarsen a
    # spatially continuous long stream only if it exceeds the grid budget.
    span = np.ptp(x, axis=0)
    while np.prod(span / h + 24) > 6_000_000:
        for axis in np.argsort(-span):
            order = np.argsort(x[:, axis])
            gaps = np.diff(x[order, axis])
            cut = np.argmax(gaps)
            if gaps[cut] > 24*h:
                v, n, f = surface(x[order[:cut+1]], spacing)
                w, m, g = surface(x[order[cut+1:]], spacing)
                return np.vstack((v, w)), np.vstack((n, m)), np.vstack((f, g+len(v)))
        h *= 1.2
    origin = np.floor(x.min(0) / h) - 11
    p = x / h - origin
    base = p.astype(np.int32)
    grid = np.zeros(base.max(0) + 13, np.float32)
    corners = np.indices((2, 2, 2)).reshape(3, -1).T
    for c in corners:
        weights = np.prod(1 - abs(p - (base + c)), axis=1)
        np.add.at(grid, tuple((base+c).T), weights)
    # A shallow sheet exposes radial variations in particle packing as
    # spokes. Smooth horizontally where the broad kernel finds a pool,
    # retaining the narrow kernel on small drops, streams and pool edges.
    field = gaussian_filter(grid, .84)
    if min(grid.shape[:2]) > 36:
        broad = gaussian_filter(grid, (2.4, 2.4, .84))
        confidence = np.clip((broad.max(axis=2, keepdims=True)-.10)/.20, 0, 1)
        field += (broad-field) * confidence
    # The midpoint keeps both sides of an edge away from vertex ties.
    occupied = max(1, min(grid.size-1, round(len(x)*(spacing/h)**3)))
    ranked = np.partition(field.ravel(), [-occupied-1, -occupied])
    threshold = .5*(ranked[-occupied-1] + ranked[-occupied])
    field -= max(threshold * .999999, field.max() * 1e-6)
    # Each crossing grid edge owns one quad, with one vertex per incident cell.
    cells, cuts = [], []
    inside = field > 0
    for a, b, c in (
        np.roll(np.eye(3, dtype=int), -i, axis=0) for i in range(3)
    ):
        ijk = np.argwhere(np.diff(inside, axis=int(a.argmax())))
        near = field[tuple(ijk.T)]
        far = field[tuple((ijk + a).T)]
        cuts.append(ijk + a * (near / (near - far))[:, None])
        quad = ijk[:, None, :] - np.array([[0, 0, 0], b, b+c, c])
        quad[near < 0] = quad[near < 0, ::-1]
        cells.append(quad)
    flat = np.ravel_multi_index(tuple(np.concatenate(cells).transpose(2, 0, 1)), grid.shape)
    _, ids, counts = np.unique(flat.ravel(), return_inverse=True, return_counts=True)
    pos = np.stack([np.bincount(ids, v.repeat(4)) / counts for v in np.concatenate(cuts).T], axis=1)
    q = ids.reshape(-1, 4)
    f = q[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)
    v = (pos + origin) * h
    # A continuous density normal avoids highlights following the diagonal
    # chosen to triangulate each quad, especially at grazing view angles.
    n = -np.column_stack([map_coordinates(np.gradient(field, axis=i), pos.T, order=1)
                          for i in range(3)])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)
    return v.astype("f"), n, f.astype("i")
