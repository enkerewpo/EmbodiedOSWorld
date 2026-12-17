"""Fetch just the XML, license and referenced meshes for the first episode."""
import os
from pathlib import Path

from .fetch_assets import REV, ROOT
from .fetch_kitchen import fetch_files


if __name__ == "__main__":
    folder = "franka_emika_panda"
    base = Path(os.environ.get("EMBODIEDOSWORLD_ASSETS", ROOT))
    # Leave the full sparse Git checkout available for other robots.
    if not os.getenv("EMBODIEDOSWORLD_ASSETS") and not (base/folder/"panda.xml").exists():
        base = ROOT.parent/"quickstart"
    source = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{REV}/{folder}"
    manifest = Path(__file__).resolve().with_name("panda.sha256").read_text(encoding="utf-8").splitlines()
    files = {name: (int(size), digest) for digest, size, name in map(str.split, manifest)}
    fetch_files(base/folder, source, files, "Robot arm", "Franka Panda from MuJoCo Menagerie")
