"""Read the triangles and materials of a glTF 2.0 file. Positions come out in meters, Z up."""
from functools import lru_cache
import io
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

_TYPES = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
MATERIALS = {}  # material key: color, roughness, metal and the image files


def _matrix(node):
    if "matrix" in node:
        return np.reshape(node["matrix"], (4, 4)).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    m = np.eye(4)
    m[:3, :3] = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                          [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                          [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])*node.get("scale", (1, 1, 1))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


@lru_cache(maxsize=64)
def read(path, files, only=None):
    """List of (material key, positions, normals, texture coordinates, triangles).

    `only` is the name of one object in the file. It stays where it is in the whole model.
    """
    files = dict(files)
    raw = Path(files[path]).read_bytes()
    chunk = None
    if raw[:4] == b"glTF":
        size = struct.unpack("<I", raw[12:16])[0]
        chunk, raw = raw[28+size:], raw[20:20+size]
    doc = json.loads(raw)
    unknown = set(doc.get("extensionsRequired", ()))-{"KHR_texture_transform"}
    if unknown:
        raise ValueError(f"{path} needs {', '.join(sorted(unknown))}. Export it without compression")
    here = Path(path).parent

    def beside(uri):
        name = (here/uri).as_posix()
        if name not in files:
            raise ValueError(f"{path} needs {name}, which is neither beside block.py nor listed in block.json")
        return files[name]

    buffers = [Path(beside(b["uri"])).read_bytes() if "uri" in b else chunk for b in doc["buffers"]]

    def values(index):
        a = doc["accessors"][index]
        view = doc["bufferViews"][a["bufferView"]]
        kind, width = np.dtype(_TYPES[a["componentType"]]), _WIDTH[a["type"]]
        start = view.get("byteOffset", 0)+a.get("byteOffset", 0)
        stride = view.get("byteStride", kind.itemsize*width)
        data = np.frombuffer(buffers[view["buffer"]], "u1", stride*(a["count"]-1)+kind.itemsize*width, start)
        rows = np.lib.stride_tricks.as_strided(data, (a["count"], kind.itemsize*width), (stride, 1))
        return np.frombuffer(rows.tobytes(), kind).reshape(-1, width)

    def image(slot):
        if slot is None:
            return None
        source = doc["images"][doc["textures"][slot["index"]]["source"]]
        if "uri" in source:
            return str(beside(source["uri"]))
        view = doc["bufferViews"][source["bufferView"]]  # A .glb has its pictures inside.
        start = view.get("byteOffset", 0)
        return io.BytesIO(buffers[view["buffer"]][start:start+view["byteLength"]])

    stem, out = Path(path).stem, []

    def visit(index, frame, wanted):
        node = doc["nodes"][index]
        frame, wanted = frame @ _matrix(node), wanted or node.get("name") == only
        for part in doc["meshes"][node["mesh"]]["primitives"] if wanted and "mesh" in node else ():
            number = part.get("material", -1)
            look = doc["materials"][number] if number >= 0 else {}
            surface = look.get("pbrMetallicRoughness", {})
            key = f"{stem}.{number}"
            MATERIALS[key] = dict(color=tuple(surface.get("baseColorFactor", (1, 1, 1, 1))),
                                  rough=surface.get("roughnessFactor", 1.), metal=surface.get("metallicFactor", 1.),
                                  cut=look.get("alphaMode", "OPAQUE") != "OPAQUE",
                                  maps={role: file for role, file in (
                                      ("color", image(surface.get("baseColorTexture"))),
                                      ("orm", image(surface.get("metallicRoughnessTexture"))),
                                      ("normal", image(look.get("normalTexture")))) if file})
            at = part["attributes"]
            p = values(at["POSITION"]) @ frame[:3, :3].T+frame[:3, 3]
            n = values(at["NORMAL"]) @ np.linalg.inv(frame[:3, :3])
            n = n/np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            uv = values(at["TEXCOORD_0"]).astype("f4") if "TEXCOORD_0" in at else np.zeros((len(p), 2), "f4")
            # All textures of a material share one transform here, that of its color.
            move = surface.get("baseColorTexture", {}).get("extensions", {}).get("KHR_texture_transform")
            if move:
                c, s = np.cos(move.get("rotation", 0)), np.sin(move.get("rotation", 0))
                uv = (uv*move.get("scale", (1, 1)) @ np.array([[c, -s], [s, c]])+move.get("offset", (0, 0))).astype("f4")
            f = values(part["indices"]).reshape(-1, 3) if "indices" in part else np.arange(len(p)).reshape(-1, 3)
            up = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])  # glTF is Y up and faces +z.
            out.append((key, (p @ up).astype("f4"), (n @ up).astype("f4"), uv, f.astype("i4")))
        for child in node.get("children", ()):
            visit(child, frame, wanted)

    for index in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(index, np.eye(4), only is None)
    if not out:
        names = ", ".join(node["name"] for node in doc["nodes"] if "name" in node)
        raise ValueError(f"{path} has no object named {only}. It has {names}")
    return out


def material(part, images, key):
    look = MATERIALS[key]
    part.color, part.rough, part.metal = look["color"], look["rough"], look["metal"]
    for role, file in look["maps"].items():
        name = f"{key}_{role}"
        if name not in images:
            with Image.open(file) as image:
                images[name] = np.asarray(image.convert("RGBA" if role == "color" and look["cut"] else "RGB"))
        part.maps[role] = name
