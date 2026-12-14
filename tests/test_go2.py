import numpy as np

from embodiedosworld.robots.go2 import Go2


def test_go2_climbs_over_a_flight_of_stairs_on_its_own_legs():
    flight = dict(block="stairs", options=dict(rise=1.02, width=1.6))  # six steps of 17 by 28 cm
    dog = Go2(dict(schema="scene.v1", ground="paving",
                   blocks=[dict(flight, at=[0, 3]), dict(flight, at=[0, 4.68], turn=180)]), yaw=np.pi/2)
    path = [dog.data.qpos[:3].copy()]
    dog.on_step = lambda: path.append(dog.data.qpos[:3].copy())
    dog.walk(0, 3.84)
    assert 1.2 < dog.data.qpos[2] < 1.45
    dog.walk(0, 7)
    assert .22 < dog.data.qpos[2] < .4
    # No jumps: the base never moves faster than 3 m/s.
    assert np.linalg.norm(np.diff(path, axis=0), axis=1).max() < .003
    assert not dog.data.warning.number.any()


def test_go2_sees_with_the_same_camera_as_the_other_robots():
    dog = Go2(dict(schema="scene.v1", ground="paving", blocks=[dict(block="trash_can", name="can", at=[2, 0])]))
    dog.step(forward=0)
    picture = dog.camera.capture()
    assert picture.rgb.shape == (480, 640, 3) and picture.frame == "world"
    # The middle of the can is straight ahead. Its front is about 2 m from the origin.
    x, y, z = picture.point(320, 240)
    assert 1.6 < x < 2.1 and abs(y) < .05 and 0 < z < 1
