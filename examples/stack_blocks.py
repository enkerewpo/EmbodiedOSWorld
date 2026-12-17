"""Find two blocks by their color and stack them. Run it with: eosworld run examples/stack_blocks.py"""
import numpy as np
from PIL import Image

from embodiedosworld import Robot


def find(picture, color):
    """Middle of a block's top face, and its height."""
    image = Image.fromarray(picture.rgb).convert("HSV")
    hue, strength, light = np.moveaxis(np.int16(image), 2, 0)
    near = abs((hue - color + 128) % 256 - 128) < 8
    on_table = picture.depth < 2  # m, so grass in the background is left out
    rows, columns = np.nonzero(near & on_table & (strength > 130) & (light > 70))
    points = np.array([picture.point(u, v)
                       for u, v in zip(columns, rows)])
    low, high = points[:, 2].min(), points[:, 2].max()
    top = points[points[:, 2] > high - .004]
    middle = (top.min(axis=0) + top.max(axis=0)) / 2
    return middle, high - low


YELLOW, RED = 32, 248  # hue, from 0 to 255

with Robot("panda") as robot:
    robot.gripper.open()
    picture = robot.camera.capture()
    yellow, size = find(picture, YELLOW)
    red, _ = find(picture, RED)

    grasp = yellow - [0, 0, size / 2]
    robot.arm.move_tcp(grasp + [0, 0, .12])
    robot.arm.move_tcp(grasp)
    if not robot.gripper.close(force=20):
        raise SystemExit("Missed the yellow block")
    robot.arm.move_tcp(grasp + [0, 0, .12])

    place = red + [0, 0, size / 2 + .004]
    robot.arm.move_tcp(place + [0, 0, .08])
    robot.arm.move_tcp(place, speed=.1)
    robot.gripper.open()
    robot.arm.move_tcp(place + [0, 0, .12])

    yellow, _ = find(robot.camera.capture(), YELLOW)
    rise = 1000 * (yellow - red)[2]
    print(f"Yellow now sits {rise:.0f} mm above red")
