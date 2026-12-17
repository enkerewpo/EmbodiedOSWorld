"""The first episode: checks this computer, downloads what is missing and runs Panda with the example client."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

INSTALL = """Ubuntu with sudo:
sudo apt-get update && sudo apt-get install -y libosmesa6
Ubuntu without sudo:
mkdir -p ~/.local/mesa
(cd ~/.local/mesa && apt-get download libosmesa6 && dpkg-deb -x libosmesa6*.deb .)
export LD_LIBRARY_PATH="$HOME/.local/mesa/usr/lib/$(uname -m)-linux-gnu:${LD_LIBRARY_PATH:-}"
MUJOCO_GL=osmesa EOW_RENDERER=classic eosworld quickstart"""
MAC = """macOS includes OpenGL. Use a local desktop session and the native context.
Install Apple's command line tools if missing: xcode-select --install
MUJOCO_GL=cgl EOW_RENDERER=classic eosworld quickstart"""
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
        mode = "realistic pictures" if sim._renderer.filament else "simple pictures"
        print(f"DEVICE {driver.decode() if driver else 'unknown device'}, {mode}")
    finally:
        if sim._renderer:
            sim._renderer.close()


def preflight():
    from . import console
    from .rendering.rt_config import RT_PROFILES, require_rt_backend, resolve_render_config

    config = resolve_render_config()
    if config.profile not in RT_PROFILES:
        os.environ.setdefault("MUJOCO_GL", GL.get(sys.platform, ("osmesa",))[0])
        gpu = sys.platform != "linux" or any(Path("/dev").glob("nvidia0")) or any(Path("/dev").glob("dri/renderD*"))
        os.environ.setdefault("EOW_RENDERER", "auto" if gpu else "classic")
        check_host()
    if sys.version_info < (3, 11):
        raise RuntimeError("Run uv python install 3.12")
    if config.profile in RT_PROFILES:
        with console.working(f"Testing {config.profile}. Compiling shaders the first time can take minutes"):
            backend = require_rt_backend(config)
        console.step("Graphics", f"{config.profile} on {backend.selected}")
        return
    test = subprocess.run([sys.executable, "-c", "from embodiedosworld.quickstart import probe; probe()"],
                          capture_output=True, text=True, timeout=60)
    if test.returncode:
        raise RuntimeError(f"drawing a test picture failed ({test.returncode}) {test.stderr[-400:]}")
    console.step("Graphics", test.stdout.split("DEVICE ")[-1].splitlines()[0])


def trial(clock, kitchen="legacy", *, scene=None, episode=None, root=None, window=False):
    """Run the simulator and the example client. Returns the summary of the run."""
    from . import console
    from .downloads import FILES
    from .episodes import verdict
    if root is None:
        root = Path("out", time.strftime("quickstart-%Y%m%d-%H%M%S"))
    Path(root).mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "embodiedosworld.cli", "serve", str(episode or FILES/"episodes/changes.json"),
           str(root/"trial"), "--clock", clock, "--port", "0", "--json"]
    if kitchen == "modeled" and scene is None:
        cmd.extend(["--kitchen", kitchen])
    if scene is not None:
        cmd.extend(["--scene", scene])
    if window:
        cmd.append("--window")
    rt = os.getenv("EOW_RENDER_PROFILE") in ("realtime-rt", "pathtrace-reference")
    logs = dict(simulator=root/"simulator.log", client=root/"client.log")
    started = time.monotonic()
    with logs["simulator"].open("w") as log, logs["client"].open("w") as client_log:
        worker = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            late = threading.Timer(420 if rt else 60, worker.kill)
            late.start()
            with console.working("Starting the simulator"):
                first = worker.stdout.readline()
            late.cancel()
            try:
                address = json.loads(first)["address"]
            except (ValueError, KeyError):
                raise console.Problem("The simulator did not start", "Read the last lines of the log.",
                                      [logs["simulator"]]) from None
            with console.working("Running the episode"):
                client = subprocess.run([sys.executable, str(FILES/"examples/minimal_os/client.py"), address],
                                        stdout=client_log, stderr=subprocess.STDOUT, timeout=480 if rt else 300)
                worker.communicate(timeout=60)
            if client.returncode or worker.returncode not in (0, 1, 2) or not (root/"trial/result.json").exists():
                raise console.Problem("The episode stopped before its end", "Read the last lines of the logs.", logs.values())
        finally:
            if worker.poll() is None:
                worker.kill()
            worker.wait()
            worker.stdout.close()
    console.step("Episode", f"finished in {time.monotonic()-started:.0f} s")
    result = verdict.summary(root/"trial")
    for name, path in logs.items():
        result["files"][path.name] = dict(path=str(path), what=f"Messages of the {name}, for when something goes wrong")
    return result


def _next(run):
    """What to do after the first episode, as commands that can be copied."""
    play = {"darwin": "open", "win32": "start"}.get(sys.platform, "xdg-open")
    steps = [("Watch the video", f"{play} {run['files']['observer.mp4']['path']}")] if "observer.mp4" in run["files"] else []
    if Path(sys.prefix).name == ".venv":  # ./quickstart works without installing
        steps.append(("Install the command", "uv tool install -e ."))
    return [dict(what=what, command=command) for what, command in (
        *steps,
        ("Drive a robot through a street yourself, with the keyboard",
         "eosworld drive"),
        ("Control a robot with commands from a second terminal, or from your agent", "eosworld robot panda --window"),
        ("See every command", "eosworld --help"))]


def run(clock, kitchen, scene, as_json=False, window=False):
    from . import console
    console.say("EmbodiedOSWorld quickstart", "bold", stderr=True)
    console.say("A robot arm in a kitchen is given a task. While it works, the task changes and a camera fails.\n", stderr=True)
    try:
        preflight()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise console.Problem(f"This computer cannot draw the scene: {exc}",
                              None if os.getenv("EOW_RENDER_PROFILE") else HELP) from exc
    try:
        subprocess.run([sys.executable, "-m", "embodiedosworld.downloads.fetch_panda"], check=True, timeout=900)
        if scene is None:
            command = [sys.executable, "-m", "embodiedosworld.downloads.fetch_kitchen"]
            if kitchen == "modeled":
                command.append("--oak-only")
            subprocess.run(command, check=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        raise console.Problem(f"A download failed: {exc}", "Check that this computer can reach github.com, or set HTTPS_PROXY.\n"
                              "Then run the same command again. Finished files are kept.") from exc
    result = trial(clock, kitchen, scene=scene, window=window and clock == "lockstep" and sys.stderr.isatty())
    result["next"] = _next(result)
    if as_json:
        print(json.dumps(result, indent=2))
        return result["exit_code"]
    from .episodes import verdict
    verdict.show(result)
    console.say("\nNext", "bold")
    for step in result["next"]:
        console.say(f"  {step['what']}", "dim")
        console.say(f"    {step['command']}", "cyan")
    return result["exit_code"]


if __name__ == "__main__":
    try:
        check_host()
    except (OSError, RuntimeError) as exc:
        print(exc, HELP, sep="\n", file=sys.stderr)
        sys.exit(2)
