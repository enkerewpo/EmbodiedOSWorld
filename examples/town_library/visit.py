"""Up the ramp, through the lobby, up one story in the elevator and into the kids' room.

    eosworld try examples/town_library/scene.json examples/town_library/kids_room.bddl examples/town_library/visit.py
"""
from pathlib import Path
import runpy

import numpy as np

Visitor = runpy.run_path(str(Path(__file__).parents[1]/"street/visit.py"))["Visitor"]


def solve(sim, where):
    robot = Visitor(sim)
    elevator = sim.blocks.parts["library:elevator"]
    x, y = sim.data.site("library:elevator:landing_1").xpos[:2]
    for spot in ((0, 5), (-6.4, 6.4), (-6.4, 8.4), (1, 8.4), (1, 14.6), (x, y-1)):
        robot.drive(*spot)
    robot.press("library:elevator:up_1")
    robot.drive(x, y-.2)
    robot.face(np.pi/2)
    robot.wait(lambda: elevator.state == dict(floor=1, moving=False, door="open"))
    robot.drive(x, y+2.05)
    robot.press("library:elevator:floor_2")
    robot.face(-np.pi/2)
    robot.wait(lambda: elevator.state == dict(floor=2, moving=False, door="open"))
    for spot in ((x, y-.9), (x, 16.7), (-5.2, 16.7)):
        robot.drive(*spot)
