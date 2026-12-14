"""Optional PBF solver coupled to MuJoCo in SI units. See docs/liquid.md."""
import ctypes as ct
from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import weakref

import mujoco as mj
import numpy as np

from .surface_net import surface

_G = mj.mjtGeom
_KINDS = {_G.mjGEOM_PLANE: 0, _G.mjGEOM_BOX: 1, _G.mjGEOM_CYLINDER: 2,
          _G.mjGEOM_CAPSULE: 3, _G.mjGEOM_SPHERE: 3, _G.mjGEOM_MESH: 4}
_VESSELS = ("cup", "glass", "bowl", "mug", "bottle", "sink")


def _nvcc():
    return shutil.which("nvcc") or shutil.which("/usr/local/cuda/bin/nvcc")


@lru_cache(maxsize=2)
def _library(backend):
    # Keep the package tree read-only. Each loaded library can serve multiple
    # simultaneous scenes, with a different native state handle per scene.
    if backend == "cuda":
        if not _nvcc():
            raise RuntimeError("CUDA liquid requires nvcc on PATH or in /usr/local/cuda/bin")
        command = [_nvcc(), "-x", "cu", "-arch=native", "-Xcompiler", "-fPIC"]
    else:
        command = [os.environ.get("CXX", "c++"), "-static" if sys.platform == "win32" else "-fPIC"]
    with tempfile.TemporaryDirectory(prefix="eow-pbf-", ignore_cleanup_errors=sys.platform == "win32") as path:
        target = Path(path) / "pbf.so"
        subprocess.run([*command, "-std=c++17", "-O3", "-shared",
                        Path(__file__).with_name("pbf.cpp"), "-o", target], check=True)
        lib = ct.CDLL(str(target))
    ptr, integer = ct.c_void_p, ct.c_int
    lib.initialize.argtypes = [ct.POINTER(ptr), integer, ct.c_float, ct.c_float,
                               ptr, integer, integer, ptr, integer, ptr, ptr]
    lib.step.argtypes = [ptr] * 4
    lib.destroy.argtypes = [ptr]
    lib.destroy.restype = None
    return lib


def _faces(model, i):
    # MuJoCo collides against the convex hull of each mesh geom. The mesh
    # vertices already include the asset scale and compiler recentering.
    from scipy.spatial import ConvexHull
    k = model.geom_dataid[i]
    start = model.mesh_vertadr[k]
    vertices = model.mesh_vert[start:start+model.mesh_vertnum[k]]
    hull = ConvexHull(vertices)
    for (a, b, c), normal in zip(vertices[hull.simplices], hull.equations[:, :3]):
        if np.dot(np.cross(b-a, c-a), normal) < 0:
            b, c = c, b
        yield [*normal, *a, *b, *c]


def _geometry(model):
    vessels, groups, supports = {}, {0: []}, []
    for i in range(model.ngeom):
        if not (model.geom_contype[i] or model.geom_conaffinity[i]):
            continue
        j = int(model.geom_bodyid[i])
        name = model.body(j).name
        if name.rstrip("0123456789") in _VESSELS:
            if not name.startswith("bottle") or mj.mj_name2id(
                    model, mj.mjtObj.mjOBJ_SITE, name+"_inside") >= 0:
                vessels[name] = j
        elif name == "counter" or model.geom(i).name in ("table", "floor"):
            supports.append(i)
        else:
            continue
        groups.setdefault(j, []).append(i)
    bodies = np.zeros((len(groups), 18), np.float32)
    shapes, faces, panels = [], [], {}
    for row, indices in zip(bodies, groups.values()):
        row.view(np.int32)[16] = len(shapes)
        for i in indices:
            kind = _KINDS.get(_G(model.geom_type[i]))
            if kind is None:
                raise ValueError(f"Unsupported liquid collision geom {i}")
            rotation = np.empty(9)
            mj.mju_quat2Mat(rotation, model.geom_quat[i])
            axes = rotation.reshape(3, 3).T
            shape = np.zeros(18, np.float32)
            shape[:3] = model.geom_pos[i]
            shape[3:12] = axes.ravel()
            shape[12:15] = model.geom_size[i]
            if model.geom_type[i] == _G.mjGEOM_SPHERE:
                shape[13] = 0
            first = len(faces)
            if kind == 4:
                triangles = np.asarray(list(_faces(model, i)))
                faces.extend(triangles)
                center, half = model.geom_aabb[i].reshape(2, 3)
                shape[12:15] = abs(center) + half
                # Transform oriented collision faces back into the body
                # frame to recover each wall's actual inward-facing plane.
                normals = triangles[:, :3] @ axes
                points = triangles[:, 3:6] @ axes + model.geom_pos[i]
                panels[i] = normals, points
            shape.view(np.int32)[15:] = kind, first, len(faces)
            shapes.append(shape)
            radius = np.linalg.norm(model.geom_pos[i]) + model.geom_rbound[i]
            row[15] = max(row[15], radius if kind else np.inf)
        row.view(np.int32)[17] = len(shapes)
    interiors = {name: _Interior(model, name, j, groups[j], panels) for name, j in vessels.items()}
    return (np.asarray(list(groups)), bodies, np.asarray(shapes, np.float32),
            np.asarray(faces, np.float32), interiors, supports)


