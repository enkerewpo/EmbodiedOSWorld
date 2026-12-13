"""Bind a run to the image ID produced by this checkout, independent of mutable tags."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def inputs(agent):
    names = ["Dockerfile", "build.py", "launch.py", "robot.py"]
    if agent == "script":
        names.append("script.py")
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in names}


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
