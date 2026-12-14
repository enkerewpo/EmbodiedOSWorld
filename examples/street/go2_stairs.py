"""A Unitree Go2 climbs the steps of the office and the stairs to the second floor, and comes back down.

    python examples/street/go2_stairs.py
"""
from pathlib import Path

import numpy as np

from embodiedosworld import Simulation
from embodiedosworld.robots.go2 import Walker

UP = ((0, 12.2), (.6, 17.8), (2., 19.51), (6.2, 19.51), (6.2, 20.74), (1.6, 20.74))


def visit(dog):
    for point in UP:
        dog.walk(*point)
    top = dog.base.position[2]
    for point in (*UP[-2::-1], (0, 6.5)):
        dog.walk(*point)
    return top


if __name__ == "__main__":
    with Simulation("go2", scene=Path(__file__).with_name("scene.json"), start=(0, 6.5, np.pi/2)) as sim:
        top = visit(Walker(sim))
        print(f"Up to {top:.2f} m above the street and back to {sim.base.position[2]:.2f} m "
              f"in {sim.data.time:.0f} simulated seconds")