class _Interior:
    """Liquid membership in local coordinates, independent of world tilt."""
    def __init__(self, model, name, body, indices, panels):
        self.body = body
        self.center = np.zeros(3)
        self.planes = None
        self.box = False
        try:
            site = model.site(name + "_inside")
        except KeyError:
            site = None
        if site is not None:
            self.center = site.pos.copy()
            if site.type[0] == _G.mjGEOM_BOX:
                self.box = True
                self.width, self.depth, self.height = site.size
                return
            self.width = self.depth = site.size[0]
            self.height = site.size[1]
        # Mesh wall panels can slope up and outward. Pick their faces
        # looking toward the vessel axis. Horizontal floor/lid faces and
        # handle boxes do not contribute to lateral membership.
        planes = []
        for i in indices:
            if i not in panels:
                continue
            normals, points = panels[i]
            radial = points[:, :2].mean(0) - self.center[:2]
            if np.linalg.norm(radial) < 1e-6:
                continue
            facing = -normals[:, :2] @ radial / np.linalg.norm(radial)
            k = np.argmax(facing)
            if facing[k] > .25:
                outward = -normals[k]
                planes.append([*outward, outward @ (points[k]-self.center)])
        if len(planes) >= 3 and site is not None:
            self.planes = np.asarray(planes)
            return
        walls = [i for i in indices if model.geom_type[i] == _G.mjGEOM_BOX]
        disks = [i for i in indices if model.geom_type[i] == _G.mjGEOM_CYLINDER]
        if len(walls) >= 4 and disks:
            bottom = model.geom_pos[disks[0], 2] + model.geom_size[disks[0], 1]
            top = max(model.geom_pos[i, 2] + model.geom_size[i, 2] for i in walls)
            self.center[2] = .5 * (bottom + top)
            self.height = .5 * (top - bottom)
            offsets = model.geom_pos[walls, :2] - self.center[:2]
            radii = np.linalg.norm(offsets, axis=1)
            apothems = radii - model.geom_size[walls, :2].min(axis=1)
            self.planes = np.column_stack((offsets/radii[:, None], np.zeros(len(walls)), apothems))
            self.width = self.depth = apothems.max()
        elif site is None:
            raise ValueError(f"Specify an interior site named {name}_inside")

    def _lateral(self, p, margin=0.):
        if self.planes is not None:
            return (p @ self.planes[:, :3].T <= self.planes[:, 3]-margin).all(axis=1)
        if self.box:
            return (abs(p[:, :2]) <= np.array([self.width, self.depth])-margin).all(axis=1)
        return np.linalg.norm(p[:, :2], axis=1) <= self.width-margin

    def contains(self, data, x):
        j = self.body
        p = (x - data.xpos[j]) @ data.xmat[j].reshape(3, 3) - self.center
        return (abs(p[:, 2]) <= self.height) & self._lateral(p)

    def seed(self, data, n, dx):
        def axis(radius):
            m = int(radius / dx)
            return np.arange(-m, m+1) * dx
        xy = np.stack(np.meshgrid(axis(self.width), axis(self.depth)), -1).reshape(-1, 2)
        np.random.default_rng(6).shuffle(xy)
        layers, available = [], 0
        for z in np.arange(.5*dx, 2*self.height, dx):
            layer = np.column_stack((xy, np.full(len(xy), z-self.height)))
            layer = layer[self._lateral(layer, .49*dx)]
            layers.append(layer)
            available += len(layer)
            if available >= n:
                break
        if available < n:
            raise ValueError("Liquid fill exceeds the source vessel")
        p = np.concatenate(layers)[:n] + self.center
        j = self.body
        world = p @ data.xmat[j].reshape(3, 3).T + data.xpos[j]
        return np.ascontiguousarray(world, dtype=np.float32)


