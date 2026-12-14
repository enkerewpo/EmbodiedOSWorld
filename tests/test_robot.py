"""One program, in its own simulation and against a trial."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import runpy

import numpy as np
import pytest

from embodiedosworld import NewMessage, Robot, RobotError, robot as library
from embodiedosworld.simulation import Simulation

ROOT = Path(__file__).resolve().parents[1]


def test_example_stacks_the_blocks(capsys):
    runpy.run_path(str(ROOT/"examples/stack_blocks.py"), run_name="__main__")
    assert "Yellow now sits 48 mm above red" in capsys.readouterr().out


def test_refusals_say_why():
    with Robot("panda") as robot:
        with pytest.raises(RobotError, match="farther away than the arm"):
            robot.arm.move_tcp([3, 0, 0])
        # Closed fingers on top of a block.
        assert not robot.gripper.close()
        robot.arm.move_tcp([.58, -.05, .13])
        with pytest.raises(RobotError, match="did not reach its goal, it is stalled"):
            robot.arm.move_tcp([.58, -.05, .07])
        assert robot.read() is None and robot.base is None


def test_drives_and_looks_with_tiago():
    with Robot("tiago") as robot:
        robot.head.turn(.2, -.1)
        robot.base.navigate(.1, 0)
        assert np.allclose(robot.base.get_odometry(), [.1, 0, 0], atol=.03)
        assert robot.head.capture().rgb.shape == (480, 640, 3)


def test_without_a_trial_there_is_no_robot():
    with pytest.raises(RobotError, match="No trial is running"):
        Robot()


def test_same_calls_inside_a_trial(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(ROOT/"agents")
    import run
    import worker
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(library, "TRIAL", "robot")

    def program():
        robot = Robot()
        assert robot.read() == worker.TEXT[0]
        picture = robot.camera.capture()
        assert picture.frame == "base" and picture.point(320, 240).shape == (3,)
        here, _ = robot.arm.get_tcp_pose()
        with pytest.raises(NewMessage, match="Pick up the red mug"):
            robot.arm.move_tcp(here+[0, .1, 0])
        assert robot.arm.wait() == "reached"
        with pytest.raises(RobotError):
            robot.call("truth")
        return "done"

    # The simulator renders in the main thread, as in a real trial.
    with (Simulation("panda", kitchen="real") as sim, run.Local(library.TRIAL, run.Robot) as server,
          ThreadPoolExecutor(1) as agent):
        server.worker, server.inspect_name, server.timeout = worker.Worker(sim, "panda"), None, .1
        result = agent.submit(program)
        while not result.done():
            server.handle_request()
        assert result.result() == "done"
