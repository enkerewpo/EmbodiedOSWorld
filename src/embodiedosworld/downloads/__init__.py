"""Fetches the robots and kitchen models of other projects when something first needs them."""
import os
from pathlib import Path
import subprocess
import sys

CACHE = Path(os.getenv("EMBODIEDOSWORLD_CACHE", Path.home()/".cache/embodiedosworld"))
_CHECKOUT = Path(__file__).resolve().parents[3]
# An installed package has no checkout around it, and its own folder may be deleted at any time.
STORE = (_CHECKOUT if (_CHECKOUT/"pyproject.toml").exists() else CACHE)/"third_party"


def _run(script, *args, **env):
    subprocess.run([sys.executable, str(Path(__file__).with_name(script)), *args], check=True, stdout=sys.stderr,
                   env={**os.environ, **env})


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
            print("Downloading the robots, 27 MB, once", file=sys.stderr, flush=True)
            _run("fetch_assets.py")
    raise FileNotFoundError(f"{path} is not in MuJoCo Menagerie")


def kitchen_file(root, path):
    """A texture, or the folder of a model, of RoboCasa365 below `root`."""
    if not (root/path).exists():
        _run("fetch_kitchen.py", "--only", path, EMBODIEDOSWORLD_KITCHEN=str(root))
    return root/path
