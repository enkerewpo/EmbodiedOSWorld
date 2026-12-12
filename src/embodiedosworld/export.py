"""Export visible MuJoCo geometry once and stream world poses for offline rendering."""
import base64
import gzip
import io
import json
from pathlib import Path

import mujoco as mj
import numpy as np


_G = mj.mjtGeom


def _y_up(v):
    """Change basis from MuJoCo Z-up to glTF Y-up."""
    return np.asarray(v)[..., [0, 2, 1]] * [1, 1, -1]


def _transform(pos, quat):
    w, x, y, z = quat
    return {"translation": _y_up(pos).tolist(), "rotation": [x, z, -y, w]}


def _round_mesh(kind, size, segments=32):
    """Revolve a profile from the bottom pole to the top, preserving sharp rims."""
    r, h, _ = size
    if kind == _G.mjGEOM_CYLINDER:
        profile = [(0, -h, 0, -1), (r, -h, 0, -1), (r, -h, 1, 0),
                   (r, h, 1, 0), (r, h, 0, 1), (0, h, 0, 1)]
    else:
        if kind != _G.mjGEOM_CAPSULE:
            h = 0
        profile = []
        for side in (-1, 1):
            for a in np.linspace((side-1)*np.pi/4, (side+1)*np.pi/4, 9):
                if not h and side == 1 and a == 0:
                    continue
                x, z = np.cos(a), np.sin(a)
                profile.append((x, z + side*h/r, x, z))

    points, normals, faces = [], [], []
    previous = None
    for radius, z, nx, nz in profile:
        start = len(points)
        count = 1 if radius < 1e-10 else segments
        ring = np.arange(segments) % count + start
        for angle in np.arange(count) * (2*np.pi / count):
            c, s = np.cos(angle), np.sin(angle)
            points.append([radius*c, radius*s, z])
            normals.append([nx*c, nx*s, nz])
        if previous is not None and previous != (radius, z):
            for i in range(segments):
                j = (i+1) % segments
                if last[i] != last[j]:
                    faces.append([last[i], last[j], ring[i]])
                if ring[i] != ring[j]:
                    faces.append([ring[i], last[j], ring[j]])
        last, previous = ring, (radius, z)
    scale = size if kind == _G.mjGEOM_ELLIPSOID else r
    if kind == _G.mjGEOM_CYLINDER:
        scale = 1
    return np.asarray(points)*scale, faces, np.asarray(normals)/scale


def _geometry(model, i):
    kind, size = _G(model.geom_type[i]), model.geom_size[i]
    if kind == _G.mjGEOM_MESH:
        mesh = model.geom_dataid[i]
        start = model.mesh_faceadr[mesh]
        faces = slice(start, start + model.mesh_facenum[mesh])
        # MuJoCo indexes vertex positions and normals independently, glTF jointly.
        vertices = model.mesh_face[faces].ravel().astype(np.int64)
        normals = model.mesh_facenormal[faces].ravel()
        pairs, indices = np.unique((vertices << 32) | normals, return_inverse=True)
        points = model.mesh_vert[model.mesh_vertadr[mesh] + (pairs >> 32)]
        directions = model.mesh_normal[model.mesh_normaladr[mesh] + (pairs & 0xffffffff)]
        return points, indices, directions
    if kind in (_G.mjGEOM_BOX, _G.mjGEOM_PLANE):
        corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
        if kind == _G.mjGEOM_PLANE:
            xy = corners * np.where(size[:2] > 0, size[:2], 5.)
            return np.column_stack([xy, np.zeros(4)]), [0, 1, 2, 0, 2, 3], None
        points = np.column_stack([np.tile(corners, (2, 1)), np.repeat([-1, 1], 4)])
        faces = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]]
        for a in range(4):
            b = (a+1) % 4
            faces.extend([[a, b, a+4], [a+4, b, b+4]])
        return points*size, faces, None
    if kind in (_G.mjGEOM_SPHERE, _G.mjGEOM_ELLIPSOID, _G.mjGEOM_CAPSULE,
                _G.mjGEOM_CYLINDER):
        return _round_mesh(kind, size)
    raise ValueError(f"Unsupported visible geometry: {kind.name}")


