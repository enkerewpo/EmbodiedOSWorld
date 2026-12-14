"""Puts solid shapes into a MuJoCo model. Meters, finished floor Z=0.

All coordinates are those of the room or block, also inside parts that move.
"""
import mujoco as mj
import numpy as np

from .materials import FINISH

G = mj.mjtGeom


class Assembly:
    def __init__(self, spec, body, origin, serial, rename=str):
        self.spec, self.body, self.origin, self.serial = spec, body, np.array(origin), serial
        self.rename = rename  # Scene files place several copies of one fixture.

    def part(self, name, xyz, axis=None, limit=1.59, slide=False):
        name = self.rename(name)
        body = self.body.add_body(name=name, pos=xyz-self.origin)
        if axis:
            end = np.degrees(limit) if not slide and self.spec.compiler.degree else limit
            body.add_joint(name=name, axis=axis, limited=True, range=[0, end],
                           type=mj.mjtJoint.mjJNT_SLIDE if slide else mj.mjtJoint.mjJNT_HINGE,
                           frictionloss=.5 if slide else .08, damping=18 if slide else 2)
        return self._child(body, np.array(xyz, float))

    def moved(self, origin):
        """The same body, for shapes that are written with another zero."""
        return self._child(self.body, np.array(origin, float))

    def _child(self, body, origin):
        return Assembly(self.spec, body, origin, self.serial, self.rename)

    def inside(self, xyz, dims):
        self.body.add_site(name=self.body.name+"_inside", type=G.mjGEOM_BOX,
                           pos=xyz-self.origin, size=np.array(dims)/2, rgba=[0]*4)

    def solid(self, finish, kind, size, **kwargs):
        color = FINISH[finish][0]
        self.body.add_geom(name=f"fixture:{finish}:{next(self.serial)}", type=kind, size=size,
                           rgba=[*color, .22 if finish == "pane" else 1], density=520, **kwargs)

    def mesh(self, finish, vertices, faces, uv):
        """Visible, range-sensed surface. Keep concave dressing out of convex contacts."""
        name = f"surface_{finish}_{next(self.serial)}"
        self.spec.add_mesh(name=name, uservert=np.asarray(vertices).ravel(),
                           userface=np.asarray(faces).ravel(), usertexcoord=np.asarray(uv).ravel(),
                           inertia=mj.mjtMeshInertia.mjMESH_INERTIA_CONVEX, smoothnormal=True)
        self.solid(finish, G.mjGEOM_MESH, [0]*3, meshname=name, pos=-self.origin,
                   contype=0, conaffinity=0, mass=0)

    def box(self, finish, xyz, dims, **kwargs):
        self.solid(finish, G.mjGEOM_BOX, np.array(dims)/2, pos=xyz-self.origin, **kwargs)

    def rod(self, finish, a, b, radius):
        self.solid(finish, G.mjGEOM_CYLINDER, [radius, 0, 0],
                   fromto=[*(a-self.origin), *(b-self.origin)])

    def disc(self, finish, x, y, base, h, radius):
        self.rod(finish, (x, y, base), (x, y, base+h), radius)

    def oval(self, finish, xyz, radii, quat=(1, 0, 0, 0)):
        self.solid(finish, G.mjGEOM_ELLIPSOID, radii, pos=xyz-self.origin, quat=quat)

    def handle(self, x, face, z, length=.162, vertical=False, finish="brass", depth=.037):
        tangent = np.array((0, 0, 1) if vertical else (1, 0, 0))
        p = np.array([x, face-depth, z])
        self.rod(finish, p-length/2*tangent, p+length/2*tangent, .007)
        for s in (-1, 1):
            a = p+s*(length/2-.019)*tangent
            self.rod(finish, a, a+[0, depth, 0], .0055)
            self.rod(finish, a+[0, depth-.003, 0], a+[0, depth, 0], .01)
