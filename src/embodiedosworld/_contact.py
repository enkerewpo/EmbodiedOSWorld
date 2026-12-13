"""Short-range receiver occlusion for gaps smaller than a shadow-map texel."""
import numpy as np


class Contacts:
    """Analytic footprints on the countertop and under the mobile base.

    Each footprint fades and spreads with clearance. Clip the countertop mask
    at the physical edges so a lifted or dropped object leaves no decal.
    """
    def __init__(self, model):
        table = model.geom("table")
        self.center = table.pos.copy()
        self.center[2] += table.size[2]
        self.size = table.size[:2].copy()
        self.bodies = []
        for name, radius in (("block0", .024), ("block1", .024), ("cup", .027),
                             ("cup2", .027), ("glass", .026), ("mug", .031), ("bowl", .064)):
            # Legacy bead episodes have no glass or second cup.
            try:
                body = model.body(name)
            except KeyError:
                continue
            self.bodies.append((body.id, radius, name.startswith("block")))
        self.previous = None

    def mask(self, data):
        poses = np.array([np.r_[data.xpos[i], data.xmat[i, :2]] for i, _, _ in self.bodies])
        if self.previous is not None and np.array_equal(poses, self.previous):
            return None
        self.previous = poses
        w, h = 320, 480
        scale = np.array([w, h])/(2*self.size)
        values = np.zeros((h, w), "f")
        for (_, radius, square), pose in zip(self.bodies, poses):
            x, y, z = pose[:3]-self.center
            clearance = z-radius if square else z
            if not -.01 <= clearance < .12:
                continue
            gap = max(0., clearance)
            spread = .006 + .32*gap
            cx, cy = (np.array([x, y])+self.size)*scale
            reach = radius*1.9 + 3*spread
            x0, x1 = np.clip(np.rint(cx+np.array([-1, 1])*scale[0]*reach).astype(int), 0, w)
            y0, y1 = np.clip(np.rint(cy+np.array([-1, 1])*scale[1]*reach).astype(int), 0, h)
            if x0 == x1 or y0 == y1:
                continue
            u = (np.arange(x0, x1, dtype="f")+.5-cx)/scale[0]
            v = (np.arange(y0, y1, dtype="f")[:, None]+.5-cy)/scale[1]
            if square:
                c, s = pose[3:]
                distance = np.maximum(abs(c*u-s*v), abs(s*u+c*v))
            else:
                distance = np.hypot(u, v)
            edge = np.maximum(distance-radius*.92, 0)
            strength = (.68*np.exp(-edge/spread) +
                        .28*np.exp(-edge/(spread+radius*.30))) * np.exp(-gap/.032)
            patch = values[y0:y1, x0:x1]
            np.maximum(patch, strength, out=patch)
        return (values*255).astype("uint8")


def plane(center, size):
    u = np.array([[0., 0.], [1., 0.], [1., 1.], [0., 1.]])
    p = np.column_stack(((u*2-1)*size, np.full(4, .00025))) + center
    return p, np.tile([0., 0., 1.], (4, 1)), u, np.array([[0, 1, 2], [2, 3, 0]])
