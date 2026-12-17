"""Pack models, textures or website media, and upload them to the release. Git keeps none of them.

Models and textures: change the files in a folder, then put the printed name and SHA-256 into `PACKS` in
src/embodiedosworld/downloads/__init__.py.

    python3 scripts/pack_assets.py scene-textures-v2.zip ~/.cache/embodiedosworld/packs/scene-textures-v1

Website: change files in docs/media, then pack the groups that changed. This also updates docs/media.json.

    python3 scripts/pack_assets.py website-clips-v2.zip
"""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA, LIST = ROOT/"docs/media", ROOT/"docs/media.json"
# A file belongs to the first group with a pattern that fits.
GROUPS = {
    "website-film": ("film*",),
    "website-clips": ("clips/*", "moves.webp", "day-night.webp"),
    "website-videos": ("*.mp4",),
    "website-window": ("gallery/window-*",),
    "website-pictures": ("*.jpg", "*.png", "*.webp"),
}


def group(name):
    return next((g for g, patterns in GROUPS.items() if any(fnmatch.fnmatch(name, p) for p in patterns)), None)


def pack(archive, folder, names):
    """The same files give the same archive on every computer."""
    with zipfile.ZipFile(archive, "w") as out:
        for name in sorted(names):
            info = zipfile.ZipInfo(name)
            info.create_system, info.external_attr = 3, 0o644 << 16
            out.writestr(info, (folder/name).read_bytes())
    return hashlib.sha256(archive.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="<name>-v<number>.zip, with a number that is not used yet")
    parser.add_argument("folder", type=Path, nargs="?", help="what to pack. Not needed for the website")
    parser.add_argument("--no-upload", action="store_true", help="only write the archive")
    args = parser.parse_args()
    name = args.archive.stem.rpartition("-v")[0]
    folder = args.folder or MEDIA
    names = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and not p.name.startswith(".")]
    if not args.folder:
        names = [n for n in names if group(n) == name]
    if not names:
        parser.error(f"nothing to pack for {args.archive}")
    digest = pack(args.archive, folder, names)
    print(f"{args.archive.name}  {len(names)} files  {args.archive.stat().st_size/1e6:.1f} MB\nSHA-256 {digest}")
    if not args.no_upload:
        subprocess.run(["gh", "release", "upload", "assets-v2", str(args.archive)], check=True)
    if not args.folder:
        packs = json.loads(LIST.read_text()) if LIST.exists() else {}
        packs = {k: v for k, v in packs.items() if k.rpartition("-v")[0] != name} | {args.archive.name: digest}
        LIST.write_text(json.dumps(dict(sorted(packs.items())), indent=2)+"\n")


if __name__ == "__main__":
    main()
