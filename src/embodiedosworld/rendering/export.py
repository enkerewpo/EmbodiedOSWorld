"""Export visible MuJoCo geometry once and stream world poses for offline rendering."""
import base64
import gzip
import io
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from ..downloads import pack


_G = mj.mjtGeom


def _y_up(v):
    """Change basis from MuJoCo Z-up to glTF Y-up."""
    return np.asarray(v)[..., [0, 2, 1]] * [1, 1, -1]


def _transform(pos, quat):
    w, x, y, z = quat
    return {"translation": _y_up(pos).tolist(), "rotation": [x, z, -y, w]}


def _round_mesh(kind, size, segments=32, *, quadrant=8):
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
            for a in np.linspace((side-1)*np.pi/4, (side+1)*np.pi/4, quadrant+1):
                if not h and side == 1 and a == 0:
                    continue
                x, z = np.cos(a), np.sin(a)
                profile.append((x, z + side*h/r, x, z))

    points, normals, faces = [], [], []
    last = previous = None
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


def _unit_box():
    """Corners, normals, texture corners and the two axes each texture follows, for a box of half size one."""
    p, n, uv, axes, f = [], [], [], [], []
    for axis in range(3):
        for sign in [-1, 1]:
            k = len(p)
            for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
                p.append(np.roll([sign, sign * u, v], axis))
                n.append(np.roll([sign, 0, 0], axis))
                uv.append((u + 1, v + 1))
                axes.append(((axis + 1) % 3, (axis + 2) % 3))
            f.extend([[k, k + 1, k + 2], [k, k + 2, k + 3]])
    return tuple(map(np.asarray, (p, n, uv, axes, f)))


_UNIT_BOX = _unit_box()


def _box(size, repeat):
    p, n, uv, axes, f = _UNIT_BOX
    return p * size, f.copy(), n.copy(), uv * np.asarray(size)[axes] * np.asarray(repeat)[:2]


def _appearance(model, i):
    mat, rgba = model.geom_matid[i], model.geom_rgba[i]
    body = model.body(model.geom_bodyid[i]).name
    if mat >= 0 and np.array_equal(rgba, [.5, .5, .5, 1]):
        rgba = model.mat_rgba[mat]
    rough, metal = .37, 0.
    if mat >= 0:
        name = model.mat(mat).name.lower()
        metal = .78 if any(k in name for k in ("silver", "metal", "gray70")) else .04
        rough = .28 if min(rgba[:3]) > .55 else .47
        if model.mat_metallic[mat] >= 0:
            metal = float(model.mat_metallic[mat])
        if model.mat_roughness[mat] >= 0:
            rough = float(model.mat_roughness[mat])
    if body == "glass":
        rough, metal = .09, 0.
    elif body.startswith("block"):
        rough = .29
    elif body in ("cup", "mug", "bowl"):
        rough = .22
    if _projected(model, mat):
        rgba = np.ones(4)
    return rgba, rough, metal


def _projected(model, mat):
    return (mat >= 0 and model.mat_texid[mat, mj.mjtTextureRole.mjTEXROLE_USER] >= 0
            and model.mat(mat).name.startswith("tiago_"))


def _texture_id(model, i):
    mat = model.geom_matid[i]
    if mat < 0:
        return -1
    if _projected(model, mat):
        return model.mat_texid[mat, mj.mjtTextureRole.mjTEXROLE_USER]
    tex = model.mat_texid[mat, mj.mjtTextureRole.mjTEXROLE_RGB]
    if tex < 0 or model.tex_type[tex] != mj.mjtTexture.mjTEXTURE_2D:
        return -1
    if model.geom_type[i] == _G.mjGEOM_BOX:
        return tex
    if model.geom_type[i] == _G.mjGEOM_MESH and model.mesh_texcoordadr[model.geom_dataid[i]] >= 0:
        return tex
    return -1


