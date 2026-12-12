"""Download the pinned RoboCasa365 fixture subset. See docs/kitchen.md for credits."""
import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

REV = "8471065f52d088a0070d310c0d6ed599d099089e"
SOURCE = f"https://raw.githubusercontent.com/robocasa/robocasa/{REV}/robocasa/models/assets/fixtures"
ROOT = Path(os.getenv("EMBODIEDOSWORLD_KITCHEN", Path(__file__).resolve().parents[1] /
                      "third_party/kitchen"))
FILES = {
    "cabinets/cabinet_hinge.xml": (2397, "4ce16373d3ee24485acb4286c44d111247b0ea074ca1aee5ba40a0cf2f50ced6"),
    "cabinets/drawer.xml": (2689, "4472a0e025bde3ad6650129608140a22add1f28c2e5c4d5f0cb8cb6f58565eb6"),
    "cabinets/cabinet_panels/shaker.xml": (1514, "a209d1898b118cba38f1539b445212baefc83afaec76e06ece498115a0374415"),
    "handles/bar_handle.xml": (851, "aa9d55781d56dec86e47412467ac6e0b50254e553afa28e32ac4303ab32b7331"),
    "counters/counter_with_opening/visuals/marble.png": (68301, "f10abb89ca7f2755c350e7519c7f63730f1540b67f990afb02c2b84d0815c251"),
}


def fetch():
    """Verify cached files and atomically replace missing or corrupted ones."""
    downloaded = 0
    for name, (size, digest) in FILES.items():
        path = ROOT / name
        if (path.is_file() and path.stat().st_size == size
                and hashlib.sha256(path.read_bytes()).hexdigest() == digest):
            continue
        with urlopen(f"{SOURCE}/{name}", timeout=30) as response:
            data = response.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected size or SHA-256 for {name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)
        downloaded += size
    print(f"RoboCasa365 fixtures (CC BY 4.0): {len(FILES)} files, "
          f"{sum(size for size, _ in FILES.values()):,} bytes verified, "
          f"{downloaded:,} bytes downloaded. See docs/kitchen.md for attribution.")


if __name__ == "__main__":
    fetch()
