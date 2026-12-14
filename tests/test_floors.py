"""Buildings described as text, and the check that a robot can get to every room of them."""
import json
from pathlib import Path
import runpy

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import author
from embodiedosworld.blocks.floors import Plan
from embodiedosworld.robots.go2 import Walker
from embodiedosworld.simulation import Simulation

EXAMPLES = Path(__file__).parents[1]/"examples"
LIBRARY = EXAMPLES/"town_library"
Visitor = runpy.run_path(str(EXAMPLES/"street/visit.py"))["Visitor"]


def room(x, y, **more):
    return dict(x=x, y=y, **more)


def ground(*doors, **rooms):
    rooms = rooms or dict(shop=room([0, 5], [0, 6], windows=["south"]), store=room([5, 9], [0, 6]))
    return dict(rooms=rooms, doors=[{"from": "outside", "to": next(iter(rooms)), "side": "south"}, *doors])


JOIN = {"from": "shop", "to": "store", "kind": "hinged_door"}
LOFT = dict(rooms=dict(loft=room([0, 5], [0, 6])))
ATTIC = dict(rooms=dict(attic=room([0, 5], [0, 6])))
HALL = dict(x=[-9, 6], y=[-6, 6])
STATION = dict(
    floors=[
        ground({"from": "hall", "to": "shop", "width": 1.6, "at": .6, "ramp": "south"},
               {"from": "hall", "to": "staff_room", "kind": "automatic_door", "badge": True, "at": 4},
               hall=room(**HALL), shop=room([6, 11], [-6, 2], rise=.34), staff_room=room([6, 11], [2, 6])),
        dict(rooms=dict(concourse=room(**HALL))), dict(rooms=dict(office=room(**HALL)))],
    escalators=[{"at": [-7, 0], "stories": [1, 2]}], elevators=[{"at": [-2, 4.5], "stories": [1, 3], "start": 3, "hold": 15}],
    stairs=[{"at": [2, 3.5], "stories": [2, 3]}])


def scene(*blocks, **options):
    return dict(schema="scene.v1", ground="paving",
                blocks=[dict(block="building", name="house", at=[0, 4], options=options), *blocks])


def check(folder, scene, **more):
    (folder/"scene.json").write_text(json.dumps(scene), encoding="utf-8")
    return author.check(folder/"scene.json", **more)


