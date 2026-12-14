"""What the Go2 with an arm can do in a building: open a door, press a button, ride the elevator and carry a parcel.

Everything moves by contact and friction. The places of handles, buttons and parcels are read from the simulator. A real
robot would have to find them with its cameras.
"""
import numpy as np

from ..blocks import load
from .go2 import PERIOD, Walker, wrap
from .go2_piper import CARRY, CLOSE, OVER_TRAY, TRAY

UP = np.array([0., 0., 1.])
OPEN = .07    # m between the fingers
_, DEPTH, HEIGHT = load("parcel").size
GRASP = .045  # how far the fingers reach over a parcel
LEVER = .66   # rad, turns the lever of a door far enough to draw the bolt


class Dog(Walker):
    """The moves that these skills are made of, with nothing but the base, the arm and the gripper of the simulation.

    Places are in the world and directions are unit vectors. The hand is the end of the fingers.
    """

    def __init__(self, sim):
        super().__init__(sim)
        self.arm, self.gripper = sim.arm, sim.gripper

    @property
    def hand(self):
        return self.arm.get_tcp_pose()[0]

    def grip(self, opening):
        """Set the distance between the fingers. They close with limited force."""
        self.gripper.set_width(opening, 20)

    def move_arm(self, goal, speed=1.5, wait=True):
        """Move all joints together. Without waiting, the arm moves during the next steps."""
        self.arm.move_joints(goal, speed, blocking=False)
        for _ in range(500 if wait else 0):
            self.step()
            if abs(self.arm.get_joint_positions()-goal).max() < .03:
                return
        if wait:
            raise RuntimeError("Something holds the arm")

    def reach(self, point, along, across=None, speed=1.5, exact=False, then=()):
        """Bring the hand near a point by the shortest motion of the joints. Returns False if it is out of reach.

        The arm bends so that it also gets to the poses in `then`, one after the other."""
        arm = self.arm
        seeds = [arm.posture, CARRY, OVER_TRAY, *np.random.default_rng(0).uniform(*arm.limits.T, (40, 6))]
        found = [q for seed in seeds if (q := arm.solve(point, along, across, seed, exact)) is not None
                 and self._continues(q, then, exact)]
        if not found:
            return False
        self.move_arm(min(found, key=lambda q: abs(q-arm.posture).max()), speed)
        return True

    def _continues(self, joints, poses, exact):
        for pose in poses:
            joints = self.arm.solve(*pose, start=joints, exact=exact, tolerance=CLOSE)
            if joints is None:
                return False
        return True

    def hold(self, point, along, across=None, drive=(0, 0, 0)):
        """Keep the hand at a point of the world for 20 ms, whatever the trunk does."""
        if not self.arm.aim(point, along, across):
            raise RuntimeError(f"The hand cannot get to {np.round(point, 2)}")
        self.step(*drive)

    def move_hand(self, point, along, across=None, speed=.15, until=None):
        """Move the hand in a straight line while the trunk stands."""
        start = self.arm.tip(self.arm.posture)
        steps = max(1, round(np.linalg.norm(point-start)/speed*1000/PERIOD))
        for k in range(1, steps+1):
            self.hold(start+(point-start)*k/steps, along, across)
            if until is not None and until():
                return True
        return until is None


def _unit(v):
    return np.asarray(v, float)/np.linalg.norm(v)


