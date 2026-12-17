"""The `eosworld` command. docs/names.md lists what it does."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from . import SCENES, console
from .downloads import find
from .robots import ROBOTS
from .rendering.rt_config import RT_BACKENDS, RT_PROFILES


def author(args):
    """Check and try scenes, tasks and blocks. Prints JSON."""
    from . import author as tools, blocks
    run = dict(assets=tools.assets, block=lambda: tools.block(args.block, args.output),
               add=lambda: dict(ok=True, block=blocks.add(args.address)),
               check=lambda: tools.check(args.scene, args.robot, args.task, args.output, args.light, args.times),
               episode=lambda: tools.episode(args.scene, args.task, args.text, args.output, args.robot, args.seconds))
    run["try"] = lambda: tools.attempt(args.scene, args.task, args.solution, args.robot, args.output)
    result = run[args.command]()
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", True) else 1


def _only_ours():
    """Standard output for what we print. The graphics driver prints there too, and goes to standard error from now on."""
    ours = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    return ours


def connect(args):
    """Offer the robot that already runs, or one in a simulation of our own."""
    from .connect import mcp
    if args.command == "call":
        return mcp.main(["call", args.tool, args.arguments])
    if args.command == "tools":
        return mcp.main(["tools"])
    if not args.robot:
        return mcp.main(["mcp"])
    client = _only_ours()
    from .connect.tools import RobotTools
    from .simulation import Simulation
    with Simulation(args.robot, scene=args.scene, kitchen=args.kitchen or False) as sim:
        if args.window:
            sim.open_window()
        mcp.serve(RobotTools(sim).answer, client, idle=sim.window and sim.window.idle)


def scene_of(text):
    return text if text in SCENES else str(find(text))


def program(args):
    """Run Python with everything that is installed for this command."""
    command = [sys.executable, *args.program]
    if command[1:] and not command[1].startswith("-"):
        command[1] = str(find(command[1]))
    if sys.platform == "win32":
        return subprocess.call(command)
    os.execv(command[0], command)


def drive(args):
    from .connect import drive
    return drive.main(args)


def robot(args):
    from .connect import local
    return local.run(args, _only_ours())


def serve(args):
    from .connect import server
    return server.run(args)


def urdf(args):
    from .simulation import Simulation
    from .urdf import describe
    args.output.mkdir(parents=True, exist_ok=True)
    with Simulation(args.robot) as sim:
        (args.output/"robot.urdf").write_text(describe(sim, args.output)[0]+"\n", encoding="utf-8")


def quickstart(args):
    from . import quickstart as first
    return first.run(args.clock, args.kitchen, args.scene, args.json, window=not args.no_window)


def render_capabilities(args):
    from dataclasses import asdict
    from .rendering.rt_config import probe_rt_backend

    try:
        active = os.environ.get("EOW_RENDER_PROFILE")
        profile = args.profile or (active if active in RT_PROFILES else "realtime-rt")
        result = probe_rt_backend(args.backend or os.environ.get("EOW_RT_BACKEND", "auto"), profile)
    except ValueError as exc:
        print(json.dumps({"available": False, "selected": None, "reason": str(exc)}, indent=2))
        return 2
    print(json.dumps(asdict(result), indent=2))
    return 2 if args.require and not result.available else 0


def _author_commands(commands):
    commands.add_parser("assets", help="list robots, rooms, grounds and blocks as JSON")
    block = commands.add_parser("block", help="build one block alone, press its buttons and take pictures")
    block.add_argument("block", type=lambda text: str(find(text)), help="a name, a folder with block.json, or a .py file")
    add = commands.add_parser("add", help="install a block from GitHub")
    add.add_argument("address", help="github.com/<owner>/<repository>/<folder>@<tag or commit>")
    check = commands.add_parser("check", help="build a scene, report problems and take pictures")
    attempt = commands.add_parser("try", help="run solve(sim, where) from a Python file and score the goal")
    episode = commands.add_parser("episode", help="write an episode file for your own system")
    for p in (check, attempt, episode):
        p.add_argument("scene", type=find)
        p.add_argument("--robot", choices=ROBOTS, help="default: tiago in a scene with ground, else panda")
    check.add_argument("--light", type=json.loads, help='override scene lighting with a JSON object, e.g. {"time":"18:00"}')
    check.add_argument("--times", help="comma-separated solar times (HH:MM); save each under its HH-MM folder")
    check.add_argument("--task", type=find, help="also check this BDDL file against the scene")
    for p in (attempt, episode):
        p.add_argument("task", type=find)
    attempt.add_argument("solution", type=find)
    for p in (block, check, attempt):
        p.add_argument("--output", type=Path, help="folder for pictures or video")
    episode.add_argument("output", type=Path, help="the episode file to write")
    episode.add_argument("--text", required=True, help="the instruction your system receives")
    episode.add_argument("--seconds", type=float, default=60)
    for p in (commands.choices[name] for name in ("assets", "block", "add", "check", "try", "episode")):
        p.set_defaults(run=author)


def _connect_commands(commands):
    robots = "; ".join(f"{name}: {robot.title}" for name, robot in ROBOTS.items())
    mcp = commands.add_parser("mcp", help="offer a robot's tools to an MCP client on standard input and output")
    mcp.add_argument("--robot", choices=ROBOTS, help="simulate this robot. Without it, use the one that already runs")
    shared = commands.add_parser("robot", help="simulate a robot that stays, for eosworld call, eosworld mcp and Robot()")
    shared.add_argument("robot", choices=ROBOTS, help=robots)
    shared.add_argument("--json", action="store_true", help="print one JSON object when the robot is ready")
    shared.set_defaults(run=robot)
    for p in (mcp, shared):
        place = p.add_mutually_exclusive_group()
        place.add_argument("--scene", type=scene_of, help=f"a scene file, or {', '.join(SCENES)}")
        place.add_argument("--kitchen", choices=("real", "modeled"))
        p.add_argument("--window", action="store_true", help="watch the robot in a window")
    description = commands.add_parser("urdf", help="write a robot as URDF with its meshes, for viewers such as RViz")
    description.add_argument("robot", choices=ROBOTS, help=robots)
    description.add_argument("output", type=Path, help="the folder for robot.urdf and the STL files")
    description.set_defaults(run=urdf)
    tools = commands.add_parser("tools", help="list the tools of the robot that runs, as JSON")
    call = commands.add_parser("call", help="use one tool of the robot that runs")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}", help="JSON, such as '{\"camera\": \"wrist\"}'")
    for p in (mcp, tools, call):
        p.set_defaults(run=connect)


def _episode_commands(commands):
    first = commands.add_parser("quickstart", help="download what is missing and run a first episode")
    first.add_argument("--clock", choices=("lockstep", "realtime"), default="lockstep")
    place = first.add_mutually_exclusive_group()
    place.add_argument("--kitchen", choices=("modeled", "legacy"), default="modeled")
    place.add_argument("--scene", choices=SCENES, help="run in a built-in scene")
    first.add_argument("--json", action="store_true", help="print the result as one JSON object")
    first.add_argument("--no-window", action="store_true", help="do not show the robot at work")
    first.set_defaults(run=quickstart)
    person = commands.add_parser("drive", help="drive a robot yourself, with the keyboard or a gamepad")
    place = person.add_mutually_exclusive_group()
    place.add_argument("episode", nargs="?", type=find, default="episodes/scenes/street.json",
                       help="an episode file. Without it, TIAGo stands in a street")
    place.add_argument("--address", help="drive in a running `eosworld serve`, such as 127.0.0.1:50051")
    person.add_argument("--gamepad", action="store_true")
    person.set_defaults(run=drive)
    # Every argument belongs to the program, also those with a dash.
    own = commands.add_parser("run", help="run a Python program that uses EmbodiedOSWorld", prefix_chars="\0", add_help=False)
    own.add_argument("program", nargs="+")
    own.set_defaults(run=program)
    server = commands.add_parser("serve", help="run an episode and wait for your system over gRPC")
    server.add_argument("episode", type=find)
    server.add_argument("output", type=Path, help="a new folder for the recording and the verdict")
    server.add_argument("--port", type=int, default=50051)
    server.add_argument("--clock", choices=("lockstep", "realtime"), help="replaces the clock of the episode")
    server.add_argument("--layout", type=int, default=1, help="which of the episode's layouts of the scene")
    place = server.add_mutually_exclusive_group()
    place.add_argument("--kitchen", choices=("episode", "modeled"), default="episode")
    place.add_argument("--scene", choices=SCENES, help="run in a built-in scene")
    server.add_argument("--json", action="store_true", help="print one JSON object when ready and one with the result")
    server.add_argument("--record-fps", type=int, help="also archive training transitions")
    server.add_argument("--no-observer-video", action="store_true",
                        help="skip the separate observer video and video encoding; leave sensor frames unchanged")
    server.add_argument("--window", action="store_true",
                        help="watch the robot in a window. The video is recorded separately")
    server.add_argument("--privileged", action="store_true", help="include private poses and masks")
    server.add_argument("--source", choices=("os", "teleop"), default="os")
    server.set_defaults(run=serve)


GROUPS = {
    "Start here": ("quickstart", "drive", "run"),
    "Build a scene, a task or a block": ("assets", "check", "try", "episode", "block", "add"),
    "Connect your system": ("robot", "tools", "call", "mcp", "serve", "urdf"),
    "Check this computer": ("render-capabilities",),
}


def _help(commands):
    about = {choice.dest: choice.help for choice in commands._choices_actions}
    lines = ["usage: eosworld COMMAND [options]", "", "Build scenes, connect a robot and run episodes."]
    for title, names in GROUPS.items():
        lines += ["", title, *(f"  {name:<21}{about[name]}" for name in names)]
    return "\n".join([*lines, "", "For programs and agents",
                      "  Results go to standard output. Progress and problems go to standard error.",
                      "  assets, check, try, episode, block, add, tools and call always print JSON.",
                      "  quickstart, robot and serve print JSON with --json.",
                      "  Exit codes: 0 good, 1 not good, 2 the command or the test itself went wrong.",
                      "  EOW_DEBUG=1 shows the full Python error.", "",
                      "eosworld COMMAND --help explains one command.",
                      "Documentation: https://embodiedos.world/", ""])


def main(argv=None):
    parser = argparse.ArgumentParser(prog="eosworld")
    commands = parser.add_subparsers(dest="command")
    _episode_commands(commands)
    _author_commands(commands)
    _connect_commands(commands)
    capability = commands.add_parser("render-capabilities", help="probe hardware ray tracing without loading a scene")
    capability.add_argument("--backend", choices=RT_BACKENDS, help="default: EOW_RT_BACKEND or auto")
    capability.add_argument("--profile", choices=RT_PROFILES,
                            help="default: active RT profile, otherwise realtime-rt")
    capability.add_argument("--require", choices=("raytrace",), help="exit 2 if hardware ray tracing is unavailable")
    capability.set_defaults(run=render_capabilities)
    parser.format_help = lambda: _help(commands)
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if (getattr(args, "clock", None) == "realtime" and
            os.environ.get("EOW_RENDER_PROFILE") == "pathtrace-reference"):
        parser.error("pathtrace-reference is offline; use --clock lockstep")
    try:
        return args.run(args)
    except KeyboardInterrupt:
        console.say("Stopped", stderr=True)
        if getattr(args, "json", False):
            print(json.dumps(dict(ok=False, status="stopped", exit_code=130)))
        return 130
    except (OSError, ValueError, RuntimeError) as exc:
        if os.getenv("EOW_DEBUG"):
            raise
        return console.fail(exc, as_json=args.run is author or getattr(args, "json", False))


if __name__ == "__main__":
    sys.exit(main())