@pytest.mark.parametrize("floors, more, message", [
    ([ground(a=room([0, 4], [0, 4]), b=room([3, 8], [0, 4]))], {}, "rooms a and b overlap by 1.00 by 4.00 m on story 1"),
    ([ground(a=room([0, 4], [0, 4]), b=room([4.2, 8], [0, 4]))], {}, "a gap of 0.20 m between a and b"),
    ([ground(a=room([4, 0], [0, 4]))], {}, "'x' is [low, high]"),
    ([ground(a=room([0, 4], [0, 4], floor="marble"))], {}, "unknown floor 'marble'"),
    ([ground(JOIN, shop=room([0, 4], [0, 4]), store=room([9, 12], [0, 4]))], {}, "share no wall on story 1"),
    ([ground({"from": "shop", "to": "attic"})], {}, "story 1 has no room attic. Its rooms are shop, store"),
    ([ground(JOIN, {"from": "shop", "to": "loft"}), LOFT], dict(stairs=[{"at": [2, 3]}]),
     "loft is on story 2, and only elevators and stairs join stories"),
    ([ground({**JOIN, "kind": "automatic_door", "at": 1})], {}, "does not fit at y = 1.00. The wall runs from 0.00 to 6.00"),
    ([ground({"from": "shop", "to": "store", "width": 7})], {}, "the two share only 6.00 m"),
    ([ground(JOIN, {"from": "outside", "to": "store"})], {}, "outside walls to the east, north and south"),
    ([ground()], {}, "no door leads to store on story 1"),
    ([dict(rooms=dict(shop=room([0, 5], [0, 6])))], {}, "nobody can get in"),
    ([ground(JOIN), LOFT], {}, "nothing leads to story 2. Add \"stairs\", \"elevators\" or \"escalators\""),
    ([ground(JOIN), dict(rooms=dict(shop=room([0, 5], [0, 6])))], {}, "the name is taken on story 1"),
    ([ground(JOIN), LOFT], dict(elevators=[{"at": [4.5, 3]}]), "Try \"at\": [3.88, 3.00]"),
    ([ground(JOIN), LOFT], dict(elevators=[{"at": [1.5, 1.2]}]), "people get in from the south"),
    ([ground(JOIN), LOFT], dict(elevators=[{"at": [7, 3]}]), "there is no room around it on story 2"),
    ([ground(JOIN), LOFT], dict(stairs=[{"at": [2, 3]}], elevators=[{"at": [2, 4]}]), "in the same place"),
    ([ground(JOIN, {"from": "outside", "to": "store", "side": "south", "ramp": "west"})], dict(rise=.5),
     "the steps and ramps of shop_door and store_door"),
    ([ground(JOIN), LOFT], dict(elevators=[{"at": [2, 3], "stories": [1, 4]}]), "two or more stories from 1 to 2"),
    ([ground(JOIN), LOFT], dict(elevators=[{"at": [2, 3], "start": 3}]), "'start' is one of its stories, 1 and 2"),
    ([ground(JOIN), LOFT, ATTIC], dict(stairs=[{"at": [2, 3], "stories": [1, 3]}]), "Use \"stories\": [1, 2, 3]"),
    ([ground(JOIN), LOFT, ATTIC], dict(escalators=[{"at": [2, 3]}]), "an escalator joins two stories"),
    ([ground(JOIN), LOFT, ATTIC], dict(stairs=[{"at": [2, 3], "stories": [1, 2]}]), "nothing leads to story 3"),
    ([ground({**JOIN, "badge": True})], {}, "only an automatic_door can ask for a 'badge'"),
    ([ground(JOIN, shop=room([0, 5], [0, 6]), store=room([5, 9], [0, 6], rise=.3))], {},
     "one floor is 0.30 m higher. Use an open door with a 'width'"),
    ([ground({"from": "shop", "to": "store", "width": 1.2}, shop=room([0, 5], [0, 6]),
             store=room([5, 9], [0, 6], rise=.5))], {}, "do not fit into shop"),
    ([ground(JOIN, shop=room([0, 5], [0, 6], rise=2), store=room([5, 9], [0, 6]))], {}, "from 0.00 to 0.60 m here"),
])
def test_mistakes_in_a_description_are_named(floors, more, message):
    given = dict(story=3.2, rise=0.) | more
    problems = Plan(floors, given.pop("story"), given.pop("rise"), **given).problems
    assert any(message in problem for problem in problems), problems


def test_all_mistakes_come_at_once(tmp_path):
    report = check(tmp_path, scene(floors=[ground({"from": "shop", "to": "attic"}, {**JOIN, "width": 3})], facade="gold"))
    assert len(report["problems"]) == 3, report["problems"]
    assert all(problem.startswith("blocks[0]: ") for problem in report["problems"])


def ray(sim, start, way):
    return mj.mj_ray(sim.model, sim.data, start, way, None, 1, -1, None)


def test_walls_floors_and_openings_are_where_the_text_says():
    passage = {"from": "shop", "to": "store", "width": 1.2, "at": 2}
    with Simulation("tiago", scene=scene(floors=[ground(passage), LOFT], stairs=[{"at": [1.5, 3.5]}], rise=.34)) as sim:
        for x, y, floor in ((4, 1, .34), (8, 5, .34), (4, 1, .34+3.4)):
            assert ray(sim, [x, 4+y, floor+1], [0, 0, -1]) == pytest.approx(1, abs=.01)
            assert ray(sim, [x, 4+y, floor+1], [0, 0, 1]) == pytest.approx(3.4-.28-1, abs=.05)
        assert ray(sim, [4, 4+2, 1.34], [1, 0, 0]) > 4.8  # through the passage to the far wall
        assert ray(sim, [4, 4+4, 1.34], [1, 0, 0]) == pytest.approx(1-.07, abs=.01)
        assert ray(sim, [8, 4+3, 8], [0, 0, -1]) == pytest.approx(8-3.74, abs=.01)  # roof of the lower part
        assert {"house:shop", "house:store", "house:loft"} <= {sim.model.site(i).name for i in range(sim.model.nsite)}


