"""Write previews.json: a 24-pixel copy of every picture that stands in for a film or a photo while it downloads.

Run `uv run --with pillow python docs/.vitepress/previews.py` after adding or changing a clip or a gallery picture.
"""
import base64
import io
import json
from pathlib import Path

from PIL import Image

media = Path(__file__).resolve().parents[1] / "media"
pictures = [*media.glob("*.jpg"), media / "film.webp", *media.glob("clips/*.webp"),
            *(p for p in media.glob("gallery/*.webp") if not p.stem.endswith("-800"))]
previews = {}
for path in sorted(pictures):
    small = io.BytesIO()
    Image.open(path).convert("RGB").resize((24, 14), Image.Resampling.LANCZOS).save(small, "WEBP", quality=50, method=6)
    name = path.relative_to(media).with_suffix("").as_posix()
    previews[name] = "data:image/webp;base64," + base64.b64encode(small.getvalue()).decode()
(Path(__file__).parent / "previews.json").write_text(json.dumps(previews, indent=1) + "\n")
