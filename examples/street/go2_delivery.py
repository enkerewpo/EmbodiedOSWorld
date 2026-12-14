"""A Unitree Go2 with an arm fetches a parcel: out of a room on the third floor, down the stairs, to the parcel locker
on the street, back in and up with the elevator. It puts the parcel on a desk.

    python examples/street/go2_delivery.py
"""
import json
from pathlib import Path

import numpy as np

from embodiedosworld import Simulation
from embodiedosworld.robots import go2_piper_skills as skills

PARCEL, KEY, BOX_DOOR = "package.n.02_1", "locker:key_15", "locker:door_15"
THIRD_FLOOR = .34+2*3.4
DESK = (1.88, 14.08, THIRD_FLOOR+.76)
# Close to the hinge, to push the door wide open, and then around the opening in the floor.
TO_STAIRS = ((3.35, 17.1), (3.3, 17.8), (.9, 17.9), (.9, 20.2))
DOWN = ((1.6, 20.74), (6.2, 20.74), (6.2, 19.51), (2., 19.51))
TO_LOCKER = ((.6, 17.8), (0, 12.2), (0, 9.6), (8.2, 9.6))  # down the ramp
TO_ELEVATOR = ((8.2, 9.6), (0, 9.6), (0, 12.2), (.6, 17.8), (-4.4, 18.2))


def scene():
    """The street with a closed door in the office, a low panel in the elevator and a parcel in the locker."""
    scene = json.loads(Path(__file__).with_name("scene.json").read_text(encoding="utf-8"))
    options = {block["name"]: block.setdefault("options", {}) for block in scene["blocks"] if "name" in block}
    options["office"].update(closed=["lab"], low_panel=True)
    options["locker"].update(hold=25)
    scene["blocks"].append(dict(block="parcel", name=PARCEL, on="locker:box_15", at=[0, -.15]))
    return scene


def start(x=3.1, y=14.9, yaw=np.pi/2, floor=THIRD_FLOOR):
    """The robot in the room on the third floor."""
    dog = skills.Dog(Simulation("go2_piper", scene=scene(), start=(x, y, yaw, floor)))
    dog.base.unseen = dog.model.body(PARCEL).id
    dog.wait(1)
    return dog


def go_out(dog):
    skills.open_door(dog, "office:lab_door")
    for point in (*TO_STAIRS, *DOWN, *DOWN, *TO_LOCKER):
        dog.walk(*point)


def fetch(dog):
    dog.go(8.88, 11.22, 0, .03)
    skills.press(dog, KEY)
    # Away from the locker, as the arm and the door of the box need room.
    dog.go(8.72, 11.22, 0, .05)
    skills.fold(dog)
    dog.go(8.72, 11.68, 0, .05)
    dog.wait(3, lambda: dog.data.joint(BOX_DOOR).qpos[0] > 1)
    dog.go(8.92, 11.68, 0, .03)
    skills.take(dog, PARCEL, (1, 0, 0))
    dog.go(8.35, 11.6, 0, .05)
    skills.stow(dog, PARCEL)
    skills.fold(dog)
    dog.wait(1)


def bring_up(dog):
    for point in TO_ELEVATOR:
        dog.walk(*point)
    skills.ride(dog, "office:elevator", 3)


def deliver(dog):
    for point in ((0, 17.85), (3.3, 17.75), (3.3, 15.3)):
        dog.walk(*point)
    dog.go(3.1, 14.1, np.pi, .04)
    skills.unstow(dog, PARCEL)
    dog.go(2.42, 14.08, np.pi, .025)
    skills.put(dog, PARCEL, DESK)
    dog.go(3., 14.1, np.pi, .06)
    skills.fold(dog)
    dog.wait(1)


def delivered(dog):
    """The parcel stands on the desk and nothing holds it."""
    parcel = dog.data.body(PARCEL)
    return np.linalg.norm(parcel.xpos-DESK) < .04 and parcel.xmat[8] > .99


if __name__ == "__main__":
    dog = start()
    for stage in (go_out, fetch, bring_up, deliver):
        stage(dog)
        print(f"{stage.__name__:10} done after {dog.data.time:.0f} simulated seconds")
    print("The parcel is on the desk" if delivered(dog) else "The parcel is not on the desk")
