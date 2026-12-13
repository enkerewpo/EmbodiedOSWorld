"""Drive to the conveyor and press its stop button."""
import runpy
from pathlib import Path

Visitor = runpy.run_path(str(Path(__file__).parents[1]/"street"/"visit.py"))["Visitor"]


def solve(sim, where):
    robot = Visitor(sim)
    robot.press("line:stop")
