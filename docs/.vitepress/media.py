"""Download the pictures and films of the website that docs/media.json lists. `npm run build` does this first.

Your own changes in docs/media stay: an archive is unpacked once, and again only when docs/media.json names a new one.
"""
import hashlib
import io
import json
from pathlib import Path
import sys
import urllib.request
import zipfile

DOCS = Path(__file__).resolve().parents[1]
RELEASE = "https://github.com/enkerewpo/EmbodiedOSWorld/releases/download/assets-v2/"
done = DOCS/"media/.packs.json"
have = json.loads(done.read_text()) if done.exists() else {}
for archive, sha256 in json.loads((DOCS/"media.json").read_text()).items():
    if sha256 in have.values():
        continue
    print(f"Downloading {archive}", flush=True)
    with urllib.request.urlopen(RELEASE+archive, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        sys.exit(f"{archive} does not have the SHA-256 in docs/media.json")
    zipfile.ZipFile(io.BytesIO(data)).extractall(DOCS/"media")
    have[archive] = sha256
    done.write_text(json.dumps(have, indent=2)+"\n")
