"""One program, in its own simulation and against a trial."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

import numpy as np
import pytest

from embodiedosworld import NewMessage, Robot, RobotError, robot as library
from embodiedosworld.downloads import CACHE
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


def test_without_a_running_robot_there_is_none(monkeypatch, tmp_path):
    monkeypatch.setattr(library, "SHARED", tmp_path/"robot")
    with pytest.raises(RobotError, match="No robot is running"):
        Robot()


def test_a_shell_and_a_program_share_one_robot():
    with tempfile.TemporaryDirectory() as home:
        env = os.environ | dict(HOME=home, USERPROFILE=home, EMBODIEDOSWORLD_CACHE=str(CACHE))

        def eosworld(*args):
            return subprocess.run([sys.executable, "-m", "embodiedosworld.cli", *args], env=env, capture_output=True, text=True)

        none = eosworld("call", "state")
        assert none.returncode == 2 and "eosworld robot panda" in none.stderr and not none.stdout
        with subprocess.Popen([sys.executable, "-m", "embodiedosworld.cli", "robot", "panda", "--json"], env=env,
                              stdout=subprocess.PIPE, text=True) as robot:
            try:
                assert json.loads(robot.stdout.readline()) == dict(status="ready", robot="panda")
                assert eosworld("call", "set_gripper", '{"width_m": 0.02, "force_n": 10}').stdout == '"accepted"\n'
                assert json.loads(eosworld("call", "wait", '{"device": "gripper", "timeout_ms": 3000}').stdout)["status"] == "reached"
                program = "from embodiedosworld import Robot; print(Robot().gripper.get_width())"
                width = subprocess.run([sys.executable, "-c", program], env=env, capture_output=True, text=True).stdout
                assert abs(float(width)-.02) < .002
                picture = json.loads(eosworld("call", "capture", '{"camera": "wrist"}').stdout)
                assert Path(picture["rgb_file"]).read_bytes().startswith(b"\x89PNG")
                refused = eosworld("call", "capture", '{"camera": "moon"}')
                assert refused.returncode == 1 and "moon" in refused.stderr
                assert eosworld("robot", "panda").returncode == 2
            finally:
                robot.terminate()
        assert not (Path(home)/".cache/embodiedosworld/robot").exists() or sys.platform == "win32"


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
