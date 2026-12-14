"""Build a minimal ARM64 subject image. Nothing from the workspace enters by default."""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from images import LIBRARY, PACKAGE, ROOT, record

PINS = {
    "claude": ("@anthropic-ai/claude-code-linux-arm64/-/claude-code-linux-arm64-2.1.332",
               "package/claude", "BlHNEtK38KBPWU31F4lUSS9sHclCyfWbThT1CErvxxH8+XcljYLZlQwdyXBkTD62rw1TgfE1u1a+quMWS0NSJg=="),
    "opencode": ("opencode-linux-arm64/-/opencode-linux-arm64-1.19.6",
                 "package/bin/opencode", "WnlZe6BgxKMeauniWrfiKNSq2tkz4FGwAdsBMeN5WPwsxURVu6Qm2eQuv1SvmJYGEmNKxyVfX3m1worvcP+c9Q=="),
    "codex": ("@openai/codex/-/codex-0.177.3-linux-arm64",
              "package/vendor/aarch64-unknown-linux-musl/bin/codex",
              "UKpOueFYuSQzb9g004tLHgrGbTTBSQ9NVU5AOLxI+urQkaXayKKrEUj5SJtnmdmm8ADSboSICNIT3EUplwoXPA=="),
}


def library(target):
    """The robot library with what it imports, in the versions and with the hashes of uv.lock."""
    package = target / "embodiedosworld"
    (package / "connect").mkdir(parents=True)
    for path in LIBRARY:
        shutil.copy(path, package / path.relative_to(PACKAGE))
    pins = subprocess.run(["uv", "export", "--frozen", "--no-header", "--only-emit-package", "numpy",
                           "--only-emit-package", "pillow"], cwd=ROOT.parent, check=True, capture_output=True)
    subprocess.run(["uv", "pip", "install", "--require-hashes", "--only-binary", ":all:", "--python-version", "3.12",
                    "--python-platform", "aarch64-unknown-linux-gnu", "--target", target, "-r", "-"],
                   input=pins.stdout, check=True)


def build(agent):
    with tempfile.TemporaryDirectory() as tmp:
        ctx = Path(tmp)
        for name in ("Dockerfile", "launch.py"):
            shutil.copy(ROOT / name, ctx)
        library(ctx / "library")
        binary = ctx / agent
        if agent == "script":
            shutil.copy(ROOT / "script.py", binary)
        else:
            url, member, digest = PINS[agent]
            with tempfile.TemporaryFile() as archive:
                cached = Path("packages", url.split("/-/")[0].split("/")[-1] + ".tgz")
                with (cached.open("rb") if cached.exists() else
                      urllib.request.urlopen(f"https://registry.npmjs.org/{url}.tgz", timeout=180)) as src:
                    shutil.copyfileobj(src, archive)
                archive.seek(0)
                if hashlib.file_digest(archive, "sha512").digest() != base64.b64decode(digest):
                    raise ValueError(f"Unexpected {agent} package")
                archive.seek(0)
                with tarfile.open(fileobj=archive) as tf, binary.open("wb") as out:
                    shutil.copyfileobj(tf.extractfile(member), out)
        subprocess.run(["docker", "build", "--network=none",
                        "--build-arg", "BASE=" + os.getenv("PYTHON_BASE", "python:3.12-slim"), "--build-arg", f"AGENT={agent}",
                        "--iidfile", str(ctx/"image.id"), "-t", f"eow-{agent}:1", tmp], check=True)
        record(agent, (ctx/"image.id").read_text().strip())


if __name__ == "__main__":
    for name in sys.argv[1:] or ["script", *PINS]:
        build(name)