def test_routes_tell_wheels_from_legs(tmp_path):
    floors, stairs = [ground(JOIN), LOFT], [{"at": [1.5, 3.5]}]
    report = check(tmp_path, scene(floors=floors, stairs=stairs, rise=.34))
    assert report["ok"], report["problems"]
    assert any("only robots on legs" in note and note.endswith("house:loft") for note in report["notes"])
    doors = [{**door, "ramp": "none"} if door["from"] == "outside" else door for door in floors[0]["doors"]]
    report = check(tmp_path, scene(floors=[{**floors[0], "doors": doors}, LOFT], stairs=stairs, rise=.34))
    assert not any("wheels" in note for note in report["notes"])


def test_furniture_in_a_doorway_cuts_a_room_off(tmp_path):
    shelf = dict(block="bookcase", name="shelf", on="house:store", at=[-1.5, 0], turn=90)
    report = check(tmp_path, scene(shelf, floors=[ground(JOIN)]), output=tmp_path)
    assert [p for p in report["problems"] if "no robot can get from its start to house:store. The way ends near" in p]
    assert str(tmp_path/"story_1.png") in report["pictures"]


def station(robot, start):
    return Simulation(robot, start=start,
                      scene=dict(schema="scene.v1", ground="paving",
                                 blocks=[dict(block="building", name="station", at=[0, 0], options=STATION)]))


def test_routes_follow_the_stories_that_are_served(tmp_path):
    report = check(tmp_path, scene(floors=STATION["floors"], **{k: STATION[k] for k in ("escalators", "elevators", "stairs")}))
    assert report["ok"], report["problems"]
    wheels, legs = (next(n for n in report["notes"] if text in n) for text in ("on wheels and on legs", "only robots on legs"))
    assert "house:office" in wheels and "house:shop" in wheels and legs.endswith("to house:concourse")


def test_a_robot_dog_rides_the_escalator():
    with station("go2", (-7, -5.2, np.pi/2)) as sim:
        Walker(sim).walk(-7, 4.9)
        assert sim.base.position[2] > 3.4


def test_tiago_takes_the_ramp_inside_and_opens_a_door_with_the_badge():
    with station("tiago", (4.5, -5.2, np.pi/2)) as sim:
        robot = Visitor(sim)
        robot.drive(4.9, .6)
        assert robot.base.xpos[2] == pytest.approx(.34, abs=.03)
        robot.drive(8, .6)
        assert robot.base.xpos[2] == pytest.approx(.34, abs=.03)
    with station("tiago", (3, 4, 0)) as sim:
        robot, door = Visitor(sim), sim.blocks.parts["station:staff_room_door"]
        robot.drive(4.9, 4)
        sim.step(1000)
        assert door.state["door"] == "closed"
        robot.press("station:staff_room_door:badge")
        robot.drive(4.8, 4)
        robot.drive(8.5, 4)


def test_an_elevator_passes_a_story_that_it_does_not_serve():
    with station("tiago", (-2, 1, np.pi/2)) as sim:
        robot, elevator = Visitor(sim), sim.blocks.parts["station:elevator"]
        assert elevator.places().keys() == {"landing_1", "landing_3"}
        robot.press("station:elevator:up_1")
        robot.drive(-2, 2.5)
        robot.face(np.pi/2)
        robot.wait(lambda: elevator.state == dict(floor=1, moving=False, door="open"))
        robot.drive(-2, 4.7)
        robot.press("station:elevator:floor_3")
        robot.face(-np.pi/2)
        robot.wait(lambda: elevator.state == dict(floor=3, moving=False, door="open"))
        robot.drive(-2, 1.8)
        assert robot.base.xpos[2] == pytest.approx(6.8, abs=.03)


def test_library_is_clean_and_a_robot_gets_upstairs():
    report = author.check(LIBRARY/"scene.json", task=LIBRARY/"kids_room.bddl")
    assert report["ok"], report["problems"]
    assert any("robots on wheels and on legs" in note and "library:kids_room" in note for note in report["notes"])
    result = author.attempt(LIBRARY/"scene.json", LIBRARY/"kids_room.bddl", LIBRARY/"visit.py")
    assert result["ok"], result