class _Scene:
    def __init__(self, model, binary):
        self.model, self.binary = model, binary
        self.materials, self.meshes = {}, {}
        self.doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}],
                    "nodes": [], "meshes": [], "materials": [], "accessors": [],
                    "bufferViews": [], "buffers": [{"uri": "scene.bin"}]}

    def node(self, name, parent=None, **fields):
        nodes = self.doc["nodes"]
        index = len(nodes)
        nodes.append(dict(name=name, **fields))
        if parent is None:
            self.doc["scenes"][0]["nodes"].append(index)
        else:
            nodes[parent].setdefault("children", []).append(index)
        return index

    def accessor(self, values, indices=False):
        values = np.asarray(values, dtype="<u4" if indices else "<f4")
        index = len(self.doc["accessors"])
        self.doc["bufferViews"].append({"buffer": 0, "byteOffset": self.binary.tell(),
                                        "byteLength": values.nbytes,
                                        "target": 34963 if indices else 34962})
        self.binary.write(values.tobytes())
        self.doc["accessors"].append({
            "bufferView": index, "componentType": 5125 if indices else 5126,
            "type": "SCALAR" if indices else f"VEC{values.shape[1]}", "count": len(values),
            "min": np.atleast_1d(values.min(axis=0)).tolist(),
            "max": np.atleast_1d(values.max(axis=0)).tolist()})
        return index

    def texture(self, tex):
        from PIL import Image

        model = self.model
        w, h = int(model.tex_width[tex]), int(model.tex_height[tex])
        c, start = int(model.tex_nchannel[tex]), model.tex_adr[tex]
        pixels = model.tex_data[start:start+w*h*c].reshape(h, w, c)
        png = io.BytesIO()
        Image.fromarray(pixels).save(png, format="PNG")
        uri = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
        index = len(self.doc.setdefault("images", []))
        self.doc["images"].append({"uri": uri})
        self.doc.setdefault("textures", []).append({"source": index})
        return {"index": index}

    def material(self, mat, rgba, cloth=False, box=False):
        model = self.model
        if mat >= 0 and np.array_equal(rgba, [.5, .5, .5, 1]):
            rgba = model.mat_rgba[mat]
        if rgba[3] == 0:
            return None
        role = int(mj.mjtTextureRole.mjTEXROLE_RGB)
        tex = model.mat_texid[mat, role] if mat >= 0 and box else -1
        key = mat, tuple(rgba), cloth, tex
        if key not in self.materials:
            metal = float(model.mat_metallic[mat]) if mat >= 0 else -1
            rough = float(model.mat_roughness[mat]) if mat >= 0 else -1
            pbr = {"baseColorFactor": rgba.tolist(), "metallicFactor": max(0., metal),
                   "roughnessFactor": rough if rough >= 0 else .65}
            if tex >= 0 and int(model.tex_type[tex]) == int(mj.mjtTexture.mjTEXTURE_2D):
                pbr["baseColorTexture"] = self.texture(tex)
            item = {"pbrMetallicRoughness": pbr, "doubleSided": cloth}
            if rgba[3] < 1:
                item["alphaMode"] = "BLEND"
            if mat >= 0:
                item["name"] = model.mat(mat).name
            self.materials[key] = len(self.doc["materials"])
            self.doc["materials"].append(item)
        return self.materials[key]

    def mesh(self, material, points, faces, normals=None, mat=-1):
        attributes = {}
        if "baseColorTexture" in self.doc["materials"][material]["pbrMetallicRoughness"]:
            # Project each box face onto its two in-plane axes. Split the UV seams.
            triangles = points[faces]
            uv = [tri[:, np.ptp(tri, axis=0) > 0] for tri in triangles]
            points = triangles.reshape(-1, 3)
            faces = np.arange(len(points))
            uv = np.vstack(uv) * self.model.mat_texrepeat[mat]
            attributes["TEXCOORD_0"] = self.accessor(uv)
        attributes["POSITION"] = self.accessor(_y_up(points))
        if normals is not None:
            lengths = np.linalg.norm(normals, axis=1, keepdims=True)
            if np.all(lengths > 0):
                attributes["NORMAL"] = self.accessor(_y_up(normals / lengths))
        primitive = {"attributes": attributes, "material": material,
                     "indices": self.accessor(np.ravel(faces), indices=True)}
        self.doc["meshes"].append({"primitives": [primitive]})
        return len(self.doc["meshes"]) - 1

    def build(self, data, bodies, flex):
        model = self.model
        visible = mj.MjvOption()
        parents = {}
        for i in range(model.ngeom):
            if not visible.geomgroup[model.geom_group[i]]:
                continue
            mat = model.geom_matid[i]
            material = self.material(mat, model.geom_rgba[i],
                                     box=int(model.geom_type[i]) == int(_G.mjGEOM_BOX))
            if material is None:
                continue
            body = int(model.geom_bodyid[i])
            if body not in parents:
                name = f"body_{body}_{model.body(body).name}"[:60]
                parents[body] = self.node(name, **_transform(data.xpos[body], data.xquat[body]))
                if body:
                    bodies[name] = body
            key = model.geom_type[i], model.geom_dataid[i], tuple(model.geom_size[i]), material
            if key not in self.meshes:
                self.meshes[key] = self.mesh(material, *_geometry(model, i), mat=mat)
            self.node(f"geom_{i}_{model.geom(i).name}", parents[body], mesh=self.meshes[key],
                      **_transform(model.geom_pos[i], model.geom_quat[i]))

        for i in range(model.nflex):
            if not visible.flexgroup[model.flex_group[i]]:
                continue
            if model.flex_dim[i] != 2:
                raise ValueError("Only triangular surface flexes can be exported")
            material = self.material(model.flex_matid[model.flex_elemadr[i]],
                                     model.flex_rgba[i], cloth=True)
            if material is None:
                continue
            label = mj.mj_id2name(model, mj.mjtObj.mjOBJ_FLEX, i) or ""
            name = f"flex_{i}_{label}"[:60]
            start = model.flex_vertadr[i]
            flex[name] = slice(start, start + model.flex_vertnum[i])
            offset = model.flex_elemdataadr[i]
            faces = model.flex_elem[offset:offset + 3*model.flex_elemnum[i]]
            self.node(name, mesh=self.mesh(material, data.flexvert_xpos[flex[name]], faces))

        for i in range(model.ncam):
            name = model.camera(i).name
            if name in ("external", "kitchen"):
                # Both camera conventions look down local -Z with +Y up.
                quat = np.empty(4)
                axes = data.cam_xmat[i].reshape(3, 3).T
                mj.mju_mat2Quat(quat, _y_up(axes).T.ravel())
                cameras = self.doc.setdefault("cameras", [])
                self.node(name, camera=len(cameras), translation=_y_up(data.cam_xpos[i]).tolist(),
                          rotation=quat[[1, 2, 3, 0]].tolist())
                cameras.append({"type": "perspective", "perspective": {
                    "yfov": np.deg2rad(model.cam_fovy[i]), "znear": .001}})
        self.doc["buffers"][0]["byteLength"] = self.binary.tell()
        return self.doc


