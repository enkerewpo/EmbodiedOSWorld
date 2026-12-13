"""TIAGo crosses the street, enters the office, calls the elevator with its finger and gets out on floor 3.

    python examples/street/visit.py
    python -m embodiedosworld.author try examples/street/scene.json examples/street/third_floor.bddl examples/street/visit.py
"""
from pathlib import Path

import mujoco as mj
import numpy as np

from embodiedosworld.sdk import Simulation

# Arm pose with the closed gripper ahead at the height of an elevator button.
READY = [.17, .87, -1.60, 1.34, .64, -.20, .21]


def wrap(angle):
    return (angle+np.pi) % (2*np.pi)-np.pi


class Visitor:
    def __init__(self, sim):
        self.sim, self.base = sim, sim.data.body("base_link")
        sim.gripper.close()

    def heading(self):
        return np.arctan2(self.base.xmat[3], self.base.xmat[0])

    def face(self, yaw):
        for _ in range(1500):
            error = wrap(yaw-self.heading())
            if abs(error) < .005:
                break
            self.sim.base.set_velocity(0, np.clip(2.5*error, -1, 1))
            self.sim.step(10)
        self.sim.base.stop()
        self.sim.step(200)

    def drive(self, x, y):
        for _ in range(6000):
            way = np.array([x, y])-self.base.xpos[:2]
            distance = np.linalg.norm(way)
            if distance < .02:
                break
            error = wrap(np.arctan2(way[1], way[0])-self.heading())
            speed = 0 if abs(error) > .25 else np.clip(1.2*distance, .05, .4)
            self.sim.base.set_velocity(speed, np.clip(2.5*error, -1, 1))
            self.sim.step(10)
        else:
            raise RuntimeError(f"The robot is stuck {distance:.2f} m from ({x}, {y})")
        self.sim.base.stop()
        self.sim.step(100)

    def press(self, name):
        """Stand in front of a button and push it with closed fingers."""
        m, d, arm = self.sim.model, self.sim.data, self.sim.arm
        button = d.body(name)
        way = button.xmat.reshape(3, 3) @ m.joint(name).axis
        left = np.array([-way[1], way[0]])
        self.drive(*(button.xpos[:2]-.87*way[:2]+.30*left))
        self.face(np.arctan2(way[1], way[0]))
        up, grip = np.array([0, 0, 1.]), np.zeros(4)
        mj.mju_mat2Quat(grip, np.column_stack((up, np.cross(way, up), way)).ravel())
        arm.move_joints(READY, speed=1.2)
        cap = button.xpos-.018*way
        arm.move_tcp(cap-.04*way, grip, speed=.2)
        arm.move_tcp(cap+.012*way, grip, speed=.05, blocking=False)
        for _ in range(300):
            self.sim.step(10)
            if d.joint(name).qpos[0] > .0035:
                break
        else:
            raise RuntimeError(f"{name} was not pressed")
        self.sim.step(150)
        arm.move_tcp(cap-.08*way, grip, speed=.15)
        arm.move_joints(self.sim.robot.home, speed=1.2)

    def wait(self, test, seconds=40):
        for _ in range(50*seconds):
            if test():
                return
            self.sim.step(20)
        raise RuntimeError("Waited too long")


def visit(sim):
    robot, office = Visitor(sim), sim.blocks["office"]
    elevator = next(b for b in office.inner if b.name == "elevator")
    car = sim.data.body("office:elevator:up_1").xpos[:2]+[-.78, 1.06]
    for x, y in ((0, 4.6), (9.4, 7.), (9.4, 9.75), (0, 9.6), (0.6, 12.2), (0.6, 17.8), (-3.5, 17.8)):
        robot.drive(x, y)
    robot.press("office:elevator:up_1")
    robot.drive(car[0], car[1]-2)
    robot.face(np.pi/2)
    robot.wait(lambda: elevator.state == dict(floor=1, moving=False, door="open"))
    robot.drive(car[0], car[1]+.2)
    robot.press("office:elevator:floor_3")
    robot.face(-np.pi/2)
    robot.wait(lambda: elevator.state == dict(floor=3, moving=False, door="open"))
    robot.drive(car[0], car[1]-2.4)


def solve(sim, where):
    visit(sim)


if __name__ == "__main__":
    with Simulation("tiago", scene=Path(__file__).with_name("scene.json")) as sim:
        sim.step(500)
        visit(sim)
        height = sim.data.body("base_link").xpos[2]
        print(f"On the third floor, {height:.2f} m above the street, after {sim.data.time:.0f} simulated seconds")
