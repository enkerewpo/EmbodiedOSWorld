"""Model inputs, in MJCF joint order. All lengths are meters and angles radians."""
from dataclasses import dataclass
from math import inf


@dataclass(frozen=True)
class RobotModel:
    """Where a robot comes from and how its parts are called."""
    source: str
    base: str
    joints: tuple[str, ...]
    limits: tuple[tuple[float, float], ...]
    home: tuple[float, ...]
    station: tuple[float, float, float]  # cup axis and table height
    hand: str
    mount: str  # palm body, or flange site for a separate hand
    reach: float  # palm-frame TCP z
    gripper: tuple[str, str]  # finger contact bodies
    actuators: tuple[str, ...]
    max_width: float
    tcp: str = "tcp"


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
_robotiq = (.154, ("rq_left_pad", "rq_right_pad"), ("rq_fingers_actuator",), .0854)

ROBOTS = {
    "panda": RobotModel(
        "franka_emika_panda/panda.xml", "link0", _names(7),
        (_p, _symmetric(1.7628), _p, (-3.0718, -.0698), _p, (-.0175, 3.7525), _p),
        (0, -.132065, 0, -2.478932, 0, 2.346838, -.785398), _station,
        "panda", "hand", .103, _fingers, ("actuator8",), .08),
    "ur5e": RobotModel(
        "universal_robots_ur5e/ur5e.xml", "base",
        ("shoulder_pan_joint", "shoulder_lift_joint", "elbow_joint",
         "wrist_1_joint", "wrist_2_joint", "wrist_3_joint"),
        (_u, _u, _symmetric(3.1415), _u, _u, _u),
        (2.845998, -1.625396, 2.010794, -1.956181, -1.570792, 1.275184), _station,
        "2f85", "attachment_site", *_robotiq),
    "gen3": RobotModel(
        "kinova_gen3/gen3.xml", "base_link", _names(7, "joint_{}"),
        (_k, _symmetric(2.24), _k, _symmetric(2.57), _k, _symmetric(2.09), _k),
        (-.003623, .45837, 3.151201, -1.626722, -.004883, -1.056467, 1.578192),
        _station, "2f85", "pinch_site", *_robotiq),
    "xarm7": RobotModel(
        "ufactory_xarm7/xarm7.xml", "link_base", _names(7),
        (_x, (-2.059, 2.0944), _x, (-.19198, 3.927), _x, (-1.69297, 3.14159), _x),
        (0, .216716, 0, .870066, 0, .653359, 0), _station,
        "xarm", "xarm_gripper_base_link", .159, _fingers, ("gripper",), .088924),
    "piper": RobotModel(
        "agilex_piper/piper.xml", "base_link", _names(6),
        (_symmetric(2.618), (0, 3.14), (-2.697, 0), _symmetric(1.832),
         _symmetric(1.22), _symmetric(3.14)),
        (-.00404, 1.882158, -1.34968, -.000002, 1.125565, -.004043),
        (.35, 0, .03), "piper", "link6", .11, ("link7", "link8"), ("gripper",), .07),
    "tiago": RobotModel(
        "pal_tiago/tiago_position.xml", "base_link", _names(7, "arm_{}_joint"),
        ((0, 2.74889), (-1.5708, 1.09083), (-3.53429, 1.5708), (-.392699, 2.35619),
         _symmetric(2.0944), _symmetric(1.41372), _symmetric(2.0944)),
        (.547505, .973002, -.982284, 1.754063, 1.016239, -1.095231, .144581),
        (.57, -.2, .55), "tiago", "arm_7_link", .258,
        ("gripper_left_finger_link", "gripper_right_finger_link"),
        ("gripper_left_finger_position", "gripper_right_finger_position"), .09),
}