def _pixels(model, tex):
    w, h = int(model.tex_width[tex]), int(model.tex_height[tex])
    c, start = int(model.tex_nchannel[tex]), model.tex_adr[tex]
    return model.tex_data[start:start+w*h*c].reshape(h, w, c)


def _geometry(model, i):
    kind, size = _G(model.geom_type[i]), model.geom_size[i]
    if kind == _G.mjGEOM_MESH:
        mesh = model.geom_dataid[i]
        start = model.mesh_faceadr[mesh]
        faces = slice(start, start + model.mesh_facenum[mesh])
        # MuJoCo indexes vertex positions and normals independently, glTF jointly.
        vertices = model.mesh_face[faces].ravel().astype(np.int64)
        normals = model.mesh_facenormal[faces].ravel()
        if _projected(model, model.geom_matid[i]):
            from ..robots.tiago_finishes import project
            points = model.mesh_vert[model.mesh_vertadr[mesh] + vertices]
            directions = model.mesh_normal[model.mesh_normaladr[mesh] + normals]
            return points, np.arange(len(points)), directions, project(model, mesh, points)
        surface = model.mesh(mesh).name.startswith("surface_")
        if surface or _texture_id(model, i) >= 0:
            # UVs split vertices independently of normals, including at seams.
            uv = model.mesh_facetexcoord[faces].ravel()
            keys, indices = np.unique(np.stack((vertices, normals, uv), axis=1),
                                      axis=0, return_inverse=True)
            points = model.mesh_vert[model.mesh_vertadr[mesh] + keys[:, 0]]
            directions = model.mesh_normal[model.mesh_normaladr[mesh] + keys[:, 1]]
            coords = model.mesh_texcoord[model.mesh_texcoordadr[mesh] + keys[:, 2]]
            repeat = 1 if surface else model.mat_texrepeat[model.geom_matid[i]]
            return points, indices, directions, coords * repeat
        pairs, indices = np.unique((vertices << 32) | normals, return_inverse=True)
        points = model.mesh_vert[model.mesh_vertadr[mesh] + (pairs >> 32)]
        directions = model.mesh_normal[model.mesh_normaladr[mesh] + (pairs & 0xffffffff)]
        return points, indices, directions, None
    if kind == _G.mjGEOM_BOX:
        repeat = model.mat_texrepeat[model.geom_matid[i]] if _texture_id(model, i) >= 0 else [1/.85]*2
        points, faces, normals, uv = _box(size, repeat)
        if _projected(model, model.geom_matid[i]):
            uv[:, 0] = .5
            uv[:, 1] = points[:, 2] / .019
        return points, faces, normals, uv
    if kind == _G.mjGEOM_PLANE:
        corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
        xy = corners * np.where(size[:2] > 0, size[:2], 5.)
        return np.column_stack([xy, np.zeros(4)]), [0, 1, 2, 0, 2, 3], None, None
    if kind in (_G.mjGEOM_SPHERE, _G.mjGEOM_ELLIPSOID, _G.mjGEOM_CAPSULE,
                _G.mjGEOM_CYLINDER):
        return (*_round_mesh(kind, size), None)
    raise ValueError(f"Unsupported visible geometry: {kind.name}")


