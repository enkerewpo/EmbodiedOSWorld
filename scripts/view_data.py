"""Browse local recording.v1 episodes on a laptop. No simulator or CDN required."""
import argparse
import base64
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import struct
import sys
from urllib.parse import urlsplit
import webbrowser
from zipfile import BadZipFile

import numpy as np
from scipy.spatial.transform import Rotation


ASSETS = Path(__file__).with_name("viewer")
STATIC = {"": ("index.html", "text/html; charset=utf-8"),
          "viewer.css": ("viewer.css", "text/css"),
          "viewer.js": ("viewer.js", "text/javascript"),
          "scene.js": ("scene.js", "text/javascript")}


def discover(root):
    """Read only metadata when indexing, including when root is a single episode."""
    result = []
    for path in sorted(root.rglob("episode.json")):
        if "privileged" in path.parts:
            continue
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
            if meta.get("schema") != "recording.v1":
                continue
            fields = {key: meta[key] for key in ("task", "robot", "source", "seed", "success", "frames")}
            category = meta.get("verdict", {}).get("failure_category")
            fields["failure_category"] = "" if meta["success"] else category or "unclassified"
            parts = path.parent.relative_to(root).parts
            fields["run"] = "/".join(parts[:-2]) if parts[-2:-1] == ("recordings",) else ""
            result.append((path.parent, dict(fields, id=len(result), name=path.parent.name)))
        except (OSError, ValueError, KeyError, AttributeError) as exc:
            print(f"Skipping {path}: {exc}", file=sys.stderr)
    return result


def samples(folder):
    meta = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    with np.load(folder / "samples.npz") as data:
        keys = ("tick", "q", "dq", "action", "gripper", "tcp", "base", "tcp_target",
                "tcp_valid", "gripper_valid", "joint_target", "instruction", "progress", "odometry")
        tracks = {}
        for name in keys:
            values = data[name]
            if values.dtype.kind == "f" and not np.isfinite(values).all():
                values = np.where(np.isfinite(values), values, None)
            tracks[name] = values.tolist()
    return dict(meta=meta, tracks=tracks)


def frame(folder, index):
    """One response carries all streams, allowing atomic swaps even on slow disks."""
    meta = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    sizes, blobs = [], []
    with np.load(folder / "frames" / f"{index:06d}.npz") as data:
        for camera in meta["cameras"]:
            if not data[camera + "_valid"].item():
                sizes.append(None)
                continue
            rgb = data[camera + "_rgb"]
            depth = data[camera + "_depth"]
            if rgb.shape != (*depth.shape, 3) or depth.ndim != 2 or rgb.dtype != np.uint8:
                raise ValueError(f"Unexpected image format for {camera}")
            sizes.append(depth.shape)
            blobs.extend([rgb.tobytes(), depth.astype("<f4", copy=False).tobytes()])
    header = json.dumps(sizes).encode()
    return b"".join([struct.pack("<I", len(header)), header, *blobs])


def surfaces(folder, names):
    """Sample the exporter's rigid meshes in body-local Z-up coordinates once."""
    scene = json.loads((folder / "scene.gltf").read_text(encoding="utf-8"))
    binary = (folder / "scene.bin").read_bytes()
    rng = np.random.default_rng(0)

    def accessor(index, dtype):
        item = scene["accessors"][index]
        view = scene["bufferViews"][item["bufferView"]]
        return np.frombuffer(binary, dtype, view["byteLength"] // 4, view["byteOffset"]).reshape(-1, 3)

    clouds = {}
    for body in scene["nodes"]:
        if body["name"] not in names:
            continue
        parts = []
        for child in body["children"]:
            node = scene["nodes"][child]
            mesh = scene["meshes"][node["mesh"]]["primitives"][0]
            vertices = accessor(mesh["attributes"]["POSITION"], "<f4")
            triangles = vertices[accessor(mesh["indices"], "<u4")]
            a = triangles[:, 0]
            u, v = triangles[:, 1] - a, triangles[:, 2] - a
            normals = np.cross(u, v)
            area = np.linalg.norm(normals, axis=1).astype(float)
            if not area.sum():
                continue
            count = int(np.clip(area.sum() * 6500, 60, 4500))
            idx = rng.choice(len(area), count, p=area / area.sum())
            weights = rng.dirichlet([1, 1, 1], count)
            xyz = np.einsum("ij,ijk->ik", weights, triangles[idx])
            rotation = Rotation.from_quat(node["rotation"])
            xyz = (rotation.apply(xyz) + node["translation"])[:, [0, 2, 1]] * [1, -1, 1]
            light = rotation.apply(normals[idx] / area[idx, None]) @ [.35, .75, .55]
            material = scene["materials"][mesh["material"]]["pbrMetallicRoughness"]
            color = np.sqrt(material["baseColorFactor"][:3]) * 232
            rgb = (0.77 + 0.22 * light[:, None]) * color + 10
            parts.append(np.column_stack((xyz, rgb)))
        if parts:
            points = np.concatenate(parts).astype("<f4")
            clouds[body["name"]] = base64.b64encode(points.tobytes()).decode()
    return clouds


def replay(folder):
    """Require exact stored tick matches. Never integrate, predict or interpolate."""
    if not json.loads((folder / "episode.json").read_text(encoding="utf-8")).get("privileged"):
        raise ValueError("Privileged replay is disabled")
    with np.load(folder / "samples.npz") as data:
        ticks = data["tick"].tolist()
    folder = folder / "privileged"
    wanted = set(ticks)
    poses = {}
    with gzip.open(folder / "poses.jsonl.gz", "rt", encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["tick"] in wanted:
                poses[row["tick"]] = row["bodies"]
    if missing := wanted - poses.keys():
        raise ValueError(f"Missing privileged pose at tick {min(missing)}")
    return dict(clouds=surfaces(folder, poses[ticks[0]]), poses=[poses[t] for t in ticks])


def handler(episodes):
    class Viewer(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_body(self, kind, body):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",
                                                    f"localhost:{self.server.server_port}"):
                    return self.send_error(403)
                path = urlsplit(self.path).path.removeprefix("/")
                if path in STATIC:
                    file, mime = STATIC[path]
                    return self.send_body(mime, (ASSETS / file).read_bytes())
                if path == "index":
                    payload = [item for folder, item in episodes]
                elif match := re.fullmatch(r"(\d{1,9})/(samples|replay|frame/(\d{1,9}))", path):
                    folder = episodes[int(match[1])][0]
                    if match[3]:
                        return self.send_body("application/octet-stream", frame(folder, int(match[3])))
                    payload = samples(folder) if match[2] == "samples" else replay(folder)
                else:
                    return self.send_error(404)
                self.send_body("application/json", json.dumps(payload, allow_nan=False).encode())
            except (BrokenPipeError, ConnectionResetError):
                pass  # Superseded scrub request.
            except (KeyError, IndexError, OSError, ValueError, TypeError, BadZipFile) as exc:
                print(f"{self.path}: {exc}", file=sys.stderr)
                self.send_error(404, "Unavailable recording data")

    return Viewer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="episode directory or parent containing episodes")
    parser.add_argument("--port", type=int, default=0, help="loopback port (default: automatically assigned)")
    parser.add_argument("--no-browser", action="store_true", help="print the URL without launching a browser")
    args = parser.parse_args()
    episodes = discover(args.root)
    if not episodes:
        parser.error(f"No recording.v1 episodes found under {args.root}")
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler(episodes)) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Viewing {len(episodes)} episode(s) at {url}  (Ctrl+C to stop)", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
