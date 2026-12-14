from copy import copy
from pathlib import Path
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.predicates import Predicates, load_task
from embodiedosworld.simulation import Simulation

TASKS = Path(__file__).parents[1] / "tasks"


@pytest.fixture(scope="module")
def kitchen():
    with Simulation(kitchen=True, particles=10) as sim:
        sim.step(250)
        yield sim


@pytest.fixture
def state(kitchen):
    return Predicates(SimpleNamespace(model=kitchen.model, data=copy(kitchen.data),
                                      robot=kitchen.robot))


def pose(state, name):
    joint_id = state.model.body(name).jntadr[0]
    return state.data.joint(joint_id).qpos


def test_tasks_start_unsolved(state):
    original = state.data.qpos.copy()
    for task in ("lift_cup", "move_mug", "open_drawer", "stow_bottle", "pour_water"):
        goal = load_task(TASKS / f"{task}.bddl")
        assert all(goal.checks(state, initial=True).values()), task
        assert not goal(state), task
    np.testing.assert_array_equal(original, state.data.qpos)


@pytest.mark.parametrize("top,bottom", [("cup", "cup2"), ("cup2", "cup")])
def test_stack_accepts_either_order_with_matching_support(state, top, bottom):
    goal = load_task(TASKS / "showcase_stack.bddl")
    facts = {("ontop", top, bottom), ("ontop", bottom, "table"),
             ("upright", top), ("upright", bottom)}
    state.test = lambda *atom: atom in facts
    assert goal(state)
    for required in facts.copy():
        facts.remove(required)
        assert not goal(state), required
        facts.add(required)
    for cup in (top, bottom):
        contact = ("touching", "agent", cup)
        facts.add(contact)
        assert not goal(state)
        facts.remove(contact)
    # The upper cup touching the table cannot substitute for the lower one.
    facts.remove(("ontop", bottom, "table"))
    facts.add(("ontop", top, "table"))
    assert not goal(state)


def test_lift_requires_grasp_and_clearance():
    goal = load_task(TASKS / "lift_cup.bddl")
    with Simulation() as sim:
        p = Predicates(sim)
        assert not p.test("filled", "cup", "water")
        assert not p.test("no_spill", "cup")
        target = np.array(sim.robot.station) + [0, 0, .046]
        _, quat = sim.arm.get_tcp_pose()
        sim.arm.move_tcp(target, quat)
        sim.gripper.close(14)
        assert p.test("grasped", "cup")
        assert not p.test("released", "cup")
        assert not goal(p)
        target[2] += .1
        sim.arm.move_tcp(target, quat)
        sim.step(200)
        assert goal(p)
        assert not p.test("ontop", "cup", "table")