def _about_z(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _about_y(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _pose(dog, name):
    body = dog.data.body(name)
    return body.xpos.copy(), body.xmat.reshape(3, 3).copy()


def _reachable(dog, pose):
    seeds = (dog.arm.posture, OVER_TRAY, *np.random.default_rng(1).uniform(*dog.arm.limits.T, (40, 6)))
    return any(dog.arm.solve(*pose, seed, exact=True) is not None for seed in seeds)


def _close(dog, pose):
    dog.grip(0)
    for _ in range(25):
        dog.hold(*pose)


def fold(dog):
    """Start to fold the arm for the way. The robot can walk meanwhile."""
    dog.move_arm(CARRY, wait=False)


def open_door(dog, name):
    """Stand in front of a hinged door, turn its lever and push it open by walking."""
    leaf, hinge = dog.data.body(name+":door"), dog.data.joint(name+":door")
    frame = leaf.xmat.reshape(3, 3) @ _about_z(hinge.qpos[0])
    pivot = frame.T @ (dog.data.body(name+":lever").xpos-leaf.xpos)

    def on_lever(turn, opening, away=0., side=1):
        """Hand over the lever, 95 mm from its pivot, when it is turned and the door is open by these angles."""
        now = frame @ _about_z(-opening)
        point = pivot+[-.095*np.cos(turn), .052+away, -.095*np.sin(turn)]
        return leaf.xpos+now @ point, now @ [0, -1, 0], now @ [side*np.sin(turn), 0, -side*np.cos(turn)]

    ahead = frame @ [0, -1, 0]
    yaw = np.arctan2(ahead[1], ahead[0])
    dog.base.height = .04
    dog.grip(OPEN)
    dog.go(*(on_lever(0, 0)[0]-.51*ahead)[:2], yaw)
    # The wrist must have room to turn the lever.
    if not any(dog.reach(*on_lever(0, 0, .07, side), exact=True, then=[on_lever(LEVER, 0, 0, side)])
               for side in (1, -1)):
        raise RuntimeError("The lever of the door is out of reach")
    dog.move_hand(*on_lever(0, 0), speed=.1)
    _close(dog, on_lever(0, 0))
    for turn in np.linspace(0, LEVER, 60):
        dog.hold(*on_lever(turn, 0))
    _push(dog, hinge, lambda opening: on_lever(LEVER, opening), yaw)
    dog.grip(OPEN)
    for _ in range(15):
        dog.step(.1)
    fold(dog)
    dog.wait(2.5)
    dog.base.height = 0.


def _push(dog, hinge, hand, yaw):
    opening = rate = 0.
    end = dog.data.time+8
    while hinge.qpos[0] < .4:
        if dog.data.time > end:
            raise RuntimeError("The door does not open")
        ahead = (_about_z(dog.base.yaw).T @ (hand(opening)[0]-dog.base.position))[0]
        # The legs set the pace, as the arm can only follow so far.
        rate += np.clip(.4*np.clip((.62-ahead)/.06, 0, 1)-rate, -.03, .012)
        opening = min(opening+rate*PERIOD/1000, hinge.qpos[0]+.06)
        turn = np.clip(2*wrap(yaw-dog.base.yaw), -.5, .5)
        dog.hold(*hand(opening), drive=(np.clip(rate+3*(ahead-.5), 0, .6), 0, turn))


def press(dog, name):
    """Press a button with the closed fingers until it gives its signal."""
    button, joint = dog.data.body(name), dog.data.joint(name)
    way = button.xmat.reshape(3, 3) @ dog.model.joint(name).axis
    cap, side = button.xpos-.013*way, np.cross(UP, way)
    lean = (cap-dog.base.position) @ side/.5
    dog.grip(0)
    # Straight on if possible, otherwise from below or from the side.
    ways = [_unit(way+lean*part*side+rise*UP) for rise in (0, .2, .4, .6) for part in (0, .5, 1)]
    for along in ways:
        if dog.reach(cap-.12*along, along, then=[(cap+off*along, along) for off in (-.08, -.04, .012)]):
            break
    else:
        raise RuntimeError(f"{name} is out of reach")
    before = dog.arm.posture.copy()
    if not dog.move_hand(cap+.015*way, along, speed=.06, until=lambda: joint.qpos[0] > .0038):
        raise RuntimeError(f"{name} does not go in")
    dog.move_arm(before, speed=.8)


def take(dog, parcel, into):
    """Grasp an upright parcel by the side that faces the robot and lift it a little."""
    into = _unit(into)
    side = np.cross(UP, into)
    front = dog.data.body(parcel).xpos+[0, 0, HEIGHT/2]-DEPTH/2*into
    dog.grip(OPEN)
    if not dog.reach(front-.07*into, into, side):
        raise RuntimeError("The parcel is out of reach")
    grasp = front+GRASP*into
    dog.move_hand(grasp, into, side, speed=.12)
    _close(dog, (grasp, into, side))
    dog.move_hand(grasp+.02*UP, into, side, speed=.08)


def _hand_for(dog, parcel, center, turn):
    """Hand pose that brings the held parcel with its center to a place and turns it to a given rotation."""
    place, now = _pose(dog, parcel)
    hand = dog.data.site("tip").xmat.reshape(3, 3)
    goal = turn @ now.T @ hand
    return center-goal @ hand.T @ (place+now @ [0, 0, HEIGHT/2]-dog.hand), goal[:, 2], goal[:, 1]


def in_tray(dog, parcel):
    place, trunk = _pose(dog, "base")
    off = trunk.T @ (dog.data.body(parcel).xpos-place)-TRAY
    return abs(off[0]) < .15 and abs(off[1]) < .04 and .03 < off[2] < .09


def stow(dog, parcel):
    """Lay the held parcel into the box on the back, on its narrow side."""
    ways = ([(height, tilt) for height in (.12, .1, .085) for tilt in (.5, .65, .35, .8)],
            [(.05, tilt) for tilt in (.3, .2, .4, .5)],
            [(.004+HEIGHT/2*np.sin(tilt), tilt) for tilt in (0, .1, .2, .3)])
    for end in (1, -1):  # which end of the parcel points to the tail
        lying = np.column_stack(([0, end, 0], [0, 0, -1], [-end, 0, 0]))

        def above(height, tilt):
            place, trunk = _pose(dog, "base")
            center = np.add(TRAY, (0, 0, .062+height))
            return _hand_for(dog, parcel, place+trunk @ center, trunk @ _about_y(tilt) @ lying)

        if all(any(_reachable(dog, above(*way)) for way in options) for options in ways):
            break
    for options in ways:
        if not any(dog.reach(*above(*way), speed=1.2, exact=True) for way in options):
            raise RuntimeError("The box on the back is out of reach")
    place, trunk = _pose(dog, "base")
    hand = trunk.T @ dog.data.site("tip").xmat.reshape(3, 3)
    way_out = _out_of_tray(dog, trunk.T @ (dog.hand-place), np.arctan2(-hand[0, 2], -hand[2, 2]), np.sign(hand[1, 1]))
    dog.grip(OPEN)
    dog.wait(.5)
    for part in np.linspace(0, 1, 75):
        dog.hold(*way_out(part))


def _out_of_tray(dog, start, tilt, side):
    """Path of the hand from inside the box on the back, up and tilted toward the tail."""
    def at(part):
        place, trunk = _pose(dog, "base")
        angle = tilt+(.65-tilt)*part
        return (place+trunk @ (start+.12*part*UP), trunk @ [-np.sin(angle), 0, -np.cos(angle)], trunk @ [0, side, 0])
    return at


def unstow(dog, parcel):
    """Take the parcel out of the box on the back and hold it upright in front."""
    place, trunk = _pose(dog, "base")
    base, lying = _pose(dog, parcel)
    start = trunk.T @ (base+lying @ [0, 0, HEIGHT/2]-place)+(DEPTH/2-GRASP)*UP
    for side in (-1, 1):
        way_out = _out_of_tray(dog, start, 0., side)
        if all(_reachable(dog, way_out(part)) for part in (0, .5, 1)):
            break
    else:
        raise RuntimeError("The box on the back is out of reach")
    dog.grip(OPEN)
    dog.reach(*way_out(1), exact=True)
    for part in np.linspace(1, 0, 90):
        dog.hold(*way_out(part))
    _close(dog, way_out(0))
    for part in np.linspace(0, 1, 90):
        dog.hold(*way_out(part))

    place, trunk = _pose(dog, "base")
    for side in (1, -1):
        _, along, across = _hand_for(dog, parcel, place, trunk @ np.array([[0, side, 0], [-side, 0, 0], [0, 0, 1]]))
        if along @ trunk[:, 0] > .7 and dog.reach(place+trunk @ [.5, 0, .6], along, across, 1.2, exact=True):
            return
    raise RuntimeError("The robot cannot hold the parcel in front")


def put(dog, parcel, spot):
    """Stand the parcel held in front on a surface. `spot` is the middle of its base."""
    _, now = _pose(dog, parcel)
    upright = _about_z(np.round(np.arctan2(now[1, 0], now[0, 0])/(np.pi/2))*np.pi/2)
    over, on = (_hand_for(dog, parcel, np.add(spot, (0, 0, HEIGHT/2+gap)), upright) for gap in (.03, .002))
    hand = dog.data.site("tip").xmat.reshape(3, 3)
    _move(dog, (dog.hand.copy(), hand[:, 2].copy(), hand[:, 1].copy()), over, 1.5)
    _move(dog, over, on, 1.2)
    dog.grip(OPEN)
    for _ in range(25):
        dog.hold(*on)
    _move(dog, on, (on[0]-.12*on[1], *on[1:]), 1.)


def _move(dog, start, end, seconds):
    for part in np.linspace(0, 1, round(seconds*1000/PERIOD)):
        point, along, across = ((1-part)*a+part*b for a, b in zip(start, end))
        along = _unit(along)
        dog.hold(point, along, _unit(across-along*(along @ across)))


def ride(dog, elevator, floor):
    """Call the elevator on the ground floor, get in, choose a floor on the low panel and get out there."""
    building = elevator.split(":")[0]
    lift = next(b for b in dog.blocks[building].inner if b.name == "elevator")
    call = dog.data.body(elevator+":up_1").xpos.copy()
    middle, inside = call[0]-.76, call[1]+1.06

    def wait_for(floor):
        if not dog.wait(40, lambda: lift.state == dict(floor=floor, moving=False, door="open")):
            raise RuntimeError(f"The elevator does not open on floor {floor}")

    dog.base.height = .04
    # The button is high for this robot. It raises its hand first and then steps close to the wall.
    dog.go(call[0], call[1]-.64, np.pi/2, .03)
    if not dog.reach(call-[0, .32, 0], _unit([0, 1, .4])):
        raise RuntimeError("The robot cannot raise its hand")
    dog.go(call[0], call[1]-.47, np.pi/2, .02)
    press(dog, elevator+":up_1")
    dog.base.height = 0.
    dog.go(middle, call[1]-.75, np.pi/2, .05)
    fold(dog)
    wait_for(1)
    dog.go(middle+.05, inside-.15, np.pi/2, .06)
    # The car is small. Turning in parts keeps the robot in the middle.
    for yaw in (np.pi/4, 0):
        dog.go(middle, inside, yaw, .06)
    dog.base.height = .04
    dog.go(middle+.22, inside+.32, 0, .03)
    press(dog, f"{elevator}:low_floor_{floor}")
    dog.base.height = 0.
    fold(dog)
    for yaw in (0, -np.pi/4, -np.pi/2):
        dog.go(middle, inside, yaw, .06)
    wait_for(floor)
    dog.walk(middle, inside-2.4)
