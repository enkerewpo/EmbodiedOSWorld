"""Check and try your own scenes and tasks. See docs/author.md."""
import argparse
import json
from pathlib import Path
import sys

from . import assets, attempt, block, check, episode
from ..blocks import add
from ..robots import ROBOTS


def main():
    parser = argparse.ArgumentParser(prog="python -m embodiedosworld.author", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("assets", help="list rooms, grounds and blocks as JSON")
    four = commands.add_parser("block", help="build one block alone, press its buttons and take pictures")
    four.add_argument("block", help="a name, a folder with block.json, or a .py file")
    four.add_argument("--output", type=Path, help="folder for pictures")
    five = commands.add_parser("add", help="install a block from GitHub")
    five.add_argument("address", help="github.com/<owner>/<repository>/<folder>@<tag or commit>")
    one = commands.add_parser("check", help="build a scene, report problems and take pictures")
    two = commands.add_parser("try", help="run solve(sim, where) from a Python file and score the goal")
    three = commands.add_parser("episode", help="write an episode file for your own system")
    for p in (one, two, three):
        p.add_argument("scene", type=Path)
        p.add_argument("--robot", choices=ROBOTS, help="default: tiago in a scene with ground, else panda")
    one.add_argument("--task", type=Path, help="also check this BDDL file against the scene")
    for p in (two, three):
        p.add_argument("task", type=Path)
    two.add_argument("solution", type=Path)
    for p in (one, two):
        p.add_argument("--output", type=Path, help="folder for pictures or video")
    three.add_argument("output", type=Path, help="the episode file to write")
    three.add_argument("--text", required=True, help="the instruction your system receives")
    three.add_argument("--seconds", type=float, default=60)
    args = parser.parse_args()
    if args.command == "assets":
        result = assets()
    elif args.command == "block":
        result = block(args.block, args.output)
    elif args.command == "add":
        result = dict(ok=True, block=add(args.address))
    elif args.command == "check":
        result = check(args.scene, args.robot, args.task, args.output)
    elif args.command == "try":
        result = attempt(args.scene, args.task, args.solution, args.robot, args.output)
    else:
        result = episode(args.scene, args.task, args.text, args.output, args.robot, args.seconds)
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
