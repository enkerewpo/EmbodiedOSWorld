"""Fetch only the selected Menagerie models and their meshes."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "third_party" / "menagerie"
URL = "https://github.com/google-deepmind/mujoco_menagerie.git"
REV = "526cc497b73413ecd990200b926be9357c6e6b26"
FOLDERS = ("franka_emika_panda", "universal_robots_ur5e", "kinova_gen3",
           "ufactory_xarm7", "agilex_piper", "pal_tiago", "robotiq_2f85",
           "unitree_go2")


def _git(*args):
    subprocess.run(["git", *args], cwd=ROOT, check=True)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    if not (ROOT / ".git").exists():
        _git("init", "-q")
        _git("remote", "add", "origin", URL)
        _git("config", "remote.origin.promisor", "true")
        _git("config", "remote.origin.partialclonefilter", "blob:none")
    shallow = ROOT / ".git/shallow"
    if not shallow.exists() or REV not in shallow.read_text().splitlines():
        _git("fetch", "--depth=1", "--filter=blob:none", "--no-tags", "origin", REV)
    _git("sparse-checkout", "set", "--no-cone", *(
        f"/{folder}/{pattern}" for folder in FOLDERS
        for pattern in ("*.xml", "LICENSE*", "assets/")))
    _git("checkout", "--detach", REV)
    size = sum(f.stat().st_size for f in (ROOT / ".git/objects/pack").glob("*.pack"))
    print(f"Git pack payload on disk: {size:,} bytes ({size / 2**20:.2f} MiB)")
