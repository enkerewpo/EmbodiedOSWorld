"""Download the pinned RoboCasa365 fixture subset. See docs/kitchen.md for credits."""
import argparse
import hashlib
from http.client import IncompleteRead
import json
import os
import tempfile
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request, urlopen

from embodiedosworld import console
from embodiedosworld.downloads import STORE, pack

REV = "8471065f52d088a0070d310c0d6ed599d099089e"
SOURCE = f"https://raw.githubusercontent.com/robocasa/robocasa/{REV}/robocasa/models/assets/fixtures"
ROOT = Path(os.getenv("EMBODIEDOSWORLD_KITCHEN", STORE / "kitchen"))
FILES = {
    "cabinets/cabinet_hinge.xml": (2397, "4ce16373d3ee24485acb4286c44d111247b0ea074ca1aee5ba40a0cf2f50ced6"),
    "cabinets/drawer.xml": (2689, "4472a0e025bde3ad6650129608140a22add1f28c2e5c4d5f0cb8cb6f58565eb6"),
    "cabinets/cabinet_panels/shaker.xml": (1514, "a209d1898b118cba38f1539b445212baefc83afaec76e06ece498115a0374415"),
    "handles/bar_handle.xml": (851, "aa9d55781d56dec86e47412467ac6e0b50254e553afa28e32ac4303ab32b7331"),
    "counters/counter_with_opening/visuals/marble.png": (68301, "f10abb89ca7f2755c350e7519c7f63730f1540b67f990afb02c2b84d0815c251"),
}


def fetch():
    fetch_files(ROOT, SOURCE, FILES, "Kitchen", "RoboCasa365, CC BY 4.0")


def fetch_files(root, source, files, name, about):
    """Verify each file before installation. Interrupted runs reuse good files."""
    def valid(data, size, digest):
        return len(data) == size and hashlib.sha256(data).hexdigest() == digest

    def present(file):
        path = root/file
        return path.is_file() and valid(path.read_bytes(), *files[file])

    def download(file, arrived):
        path = root/file
        size, digest = files[file]
        for attempt in range(3):
            data = b""
            try:
                with urlopen(f"{source}/{file}", timeout=30) as response:
                    while len(data) <= size and (part := response.read(1 << 18)):
                        data += part
                        arrived(len(part))
                if not valid(data, size, digest):
                    raise OSError(f"Size or SHA-256 mismatch for {file}")
                break
            except (OSError, IncompleteRead) as error:
                arrived(-len(data))
                if attempt == 2:
                    raise OSError(f"Could not verify {file}: {error}") from error
                time.sleep(2 ** attempt)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)

    missing = [file for file in files if not present(file)]
    size = sum(files[file][0] for file in missing)
    if missing:
        with console.downloading(name.lower(), size) as arrived, ThreadPoolExecutor(max_workers=6) as pool:
            pending = [pool.submit(download, file, arrived) for file in missing]
            for future in as_completed(pending):
                try:
                    future.result()
                except OSError as error:
                    for job in pending:
                        job.cancel()
                    raise SystemExit(str(error)) from error
    console.step(name, f"{about}, " + (f"{size/1e6:.1f} MB downloaded" if missing else "already downloaded"))


def _range(url, start, end):
    """Request only a contiguous group of pinned DEFLATE payloads."""
    request = Request(url, headers={"Range": f"bytes={start}-{end - 1}"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=50) as response:
                expected = f"bytes {start}-{end - 1}/"
                if response.status != 206 or not response.headers.get(
                        "Content-Range", "").startswith(expected):
                    raise OSError(f"Server did not return range {expected}")
                data = response.read(end - start + 1)
                if len(data) != end - start:
                    raise OSError("Incomplete kitchen asset range")
                return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def _fetch_group(group):
    url, files = group
    missing = []
    for name, offset, compressed, size, digest in files:
        path = ROOT / name
        if (not path.is_file() or path.stat().st_size != size or
                hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            missing.append((path, offset, compressed, size, digest))
    if not missing:
        return 0
    start = min(row[1] for row in missing)
    stop = max(row[1] + row[2] for row in missing)
    data = _range(url, start, stop)
    for path, offset, compressed, size, digest in missing:
        payload = data[offset-start:offset-start+compressed]
        inflater = zlib.decompressobj(-15)
        raw = inflater.decompress(payload, size + 1)
        if (not inflater.eof or len(raw) != size or
                hashlib.sha256(raw).hexdigest() != digest):
            raise ValueError(f"Unexpected size or SHA-256 for {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(raw)
        Path(tmp.name).replace(path)
    return len(data)


def fetch_real(only=""):
    """Fetch everything, or the one file or folder `only`."""
    manifest = json.loads(Path(__file__).resolve().with_name("kitchen_assets.json").read_text(encoding="utf-8"))
    groups = [(source["url"], files) for source in manifest.values()
              for files in source["groups"]]
    if only:
        # One request per folder, which lie together in the archive.
        chosen = {}
        for url, files in groups:
            for file in files:
                if file[0] == only or file[0].startswith(only+"/"):
                    chosen.setdefault((url, str(Path(file[0]).parent)), []).append(file)
        if not chosen:
            raise ValueError(f"{only} is not in kitchen_assets.json")
        groups = [(url, files) for (url, _), files in chosen.items()]
    with console.working("Checking the files of the kitchen"), ThreadPoolExecutor(max_workers=4) as pool:
        size = sum(pool.map(_fetch_group, groups))
    console.step("Kitchen", "RoboCasa365, CC BY 4.0, " + (f"{size/1e6:.1f} MB downloaded" if size else "already downloaded"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--oak-only", action="store_true",
                         help="only the table texture for modeled quickstart")
    options.add_argument("--only", metavar="PATH", help="only this file or folder of the textured files")
    options.add_argument("--real", action="store_true", help="include textured kitchen and vessels")
    args = parser.parse_args()
    if args.oak_only:
        pack("studio")
        fetch_real("textures/wood/wood_grain_1.png")
    elif args.only:
        fetch_real(args.only)
    else:
        fetch()
    if args.real:
        fetch_real()