class _Scene:
    def __init__(self, model, binary):
        self.model, self.binary = model, binary
        self.materials, self.meshes, self.textures = {}, {}, {}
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

        if tex in self.textures:
            return self.textures[tex]
        if isinstance(tex, str):
            asset = pack("studio") / f"wood_table_001_{tex}_1k.jpg"
            uri = "data:image/jpeg;base64," + base64.b64encode(asset.read_bytes()).decode()
        else:
            png = io.BytesIO()
            Image.fromarray(_pixels(self.model, tex)).save(png, format="PNG")
            uri = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
        index = len(self.doc.setdefault("images", []))
        self.doc["images"].append({"uri": uri})
        self.doc.setdefault("textures", []).append({"source": index})
        self.textures[tex] = {"index": index}
        return self.textures[tex]

    def material(self, mat, rgba, geom=None):
        model = self.model
        cloth = geom is None
        if cloth:
            if mat >= 0:
                rgba = model.mat_rgba[mat]
            rough, metal, tex, wood = .85, 0., -1, False
        else:
            rgba, rough, metal = _appearance(model, geom)
            tex = _texture_id(model, geom)
            wood = tex < 0 and model.geom(geom).name == "table"
        if rgba[3] == 0:
            return None
        key = mat, tuple(rgba), rough, metal, cloth, tex, wood
        if key not in self.materials:
            pbr = {"baseColorFactor": rgba.tolist(), "metallicFactor": metal,
                   "roughnessFactor": rough}
            item = {"pbrMetallicRoughness": pbr, "doubleSided": cloth}
            if tex >= 0:
                pbr["baseColorTexture"] = self.texture(tex)
                orm = model.mat_texid[mat, mj.mjtTextureRole.mjTEXROLE_ORM]
                if orm >= 0:
                    pbr["metallicRoughnessTexture"] = self.texture(orm)
            elif wood:
                pbr.update(baseColorFactor=[1., 1., 1., 1.], baseColorTexture=self.texture("diff"),
                           roughnessFactor=1., metallicRoughnessTexture=self.texture("rough"))
                item["normalTexture"] = self.texture("nor_gl")
            if mat >= 0 and model.mat(mat).name.startswith("glass_") and rgba[3] < 1:
                # The real kitchen glass uses alpha live and refraction offline.
                self.doc["extensionsUsed"] = ["KHR_materials_transmission"]
                item["extensions"] = {"KHR_materials_transmission": {"transmissionFactor": .98}}
                pbr["baseColorFactor"][3] = 1.
            elif rgba[3] < 1:
                item["alphaMode"] = "BLEND"
            if mat >= 0:
                item["name"] = model.mat(mat).name
            self.materials[key] = len(self.doc["materials"])
            self.doc["materials"].append(item)
        return self.materials[key]

    def mesh(self, material, points, faces, normals=None, uv=None):
        attributes = {}
        if uv is not None and "baseColorTexture" in self.doc["materials"][material]["pbrMetallicRoughness"]:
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
            material = self.material(mat, model.geom_rgba[i], geom=i)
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
                self.meshes[key] = self.mesh(material, *_geometry(model, i))
            self.node(f"geom_{i}_{model.geom(i).name}", parents[body], mesh=self.meshes[key],
                      **_transform(model.geom_pos[i], model.geom_quat[i]))

        for i in range(model.nflex):
            if not visible.flexgroup[model.flex_group[i]]:
                continue
            if model.flex_dim[i] != 2:
                raise ValueError("Only triangular surface flexes can be exported")
            material = self.material(model.flex_matid[model.flex_elemadr[i]],
                                     model.flex_rgba[i])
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
            if name in ("external", "kitchen", "wrist", "observer"):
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
        self._light_stage = None
        self._light_assets = {}
        self._light_key = None

    def _lighting(self, control, data):
        """Record evaluated emitters, never advance a second replay clock."""
        key = (control.revision, data.qpos.tobytes(), data.mocap_pos.tobytes(),
               data.mocap_quat.tobytes())
        if key == self._light_key:
            return self._light_snapshot
        import shutil
        from pxr import Gf, UsdGeom, UsdLux
        from .lighting import (build_lighting, build_display_settings, lamp_records,
                               lights, update_lamps)
        from .ovrtx_scene import light_transform

        if self._light_stage is None:
            self._light_stage = build_lighting(self.model, data)
            self._light_lamps = lamp_records(self.model)
        stage, env = self._light_stage, control.environment
        sun = UsdLux.DistantLight(stage.GetPrimAtPath('/World/Light_0'))
        sun.GetIntensityAttr().Set(env['sun_power'] / np.pi)
        sun.GetColorAttr().Set(Gf.Vec3f(*env['sun_color']))
        UsdGeom.Xformable(sun).GetOrderedXformOps()[0].Set(
            Gf.Matrix4d(light_transform((0., 0., 0.), env['sun']).tolist()))
        UsdLux.DomeLight(stage.GetPrimAtPath('/World/Environment')).GetTextureFileAttr().Set(env['sky_file'])
        update_lamps(stage, self.model, data, self._light_lamps, env)
        sources = lights(stage)
        for source in sources:
            for asset_key in ('inputs:texture:file', 'inputs:shaping:ies:file'):
                if asset_key not in source:
                    continue
                path = source[asset_key]
                if path not in self._light_assets:
                    relative = Path('lighting') / f'{len(self._light_assets):06d}{Path(path).suffix}'
                    destination = self.directory / relative
                    destination.parent.mkdir(exist_ok=True)
                    shutil.copyfile(path, destination)
                    self._light_assets[path] = str(relative)
                source[asset_key] = self._light_assets[path]
        from ..scenes.light import emission_records, lamp_name
        surfaces = {}
        overrides = env.get('lamp_overrides', {})
        for index, record in enumerate(self._light_lamps):
            joint = record.get('joint')
            on = bool(data.qpos[self.model.joint(joint).qposadr[0]] > 0) if joint else overrides.get(lamp_name(record, index), env['lamps'])
            for name in (record.get('geom'), record.get('glass_geom')):
                if not name:
                    continue
                geom = self.model.geom(name)
                mat = int(geom.matid[0])
                color = self.model.mat_rgba[mat, :3] if mat >= 0 else geom.rgba[:3]
                strength = float(self.model.mat_emission[mat]) if mat >= 0 else 0.
                surfaces[f'geom_{geom.id}_{name}'] = dict(emission=(color * strength * bool(on)).tolist())
        for record in emission_records(self.model):
            name = record['geom']
            on = overrides.get(name, env['lamps'])
            value = dict(emission=[float(c) * bool(on) for c in record['color']])
            if record.get('diffuse') is not None:
                value['diffuse'] = record['diffuse']
            surfaces[f'geom_{self.model.geom(name).id}_{name}'] = value
        self._light_snapshot = dict(sources=sources, settings=build_display_settings(self.model, data), surfaces=surfaces)
        self._light_key = key
        return self._light_snapshot

    def record(self, data, tick, liquid=None):
        # mj_step can leave derived positions one integration step behind qpos.
        d = self._data
        d.qpos[:] = data.qpos
        d.mocap_pos[:] = data.mocap_pos
        d.mocap_quat[:] = data.mocap_quat
        mj.mj_fwdKinematics(self.model, d)
        if self._first:
            with (self.directory / "scene.bin").open("wb") as binary:
                doc = _Scene(self.model, binary).build(d, self._bodies, self._flex)
            (self.directory / "scene.gltf").write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
            self._first = False
        row = {"tick": int(tick), "time": float(data.time),
               "bodies": {k: d.xpos[i].tolist() + d.xquat[i].tolist()
                          for k, i in self._bodies.items()},
               "flex": {k: d.flexvert_xpos[s].tolist() for k, s in self._flex.items()}}
        from ..scenes.light import get
        control = get(self.model)
        if control is not None and control.state is not None:
            row["light"] = control.state
            row["lighting"] = self._lighting(control, d)
        if mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_CAMERA, "wrist") >= 0:
            wrist = d.camera("wrist")
            quat = np.empty(4)
            mj.mju_mat2Quat(quat, wrist.xmat)
            row["wrist"] = wrist.xpos.tolist() + quat.tolist()
        if liquid is not None:
            vertices, normals, faces = liquid.mesh()
            directory = self.directory / "liquid"
            directory.mkdir(exist_ok=True)
            extra = {"normals": normals} if normals is not None else {}
            np.savez(directory / f"{tick:09d}.npz", vertices=vertices, faces=faces, **extra)
        self._track.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")

    def close(self):
        self._track.close()
