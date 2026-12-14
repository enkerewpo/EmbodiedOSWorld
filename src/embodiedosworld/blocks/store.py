"""Finds blocks by name, loads them and fetches their large files. See docs/block-spec.md."""
import difflib
from functools import lru_cache
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tarfile
import urllib.request

from .block import COLORS, Block

LIBRARY = Path(__file__).parent/"library"  # <category>/<name>
CACHE = Path(os.getenv("EMBODIEDOSWORLD_CACHE", Path.home()/".cache/embodiedosworld"))
ADDED = CACHE/"blocks"
LIMIT = 1 << 20  # A block to share keeps larger files elsewhere and lists them under "files".
# Copies of the files of accepted blocks, named by their SHA-256, for when an address stops working.
MIRROR = "https://github.com/enkerewpo/EmbodiedOSWorld/releases/download/assets/"
# `properties` and `actions` have the meaning of a W3C Web of Things Thing Description.
KEYS = ("schema", "description", "author", "license", "parts", "properties", "actions", "files")


def kinds():
    """Blocks that can be used by name: those of EmbodiedOSWorld and those added on this machine."""
    return sorted(_folders())


def _folders():
    sheets = [*ADDED.glob("*/block.json"), *LIBRARY.glob("*/*/block.json")]
    return {sheet.parent.name: sheet.parent for sheet in sheets}


def manifest(kind):
    """The block.json of a block. A single .py file has none."""
    folder = _folder(kind)
    if folder.suffix == ".py":
        return {}
    data = json.loads((folder/"block.json").read_text())
    problems = [f"unknown key '{k}'" for k in sorted(data.keys() - set(KEYS))]
    problems += [f"missing '{k}'" for k in KEYS[:4] if not data.get(k)]
    if data.get("schema") != "block.v1":
        problems.append('set "schema" to "block.v1"')
    for name, action in data.get("actions", {}).items():
        if not {"description", "result"} <= action.keys() <= {"description", "result", "within"}:
            problems.append(f"action '{name}' has 'description', 'result' and optionally 'within' seconds")
    for f in data.get("files", []):
        if f.keys() - {"author"} != {"path", "url", "sha256", "license"} or not f["url"].startswith("https://"):
            problems.append("a file has 'path', an https 'url', 'sha256', 'license' and optionally 'author'")
    if problems:
        raise ValueError(f"{folder/'block.json'}: {'; '.join(problems)}")
    return data


def _folder(kind):
    path = Path(kind)
    if path.suffix == ".py" and path.is_file() or (path/"block.json").is_file():
        return path
    if folder := _folders().get(str(kind)):
        return folder
    similar = difflib.get_close_matches(str(kind), kinds())
    raise ValueError(f"unknown block '{kind}'. "+(f"Did you mean {' or '.join(similar)}? " if similar else "")
                     + "'eow assets' lists all. The path of a .py file or of a folder with block.json works too")


def fetch(entry):
    """Download one large file of a block once, and refuse it if its SHA-256 differs."""
    target = CACHE/"files"/entry["sha256"]/Path(entry["path"]).name
    if not target.is_file():
        for url in (entry["url"], MIRROR+entry["sha256"]):
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        url, headers={"User-Agent": "embodiedosworld"}), timeout=60) as response:
                    data = response.read()
            except OSError as exc:
                problem = f"cannot be downloaded ({exc})"
                continue
            if hashlib.sha256(data).hexdigest() == entry["sha256"]:
                break
            problem = "does not have the SHA-256 in block.json"
        else:
            raise ValueError(f"{entry['url']} {problem}")
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(f".{os.getpid()}")
        part.write_bytes(data)
        part.replace(target)
    return target


def add(address):
    """Install a block from GitHub: github.com/<owner>/<repository>/<folder>@<tag or commit>.

    A block contains Python that runs in the simulator, so a scene file never installs one by itself.
    """
    found = re.fullmatch(r"(?:https://)?github\.com/([\w.-]+)/([\w.-]+)((?:/[\w.-]+)*)@([\w./-]+)", address)
    if not found or ".." in address:
        raise ValueError("write github.com/<owner>/<repository>/<folder>@<tag or commit>")
    owner, repository, folder, version = found.groups()
    name = Path(folder or repository).name
    if any(LIBRARY.glob(f"*/{name}")):
        raise ValueError(f"EmbodiedOSWorld already has a block named '{name}'")
    url = f"https://codeload.github.com/{owner}/{repository}/tar.gz/{version}"
    with urllib.request.urlopen(url, timeout=60) as response:
        archive = tarfile.open(fileobj=io.BytesIO(response.read()))
    small = {}
    for member in archive.getmembers():
        path = Path(member.name)
        inside = Path("/", *path.parts[1:])
        if member.isfile() and ".." not in path.parts and inside.is_relative_to(folder or "/") and member.size < LIMIT:
            small[inside.relative_to(folder or "/").as_posix()] = archive.extractfile(member).read()
    if not {"block.json", "block.py"} <= small.keys():
        raise ValueError(f"{address} has no block.json and block.py")
    target = ADDED/name
    target.mkdir(parents=True, exist_ok=True)
    for file, data in small.items():
        (target/file).parent.mkdir(parents=True, exist_ok=True)
        (target/file).write_bytes(data)
    (target/"source.txt").write_text(address+"\n")
    load.cache_clear()
    load(name)
    return name


@lru_cache(maxsize=None)
def load(kind):
    """The class of a block: a name, a folder with block.json, or a .py file."""
    folder = _folder(kind)
    path = folder if folder.suffix == ".py" else folder/"block.py"
    label = folder.stem
    spec = importlib.util.spec_from_file_location(f"embodiedosworld.blocks._{label}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = [v for v in vars(module).values() if isinstance(v, type) and issubclass(v, Block)
             and v.__module__ == module.__name__]
    if len(found) != 1:
        raise ValueError(f"{path} must define exactly one subclass of Block, not {len(found)}")
    found[0].files = local_files(folder)
    found[0].files |= {f["path"]: fetch(f) for f in manifest(kind).get("files", []) if f["path"] not in found[0].files}
    return found[0]


def local_files(folder):
    """Models and pictures that lie beside block.py, by their path in the folder."""
    if folder.suffix == ".py":
        return {}
    return {p.relative_to(folder).as_posix(): p for p in sorted(folder.rglob("*"))
            if p.is_file() and p.suffix not in (".py", ".pyc") and p.name not in ("block.json", "source.txt")}


def describe(kind):
    """What a scene author needs to know about a block."""
    cls, data = load(kind), manifest(kind)
    block, options = cls(), json.loads(json.dumps(cls.options()))
    out = dict(about=data.get("description") or (cls.__doc__ or "").strip().split("\n")[0], size=list(block.size))
    if block.loose:
        out["loose"] = True
    if options:
        out["options"] = options
    if "color" in options:
        out["colors"] = list(COLORS)
    if places := block.places():
        out["places"] = {name: dict(height=z, size=[width, depth]) for name, (_, _, z, width, depth) in places.items()}
    for key in ("parts", "properties"):
        if key in data:
            out[key] = data[key]
    if "actions" in data:
        out["actions"] = {name: action["description"] for name, action in data["actions"].items()}
    return out


def catalog():
    """Every block by category, as the folders are. Blocks from other repositories come under `added`."""
    found = {}
    for kind, folder in sorted(_folders().items()):
        category = folder.parent.name if folder.is_relative_to(LIBRARY) else "added"
        found.setdefault(category, {})[kind] = describe(kind)
    return found
