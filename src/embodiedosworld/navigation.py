"""Pose goals for robots that move around. Plan against simulated range returns in local odometry."""
import heapq
import math

import mujoco as mj
import numpy as np
from scipy.ndimage import distance_transform_edt

STEP = .05
ANGLES = np.arange(360) * math.pi / 180
RAYS = np.column_stack((np.cos(ANGLES), np.sin(ANGLES), np.zeros(360)))
NEIGHBORS = [(i, j, math.hypot(i, j)) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]


def scan(sim, yaw):
    """One scan from the laser of the base. Discard all hit IDs."""
    body = sim.data.body(sim.robot.base)
    axes = body.xmat.reshape(3, 3)
    if sim.base.level:
        c, s = axes[:2, 0]/np.linalg.norm(axes[:2, 0])
        axes = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    rays = RAYS @ axes.T
    d = np.empty(len(rays))
    mj.mj_multiRay(sim.model, sim.data, body.xpos + [0, 0, sim.base.laser], rays.ravel(), sim.base.sees, True,
                   body.id, np.empty(len(d), np.int32), d, None, len(d), 6.)
    keep = (d > 0) & (d <= 6)
    a = ANGLES[keep] + yaw
    return d[keep, None] * np.column_stack((np.cos(a), np.sin(a)))


def waypoint(points, target, radius):
    """Inflate the current scan by the base footprint, then take a short A* lookahead."""
    center = 120
    n = 2*center + 1
    free = np.ones((n, n), dtype=bool)
    if len(points):
        cells = np.rint(points / STEP).astype(int) + center
        free[tuple(cells.T)] = False
        free = distance_transform_edt(free)*STEP > radius
    start = (center, center)
    far = max(map(abs, target)) / (STEP*center)
    goal = tuple(np.rint(np.array(target)/max(far, 1)/STEP).astype(int) + center)
    if far > 1 and not free[goal] and free.any():
        # Head for the free spot nearest to the edge of the scan. Later scans see the rest of the way.
        spots = np.argwhere(free)
        goal = tuple(map(int, spots[np.argmin(np.linalg.norm(spots - goal, axis=1))]))
    if not free[goal] or not free[start]:
        return None
    queue, cost, parent = [(0, start)], {start: 0}, {}
    while queue:
        score, node = heapq.heappop(queue)
        if node == goal:
            path = []
            while node != start:
                path.append(node)
                node = parent[node]
            if len(path) <= 2 and far <= 1:
                return target
            return (np.array(path[-2:][0]) - center) * STEP if path else None
        if score > cost[node] + math.dist(node, goal):
            continue
        x, y = node
        for dx, dy, length in NEIGHBORS:
            i, j = neighbor = (x+dx, y+dy)
            if not (0 <= i < n and 0 <= j < n and free[i, j] and free[i, y] and free[x, j]):
                continue
            new = cost[node]+length
            if new < cost.get(neighbor, math.inf):
                parent[neighbor], cost[neighbor] = node, new
                heapq.heappush(queue, (new + math.dist(neighbor, goal), neighbor))
    return None
