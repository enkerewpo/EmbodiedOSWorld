from pathlib import Path
import runpy

import mujoco as mj
import numpy as np

from embodiedosworld import blocks
from embodiedosworld.robots import go2_piper_skills as skills
from embodiedosworld.robots.go2_piper import ARM, LINKS, TORQUE, Go2Piper, robot
from embodiedosworld.simulation import Simulation

delivery = runpy.run_path(str(Path(__file__).parents[1]/"examples/street/go2_delivery.py"))


def test_arm_stays_within_what_its_maker_states():
    model = robot().compile()
    ranges = np.array([model.joint(j).range for j in ARM])
    assert (abs(ranges[[3, 5]]) <= [[1.745], [2.0945]]).all()
    assert (model.actuator_ctrlrange[[model.actuator(j).id for j in ARM], 1] == TORQUE).all()
    # Nothing holds the robot or its arm but the joints.
    assert not model.body_gravcomp.any() and model.nmocap == 0
    assert (model.eq_type == mj.mjtEq.mjEQ_JOINT).all()
    assert 4.5 < sum(model.body(f"arm_{part}").mass[0] for part in LINKS) < 4.8


def test_door_stays_shut_until_its_lever_is_turned():
    assert "hinged_door" in blocks.kinds()
    scene = dict(schema="scene.v1", ground="paving", blocks=[dict(block="hinged_door", name="door", at=[0, 2])])
    with Simulation("tiago", scene=scene) as sim:
        hinge, lever = (sim.model.joint(f"door:{part}").dofadr[0] for part in ("door", "lever"))

        def push(turn):
            """Torque on the hinge, as from 50 N at the lever, while another one turns the lever."""
            sim.data.qfrc_applied[[hinge, lever]] = 55, turn
            sim.step(1500)
            return sim.data.joint("door:door").qpos[0]

        assert push(0) < .005
        assert push(2.2) > .3


def test_go2_opens_a_door_by_its_lever():
    scene = dict(schema="scene.v1", ground="paving", blocks=[dict(block="hinged_door", name="door", at=[0, 2],
                                                                  turn=180)])
    dog = Go2Piper(scene, yaw=np.pi/2)
    skills.open_door(dog, "door")
    dog.walk(.1, 3.5)
    assert dog.data.joint("door:door").qpos[0] > .4
    assert not dog.data.warning.number.any()


def test_go2_takes_a_parcel_out_of_the_locker_and_carries_it():
    parcel = delivery["PARCEL"]
    dog = Go2Piper(delivery["scene"](), 8.4, 11.3, 0)
    dog.unseen = dog.model.body(parcel).id
    delivery["fetch"](dog)
    assert skills.in_tray(dog, parcel)
    dog.walk(8.2, 9.6)
    dog.walk(5., 9.6)
    assert skills.in_tray(dog, parcel)
