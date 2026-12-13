"""Cross the street, go up the ramp and open box 7 of the parcel locker."""
import runpy
from pathlib import Path

Visitor = runpy.run_path(str(Path(__file__).with_name("visit.py")))["Visitor"]


def solve(sim, where):
    robot = Visitor(sim)
    for x, y in ((0, 4.6), (9.4, 7.), (9.4, 9.75), (8.2, 10.8)):
        robot.drive(x, y)
    robot.press("locker:key_7")
    robot.wait(lambda: 7 in sim.blocks["locker"].state["open"], seconds=5)