class Exporter:
    """Write a glTF snapshot at the first tick, then one compressed pose row per tick."""

    def __init__(self, model, directory):
        self.model = model
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._data = mj.MjData(model)
        self._bodies, self._flex = {}, {}
        stream = gzip.GzipFile(self.directory / "poses.jsonl.gz", "wb", compresslevel=1, mtime=0)
        self._track = io.TextIOWrapper(stream, encoding="utf-8")
        self._first = True

    def record(self, data, tick):
        # mj_step can leave derived positions one integration step behind qpos.
        d = self._data
        d.qpos[:] = data.qpos
        d.mocap_pos[:] = data.mocap_pos
        d.mocap_quat[:] = data.mocap_quat
        mj.mj_fwdKinematics(self.model, d)
        if self._first:
            with (self.directory / "scene.bin").open("wb") as binary:
                doc = _Scene(self.model, binary).build(d, self._bodies, self._flex)
            (self.directory / "scene.gltf").write_text(json.dumps(doc, allow_nan=False))
            self._first = False
        row = {"tick": int(tick), "time": float(data.time),
               "bodies": {k: d.xpos[i].tolist() + d.xquat[i].tolist()
                          for k, i in self._bodies.items()},
               "flex": {k: d.flexvert_xpos[s].tolist() for k, s in self._flex.items()}}
        self._track.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")

    def close(self):
        self._track.close()