class Liquid:
    """Equal-mass samples with per-body reaction wrenches in world axes."""
    def __init__(self, model, data, *, particles=1024, backend="auto",
                 volume_ml=110., source="cup"):
        if type(particles) is not int or not 1 <= particles <= 1_000_000:
            raise ValueError("Expected 1 to 1000000 liquid particles")
        if not np.isfinite(volume_ml) or volume_ml <= 0:
            raise ValueError("Expected positive finite volume_ml")
        if backend == "auto":
            visible = os.environ.get("CUDA_VISIBLE_DEVICES") not in ("", "-1")
            backend = "cuda" if sys.platform == "linux" and visible and _nvcc() else "cpu"
        if backend not in ("cpu", "cuda"):
            raise ValueError("Expected liquid backend auto, cpu or cuda")
        self.model, self.data, self.backend = model, data, backend
        self.particles, self.source, self.volume_ml = particles, source, float(volume_ml)
        self.spacing = (volume_ml * 1e-6 / particles) ** (1/3)
        (self._ids, self._bodies, self._shapes, self._faces,
         self._vessels, self._supports) = _geometry(model)
        if source not in self._vessels:
            raise ValueError(f"Unknown liquid source {source}")
        self._loads = np.zeros((len(self._ids)*2+1, 3), np.float32)
        self._forces = self._loads[:-1].reshape(-1, 6)
        self.wrenches = {model.body(j).name: f for j, f in zip(self._ids, self._forces)
                         if model.body(j).name in self._vessels}
        self._release = None
        self.reset()

    def reset(self):
        """Refill the source in its current pose, with zero fluid velocity."""
        self.close()
        self._mesh = None
        self._loads.fill(0)
        self._x = self._vessels[self.source].seed(self.data, self.particles, self.spacing)
        self._lib = _library(self.backend)
        self._handle = ct.c_void_p()
        dt = self.model.opt.timestep
        gravity = np.asarray(self.model.opt.gravity, np.float32)
        self._scale = .001 * self.volume_ml / self.particles / dt**2
        result = self._lib.initialize(
            ct.byref(self._handle), self.particles, self.spacing, dt, self._x.ctypes.data,
            len(self._ids), len(self._shapes), self._shapes.ctypes.data,
            len(self._faces), self._faces.ctypes.data, gravity.ctypes.data)
        self._release = weakref.finalize(self, self._lib.destroy, self._handle)
        if result:
            self.close()
            raise RuntimeError(f"Could not initialize {self.backend} liquid solver")

    def close(self):
        if self._release is not None:
            self._release()
            self._release = None

    @property
    def positions(self):
        """Read-only view in world meters. Copy it before the next step."""
        result = self._x.view()
        result.flags.writeable = False
        return result

    def step(self):
        """Advance both solvers one step. Preserve caller-applied forces."""
        if self._release is None:
            raise RuntimeError("Liquid solver is closed")
        m, d, ids = self.model, self.data, self._ids
        mj.mj_step1(m, d)
        self._bodies[:, :3] = d.xpos[ids]
        self._bodies[:, 3:12] = d.xmat[ids].reshape(-1, 3, 3).transpose(0, 2, 1).reshape(-1, 9)
        self._bodies[:, 12:15] = d.xipos[ids]
        self._mesh = None
        result = self._lib.step(self._handle, self._bodies.ctypes.data,
                                self._loads.ctypes.data, self._x.ctypes.data)
        if result:
            self.close()
            raise RuntimeError("PBF neighbor overflow" if result > 0 else "PBF CUDA failure")
        self._forces *= self._scale
        external = d.xfrc_applied[ids]
        d.xfrc_applied[ids] += self._forces
        try:
            mj.mj_step2(m, d)
        finally:
            d.xfrc_applied[ids] = external

    def counts(self):
        """Partition particle centers once. Small vessels take priority inside a sink."""
        d, m, x = self.data, self.model, self._x
        if not np.isfinite(x).all():
            raise FloatingPointError("Nonfinite liquid position")
        remaining = np.ones(len(x), bool)
        counts = {}
        for name in sorted(self._vessels, key=lambda key: key == "sink"):
            inside = self._vessels[name].contains(d, x) & remaining
            counts[name] = int(inside.sum())
            remaining &= ~inside
        points = x[remaining]
        spill = np.zeros(len(points), bool)
        for i in self._supports:
            p = (points-d.geom_xpos[i]) @ d.geom_xmat[i].reshape(3, 3)
            if m.geom_type[i] == _G.mjGEOM_PLANE:
                spill |= p[:, 2] <= self.spacing
            else:
                spill |= (abs(p) <= m.geom_size[i]+self.spacing).all(axis=1)
        counts["spilled"] = int(spill.sum())
        counts["flight"] = len(points) - counts["spilled"]
        return counts

    def volumes(self):
        """Instantaneous equal-sample volumes in mL, including spilled and flight."""
        return {k: self.volume_ml * n / self.particles for k, n in self.counts().items()}

    def mesh(self):
        """Return one shared indexed surface per step for all views."""
        if self._mesh is None:
            self._mesh = surface(self._x, self.spacing)
        return self._mesh
