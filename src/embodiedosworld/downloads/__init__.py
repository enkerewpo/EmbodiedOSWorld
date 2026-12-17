"""Fetches models, textures and robots when something first needs them."""
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from ..console import downloading

CACHE = Path(os.getenv("EMBODIEDOSWORLD_CACHE", Path.home()/".cache/embodiedosworld"))
_CHECKOUT = Path(__file__).resolve().parents[3]
_INSTALLED = not (_CHECKOUT/"pyproject.toml").exists()
# The own folder of an installed package may be deleted at any time.
STORE = (CACHE if _INSTALLED else _CHECKOUT)/"third_party"
# Where `examples`, `episodes`, `scripts` and `tasks` are.
FILES = Path(__file__).parents[1]/"files" if _INSTALLED else _CHECKOUT
RELEASE = "https://github.com/enkerewpo/EmbodiedOSWorld/releases/download/assets-v2/"
# The archives of scripts/pack_assets.py and their SHA-256. A change gets a new number, so older versions still work.
PACKS = {
    "scenes": ("scene-textures-v1.zip", "d664b3fb94acf77b3708d8caa0f28cca2aeb9f0660d79b33bc05e581271b077b"),
    "pantry": ("pantry-food-v1.zip", "4373f56847c99c754e58f6794f48c6d7bccf822e01b28aa428ed3e31a87bf045"),
    "studio": ("kitchen-studio-v1.zip", "f442aeffc0a1e90a8e8d565b4b75f1521d22712055f452b82adb2e40736b151d"),
    "gaits": ("go2-gaits-v1.zip", "ee831f641e0a484c1bc18c705f6b172c92bad480aaa6307e93ad827063819861"),
}


def find(path):
    """A file of the user, or else the one of EmbodiedOSWorld with this path, such as examples/street/scene.json."""
    path = Path(path)
    return FILES/path if not path.exists() and (FILES/path).exists() else path


def download(sha256, *urls, name=None):
    """The bytes at the first address that works, refused if their SHA-256 differs."""
    for url in urls:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "embodiedosworld"})
            with urllib.request.urlopen(request, timeout=60) as response:
                with downloading(name or Path(urls[0]).name, int(response.headers.get("Content-Length") or 0)) as arrived:
                    data = b""
                    while part := response.read(1 << 18):
                        data += part
                        arrived(len(part))
        except OSError as exc:
            problem = f"cannot be downloaded ({exc})"
            continue
        if hashlib.sha256(data).hexdigest() == sha256:
            return data
        problem = "does not have the expected SHA-256"
    raise ValueError(f"{urls[0]} {problem}")


def pack(name):
    """The folder of one archive of `PACKS`."""
    archive, sha256 = PACKS[name]
    folder = CACHE/"packs"/Path(archive).stem
    if not folder.is_dir():
        folder.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            zipfile.ZipFile(io.BytesIO(download(sha256, RELEASE+archive))).extractall(Path(tmp)/"new")
            try:
                (Path(tmp)/"new").replace(folder)
            except OSError:
                if not folder.is_dir():  # Another process may have finished first.
                    raise
    return folder


def _run(script, *args, **env):
    subprocess.run([sys.executable, "-m", f"{__name__}.{script}", *args], check=True, stdout=sys.stderr,
                   env={**os.environ, **env})


def _robots():
    """Git says nothing about its progress in a file, so this watches the files it writes."""
    def size():
        return sum(file.stat().st_size for file in (STORE/"menagerie/.git/objects/pack").glob("*") if file.exists())

    with downloading("the robots", 28_450_000) as arrived, tempfile.TemporaryFile() as messages:
        known = size()
        with subprocess.Popen([sys.executable, "-m", f"{__name__}.fetch_assets"], stdout=messages, stderr=messages) as git:
            while git.poll() is None:
                time.sleep(.3)
                now = size()
                arrived(now-known)
                known = now
        if git.returncode:
            messages.seek(0)
            raise OSError("The robots cannot be downloaded. "+messages.read().decode(errors="replace").strip()[-600:])


def robot_file(path):
    """A file of MuJoCo Menagerie. The quick start brings a Panda of its own."""
    chosen = os.getenv("EMBODIEDOSWORLD_ASSETS")
    folders = [Path(chosen)] if chosen else [STORE/"menagerie", STORE/"quickstart"]
    for attempt in range(2):
        for folder in folders:
            if (folder/path).exists():
                return folder/path
        if chosen:
            raise FileNotFoundError(f"{path} is not in {chosen}, the folder in EMBODIEDOSWORLD_ASSETS")
        if not attempt:
            _robots()
    raise FileNotFoundError(f"{path} is not in MuJoCo Menagerie")


def kitchen_file(root, path):
    """A texture, or the folder of a model, of RoboCasa365 below `root`."""
    if not (root/path).exists():
        _run("fetch_kitchen", "--only", path, EMBODIEDOSWORLD_KITCHEN=str(root))
    return root/path