def test_single_finger_contact_is_neither_grasp_nor_release():
    model = mj.MjModel.from_xml_string("""
    <mujoco><worldbody>
      <body name="left" pos="-.019 0 0"><geom size=".01"/></body>
      <body name="right" pos=".03 0 0"><geom size=".01"/></body>
      <body name="cup"><freejoint/><geom size=".01"/></body>
    </worldbody></mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    p = Predicates(SimpleNamespace(model=model, data=data,
                                   robot=SimpleNamespace(gripper=("left", "right"))))
    assert p.test("touching", "left", "cup")
    assert not p.test("ontop", "cup", "left")
    assert not p.test("grasped", "cup")
    assert not p.test("released", "cup")
    pose(p, "cup")[2] += .1
    mj.mj_forward(model, data)
    assert p.test("released", "cup")


def test_placement_rejects_motion_hover_and_tilt(state):
    p = state
    goal = load_task(TASKS / "move_mug.bddl")
    mug = pose(p, "mug")
    mug[:2] = p.data.body("bowl").xpos[:2] + [-.14, 0]
    mj.mj_forward(p.model, p.data)
    assert goal(p)
    joint = p.data.joint(p.model.body("mug").jntadr[0])
    joint.qvel[0] = .1
    mj.mj_forward(p.model, p.data)
    assert p.test("touching", "mug", "table")
    assert not p.test("ontop", "mug", "table")
    joint.qvel[:] = 0
    mug[2] += .01
    mj.mj_forward(p.model, p.data)
    assert not goal(p)
    mug[3:] = [np.cos(.2), np.sin(.2), 0, 0]
    mj.mj_forward(p.model, p.data)
    assert not p.test("upright", "mug")


def test_bindings_opening_and_containment(state):
    p = state
    goal = load_task(TASKS / "open_drawer.bddl", {"drawer_top": "drawer_bottom"})
    slide = p.data.joint("drawer_bottom")
    slide.qpos[0] = .21
    assert not goal(p) and not p.test("closed", "drawer_bottom")
    slide.qpos[0] = .4
    assert goal(p)
    assert not load_task(TASKS / "open_drawer.bddl")(p)
    stow = load_task(TASKS / "stow_bottle.bddl")
    bottle = pose(p, "bottle")
    bottle[:3] = p.data.site("fridge_inside").xpos
    mj.mj_forward(p.model, p.data)
    assert stow(p)
    bottle[2] += .8  # Origin is still inside but the cap protrudes.
    mj.mj_forward(p.model, p.data)
    assert not stow(p)


def test_rigid_vessel_containment(state):
    p = state
    block = pose(p, "block0")
    block[:3] = p.data.body("bowl").xpos + [0, 0, .030]
    mj.mj_forward(p.model, p.data)
    assert p.test("inside", "block0", "bowl")
    block[0] += .08
    mj.mj_forward(p.model, p.data)
    assert not p.test("inside", "block0", "bowl")


def test_filled_counts_real_particles(state):
    p = state
    pour = load_task(TASKS / "pour_water.bddl")
    assert p.test("no_spill", "cup")
    assert p.test("filled", "cup", "water")
    delta = p.data.body("bowl").xpos - p.data.body("cup").xpos
    for i in range(8):
        start = p.model.jnt_qposadr[p.model.body(f"drop{i}").jntadr[0]]
        p.data.qpos[start:start+3] += delta
        mj.mj_forward(p.model, p.data)
        assert not p.test("no_spill", "cup")
        assert pour(p) == (i == 7)
    assert not p.test("filled", "cup")


def test_quantified_bddl_and_invalid_inputs(state, tmp_path):
    path = tmp_path / "units.bddl"
    template = """(define (problem units) (:domain kitchen)
        (:objects first second - cup.n.01) (:init) (:goal %s))"""
    path.write_text(template % "(forall (?c - cup.n.01) (upright ?c))", encoding="utf-8")
    bindings = {"first": "cup", "second": "mug"}
    task = load_task(path, bindings)
    assert task(state)
    pose(state, "mug")[3:] = [0, 1, 0, 0]
    mj.mj_forward(state.model, state.data)
    assert not task(state)
    path.write_text(template % "(exists (?c - cup.n.01) (upright ?c))", encoding="utf-8")
    assert load_task(path, bindings)(state)
    with pytest.raises(ValueError, match="Unknown binding"):
        load_task(path, {"third": "cup"})
    for expr in ("(missing first)", "(inside first)", "(upright other)", "(and)",
                 "(upright first) (upright second)"):
        path.write_text(template % expr, encoding="utf-8")
        with pytest.raises(ValueError):
            load_task(path, bindings)


def test_in_requires_floor_support_and_full_base(state, tmp_path):
    path = tmp_path / "placement.bddl"
    path.write_text("""(define (problem placement) (:domain kitchen)
        (:objects mug - mug.n.04 bowl - bowl.n.01)
        (:init) (:goal (in mug bowl)))""", encoding="utf-8")
    goal = load_task(path)
    p = state
    mug = pose(p, "mug")
    bowl = p.data.body("bowl").xpos.copy()
    mug[3:] = [1, 0, 0, 0]
    for x, z, fits in ((0, .00599, True), (.050, .00599, True),
                       (.056, .00599, False), (0, .010, False), (.070, .05499, False)):
        mug[:3] = bowl + [x, 0, z]
        mj.mj_forward(p.model, p.data)
        assert not p.test("inside", "mug", "bowl")
        if z == .05499:
            assert p.test("ontop", "mug", "bowl")  # rim only
        assert goal(p) == fits, (x, z)


def test_in_box_base_and_motion(state):
    p = state
    block = pose(p, "block0")
    block[:3] = p.data.body("bowl").xpos + [0, 0, .02999]
    mj.mj_forward(p.model, p.data)
    assert p.test("in", "block0", "bowl")
    p.data.joint(p.model.body("block0").jntadr[0]).qvel[0] = .1
    mj.mj_forward(p.model, p.data)
    assert not p.test("in", "block0", "bowl")
