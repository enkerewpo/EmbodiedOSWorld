"""Read the triangles and materials of a glTF 2.0 file. Positions come out in metres, Z up."""
from functools import lru_cache
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

_TYPES = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
MATERIALS = {}  # material key: colour, roughness, metal and the image files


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
def read(path, files):
    """List of (material key, positions, normals, texture coordinates, triangles)."""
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
        return files[(here/uri).as_posix()]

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
        return str(beside(doc["images"][doc["textures"][slot["index"]]["source"]]["uri"]))

    stem, out = Path(path).stem, []

    def visit(index, frame):
        node = doc["nodes"][index]
        frame = frame @ _matrix(node)
        for part in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else ():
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
            # All textures of a material share one transform here, that of its colour.
            move = surface.get("baseColorTexture", {}).get("extensions", {}).get("KHR_texture_transform")
            if move:
                c, s = np.cos(move.get("rotation", 0)), np.sin(move.get("rotation", 0))
                uv = (uv*move.get("scale", (1, 1)) @ np.array([[c, -s], [s, c]])+move.get("offset", (0, 0))).astype("f4")
            f = values(part["indices"]).reshape(-1, 3) if "indices" in part else np.arange(len(p)).reshape(-1, 3)
            up = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])  # glTF is Y up and faces +z.
            out.append((key, (p @ up).astype("f4"), (n @ up).astype("f4"), uv, f.astype("i4")))
        for child in node.get("children", ()):
            visit(child, frame)

    for index in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        visit(index, np.eye(4))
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
