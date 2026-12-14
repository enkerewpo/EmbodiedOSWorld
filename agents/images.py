"""Bind a run to the image ID produced by this checkout, independent of mutable tags."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


# All of the package that an agent gets. The simulator and the tasks stay outside.
PACKAGE = ROOT.parent / "src" / "embodiedosworld"
LIBRARY = [PACKAGE / name for name in ("__init__.py", "interfaces.py", "robot.py", "connect/__init__.py", "connect/mcp.py")]


def inputs(agent):
    files = [ROOT / name for name in ("Dockerfile", "build.py", "launch.py")] + LIBRARY
    if agent == "script":
        files.append(ROOT / "script.py")
    return {str(path.relative_to(ROOT.parent)): hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def manifest(agent):
    return ROOT.parent / "out" / "agents" / "images" / f"{agent}.json"


def record(agent, image):
    path = manifest(agent)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(image=image, inputs=inputs(agent)), indent=2) + "\n")


def pinned(agent):
    image = json.loads(manifest(agent).read_text())
    if image["inputs"] != inputs(agent):
        raise RuntimeError("Image inputs changed. Rebuild with agents/build.py")
    return image["image"]
