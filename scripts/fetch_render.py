"""Verify and install optional CC0 kitchen lighting and surface maps."""
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(os.getenv("EMBODIEDOSWORLD_KITCHEN", Path(__file__).resolve().parents[1] /
                      "third_party/kitchen")) / "render"
FILES = {
    "rooitou_park_2k.hdr": (
        "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/",
        6555692, "9543b866207bd3d0fbe825c7fda2f72f8b70fa9e73ab287036f0dd92debbb51b"),
    "Metal009_1K-JPG.zip": (
        "https://acg-download.struffelproductions.com/file/ambientCG-Web/download/Metal009_YvADakOS/",
        4767000, "1b1970219b40fe707e7194b28702f1a65b0d227bbea56da69dfbc8d8b5cfcb5e"),
    "Metal027_1K-JPG.zip": (
        "https://acg-download.struffelproductions.com/file/ambientCG-Web/download/Metal027_p0GZtgiM/",
        6311401, "12b2d9996d532cf8a31820d24f2ea83e3217b89da060c4fb29c3c5177535ac72"),
}


def fetch():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, (base, size, digest) in FILES.items():
        path = ROOT / name
        if (path.is_file() and path.stat().st_size == size
                and hashlib.sha256(path.read_bytes()).hexdigest() == digest):
            print(f"Verified {name}")
            continue
        request = Request(base + name, headers={"User-Agent": "EmbodiedOSWorld asset fetcher/0.2"})
        with urlopen(request, timeout=90) as response:
            data = response.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected size or SHA-256 for {name}")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            stage = Path(tmp) / name
            stage.write_bytes(data)
            stage.replace(path)
        print(f"Downloaded and verified {name}")


if __name__ == "__main__":
    fetch()
