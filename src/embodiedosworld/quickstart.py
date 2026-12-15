"""Bootstrap the scored Panda episode from a source checkout."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace

INSTALL = """Ubuntu with sudo:
sudo apt-get update && sudo apt-get install -y libosmesa6
Ubuntu without sudo, from the checkout:
mkdir -p third_party/mesa
(cd third_party/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
export LD_LIBRARY_PATH="$PWD/third_party/mesa/usr/lib/$(uname -m)-linux-gnu:${LD_LIBRARY_PATH:-}"
MUJOCO_GL=osmesa EOW_RENDERER=classic ./quickstart"""
MAC = """macOS includes OpenGL. Use a local desktop session and the native context.
Install Apple's command line tools if missing: xcode-select --install
MUJOCO_GL=cgl EOW_RENDERER=classic ./quickstart"""
WINDOWS = "Windows draws with the OpenGL of the graphics driver. Install the driver of your GPU, then retry."
HELP = {"darwin": MAC, "win32": WINDOWS}.get(sys.platform, INSTALL)
# The setting of MuJoCo and the library with glGetString.
GL = {"darwin": ("cgl", "/System/Library/Frameworks/OpenGL.framework/OpenGL"), "win32": ("wgl", "opengl32")}


def check_host():
    # Strict RT uses native RGB and axial depth, not the Classic GL path.
    if os.getenv("EOW_RENDER_PROFILE") in ("realtime-rt", "pathtrace-reference"):
        return
    if sys.platform in GL:
        library = GL[sys.platform][1]
    elif sys.platform == "linux":
        library = {"osmesa": "libOSMesa.so.8", "egl": "libEGL.so.1"}.get(os.getenv("MUJOCO_GL"))
        if not library:
            raise RuntimeError("Select MUJOCO_GL=osmesa or egl")
    else:
        raise RuntimeError("Quickstart supports Linux, macOS and Windows")
    ctypes.CDLL(library)


def probe():
    # Native GL and Vulkan drivers can abort the process on initialization.
    import mujoco as mj
    from .camera import Camera

    model = mj.MjModel.from_xml_string("""
        <mujoco><worldbody><camera name="test" pos="0 0 1"/>
        <geom type="sphere" size=".1"/><light pos="0 0 2"/></worldbody></mujoco>""")
    sim = SimpleNamespace(model=model, data=mj.MjData(model), _renderer=None)
    mj.mj_forward(model, sim.data)
    try:
        camera = Camera(sim, "test")
        rgb, depth = camera.render(), camera.render(depth=True)
        if not rgb.any() or not (depth > 0).all():
            raise RuntimeError("empty RGB or invalid depth")
        gl = ctypes.CDLL(GL[sys.platform][1] if sys.platform in GL else
                         "libOSMesa.so.8" if os.environ["MUJOCO_GL"] == "osmesa" else "libGL.so.1")
        gl.glGetString.restype = ctypes.c_char_p
        driver = gl.glGetString(0x1F01)  # GL_RENDERER
        mode = "Filament" if sim._renderer.filament else "classic"
        print(f"{mode} RGB, {os.environ['MUJOCO_GL']} depth, {driver.decode() if driver else 'unknown GL device'}")
    finally:
        if sim._renderer:
            sim._renderer.close()


def preflight():
    from .rendering.rt_config import RT_PROFILES, require_rt_backend, resolve_render_config

    config = resolve_render_config()
    if config.profile not in RT_PROFILES:
        os.environ.setdefault("MUJOCO_GL", GL.get(sys.platform, ("osmesa",))[0])
        os.environ.setdefault("EOW_RENDERER", "classic")
        check_host()
    if sys.version_info < (3, 11):
        raise RuntimeError("Run uv python install 3.12")
    uv = subprocess.check_output(["uv", "--version"], text=True).strip()
    print(f"{uv}, Python {sys.version.split()[0]}", flush=True)
    if config.profile in RT_PROFILES:
        print(f"Probing {config.profile}; first-time shader compilation can take minutes.", flush=True)
        backend = require_rt_backend(config)
        print(f"{backend.selected} RGB-D probe passed; running the scored Panda episode next.", flush=True)
        return
    test = subprocess.run([sys.executable, "-c", "from embodiedosworld.quickstart import probe; probe()"],
                          capture_output=True, text=True, timeout=60)
    if test.returncode:
        raise RuntimeError(f"RGB-D preflight failed ({test.returncode}) {test.stderr[-400:]}")
    print(test.stdout.strip(), flush=True)


def trial(clock, kitchen="legacy", *, scene=None, episode="episodes/changes.json", root=None):
    Path("out").mkdir(exist_ok=True)
    if root is None:
        root = Path(os.path.relpath(tempfile.mkdtemp(prefix="quickstart-", dir="out")))
    cmd = [sys.executable, "-m", "embodiedosworld.cli", "serve", str(episode),
           str(root/"trial"), "--clock", clock, "--port", "0"]
    if kitchen == "modeled":
        cmd.extend(["--kitchen", kitchen])
    if scene is not None:
        cmd.extend(["--scene", scene])
    rt = os.getenv("EOW_RENDER_PROFILE") in ("realtime-rt", "pathtrace-reference")
    with (root/"worker.log").open("w") as log, (root/"client.log").open("w") as client_log:
        worker = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            late = threading.Timer(420 if rt else 30, worker.kill)
            late.start()
            banner = worker.stdout.readline().strip()
            late.cancel()
            if not banner.startswith("Listening on 127.0.0.1:"):
                raise RuntimeError(f"Worker did not start. See {root}/worker.log")
            address = banner.split()[-1]
            print(f"Running {clock} on {address} (logs in {root})", flush=True)
            client = subprocess.run([sys.executable, "examples/minimal_os/client.py", address],
                                    stdout=client_log, stderr=subprocess.STDOUT, timeout=480 if rt else 150)
            if client.returncode:
                raise RuntimeError(f"Trial aborted. See {root}/client.log and {root}/worker.log")
            output, _ = worker.communicate(timeout=15)
            if worker.returncode not in (0, 1, 2) or not (root/"trial/result.json").exists():
                raise RuntimeError(f"Worker failed. See {root}/worker.log")
            print(output.strip())
            return worker.returncode
        finally:
            if worker.poll() is None:
                worker.kill()
            worker.wait()
            worker.stdout.close()


def run(clock, kitchen, scene):
    if not Path("episodes/changes.json").is_file():
        print("Run from the repository root", file=sys.stderr)
        return 2
    try:
        preflight()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        if not os.getenv("EOW_RENDER_PROFILE"):
            print(HELP, file=sys.stderr)
        return 2
    try:
        subprocess.run([sys.executable, "-m", "embodiedosworld.downloads.fetch_panda"], check=True, timeout=300)
        if scene is None:
            command = [sys.executable, "-m", "embodiedosworld.downloads.fetch_kitchen"]
            if kitchen == "modeled":
                command.append("--oak-only")
            subprocess.run(command, check=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"{exc}\nCheck GitHub access or HTTPS_PROXY, then retry ./quickstart", file=sys.stderr)
        return 2
    try:
        if scene is not None:
            return trial(clock, scene=scene)
        return trial(clock, kitchen)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"INVALID — {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    try:
        check_host()
    except (OSError, RuntimeError) as exc:
        print(exc, HELP, sep="\n", file=sys.stderr)
        sys.exit(2)
