"""The robots: which model and which devices each of them has. All lengths are meters and angles radians.

A new robot is one entry in ROBOTS. If it needs a driver of its own, that is a class for one of the interfaces in
interfaces.py. This file does not import MuJoCo, as the command line only needs the names.
"""
from dataclasses import dataclass, field
from importlib import import_module
from math import inf, pi


@dataclass(frozen=True)
class RobotModel:
    """Where a robot comes from, what drives its devices and how its parts are called."""
    title: str
    source: str  # in MuJoCo Menagerie, or a function here that makes the model
    base: str
    devices: dict[str, str] = field(hash=False)  # arm, gripper, base, head and torso, each with its driver
    # Of the arm, in the order of the model
    joints: tuple[str, ...] = ()
    limits: tuple[tuple[float, float], ...] = ()
    home: tuple[float, ...] = ()
    station: tuple[float, float, float] | None = None  # cup axis and table height, if it has a worktable
    hand: str = ""
    mount: str = ""  # palm body, or flange site for a separate hand
    reach: float = 0.  # palm-frame TCP z
    gripper: tuple[str, ...] = ()  # finger contact bodies
    actuators: tuple[str, ...] = ()
    max_width: float = 0.
    tcp: str = "tcp"
    hand_height: tuple[float, float] | None = None  # above the ground, where a robot that gets around can grasp and press

    @property
    def mobile(self):
        return "base" in self.devices


def load(name):
    """A driver or another part of this package by its name, such as `go2.Legs`."""
    module, name = name.split(".")
    return getattr(import_module(f".{module}", __name__), name)


def _names(n, pattern="joint{}"):
    return tuple(pattern.format(i + 1) for i in range(n))


def _symmetric(limit):
    return (-limit, limit)


_p = _symmetric(2.8973)
_u = _symmetric(6.28319)
_k = _symmetric(inf)
_x = _symmetric(6.28319)
_station = (.46, 0, .05)

_fingers = ("left_finger", "right_finger")
_panda = dict(arm="drivers.ServoArm", gripper="drivers.PandaHand")
_xarm = dict(arm="drivers.ServoArm", gripper="drivers.XArmGripper")
_2f85 = dict(arm="drivers.ServoArm", gripper="drivers.Robotiq2F85")
_piper = dict(arm="drivers.ServoArm", gripper="drivers.SlidingFingers")
_tiago = dict(arm="drivers.ServoArm", gripper="drivers.TiagoGripper", base="drivers.Wheels",
              head="drivers.Head", torso="drivers.Torso")
_robotiq = (.154, ("rq_left_pad", "rq_right_pad"), ("rq_fingers_actuator",), .0854)

ROBOTS = {
    "panda": RobotModel(
        "Franka Panda arm", "franka_emika_panda/panda.xml", "link0", _panda, _names(7),
        (_p, _symmetric(1.7628), _p, (-3.0718, -.0698), _p, (-.0175, 3.7525), _p),
        (0, -.132065, 0, -2.478932, 0, 2.346838, -.785398), _station,
        "panda", "hand", .103, _fingers, ("actuator8",), .08),
    "ur5e": RobotModel(
        "Universal Robots UR5e arm", "universal_robots_ur5e/ur5e.xml", "base", _2f85,
        ("shoulder_pan_joint", "shoulder_lift_joint", "elbow_joint",
         "wrist_1_joint", "wrist_2_joint", "wrist_3_joint"),
        (_u, _u, _symmetric(3.1415), _u, _u, _u),
        (2.845998, -1.625396, 2.010794, -1.956181, -1.570792, 1.275184), _station,
        "2f85", "attachment_site", *_robotiq),
    "gen3": RobotModel(
        "Kinova Gen3 arm", "kinova_gen3/gen3.xml", "base_link", _2f85, _names(7, "joint_{}"),
        (_k, _symmetric(2.24), _k, _symmetric(2.57), _k, _symmetric(2.09), _k),
        (-.003623, .45837, 3.151201, -1.626722, -.004883, -1.056467, 1.578192),
        _station, "2f85", "pinch_site", *_robotiq),
    "xarm7": RobotModel(
        "UFACTORY xArm7 arm", "ufactory_xarm7/xarm7.xml", "link_base", _xarm, _names(7),
        (_x, (-2.059, 2.0944), _x, (-.19198, 3.927), _x, (-1.69297, 3.14159), _x),
        (0, .216716, 0, .870066, 0, .653359, 0), _station,
        "xarm", "xarm_gripper_base_link", .159, _fingers, ("gripper",), .088924),
    "piper": RobotModel(
        "AgileX PiPER arm", "agilex_piper/piper.xml", "base_link", _piper, _names(6),
        (_symmetric(2.618), (0, 3.14), (-2.697, 0), _symmetric(1.832),
         _symmetric(1.22), _symmetric(3.14)),
        (-.00404, 1.882158, -1.34968, -.000002, 1.125565, -.004043),
        (.35, 0, .03), "piper", "link6", .11, ("link7", "link8"), ("gripper",), .07),
    "tiago": RobotModel(
        "PAL TIAGo, an arm on wheels", "pal_tiago/tiago_position.xml", "base_link", _tiago, _names(7, "arm_{}_joint"),
        ((0, 2.74889), (-1.5708, 1.09083), (-3.53429, 1.5708), (-.392699, 2.35619),
         _symmetric(2.0944), _symmetric(1.41372), _symmetric(2.0944)),
        (.547505, .973002, -.982284, 1.754063, 1.016239, -1.095231, .144581),
        (.57, -.2, .55), "tiago", "arm_7_link", .258,
        ("gripper_left_finger_link", "gripper_right_finger_link"),
        ("gripper_left_finger_position", "gripper_right_finger_position"), .09, hand_height=(.3, 1.6)),
    "go2": RobotModel("Unitree Go2 robot dog", "go2.spec", "base", dict(base="go2.Legs")),
    "go2_piper": RobotModel(
        "Unitree Go2 robot dog with a PiPER arm", "go2_piper.spec", "base",
        dict(arm="go2_piper.CarriedArm", gripper="go2_piper.Fingers", base="go2_piper.LoadedLegs"),
        _names(6, "arm_joint{}"),
        # Two hundredths of a radian inside the ranges of the model, which are those that the maker states.
        (_symmetric(2.598), (.02, 3.12), (-2.677, -.02), _symmetric(1.725), _symmetric(1.2), _symmetric(2.074)),
        (-pi/3, 1.2, -1.35, 0, .15, 0),  # folded above the head
        gripper=("arm_link7", "arm_link8"), actuators=("arm_gripper",), max_width=.07, tcp="tip",
        hand_height=(.4, 1.)),
}
