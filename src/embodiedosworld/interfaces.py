"""The devices that a robot is made of, the same for every robot and without a word about any of them.

Programs use these classes and never ask which robot they run on. The drivers in `robots/` implement them for the
simulated robots, and `Robot` implements them for a program that talks to a robot from outside. A robot has the devices
it has: a fixed arm has no base, and a robot dog without an arm has no gripper.

The kinds of devices and what they do follow the primitives of Robonix, see docs/hardware.md. Lengths are meters, angles
radians, forces newtons and quaternions scalar first.
"""
from abc import ABC, abstractmethod

import numpy as np


class Arm(ABC):
    @abstractmethod
    def get_joint_positions(self):
        """Radians, from the base to the hand."""

    @abstractmethod
    def get_tcp_pose(self):
        """Position and quaternion of the point between the fingertips."""

    @abstractmethod
    def move_joints(self, q, speed=1., blocking=True):
        """Move every joint to an angle. `speed` is that of the fastest joint, in rad/s."""

    @abstractmethod
    def move_tcp(self, position, quaternion=None, speed=.2, blocking=True):
        """Move the fingertips in a straight line. Without a quaternion the hand keeps its direction."""


class Gripper(ABC):
    max_width = 0.

    @abstractmethod
    def get_width(self):
        """Opening between the fingers."""

    @abstractmethod
    def set_width(self, width, force=14):
        """Start to open or close, without waiting."""

    @abstractmethod
    def open(self):
        """Open all the way and wait."""

    @abstractmethod
    def close(self, force=14):
        """Close the fingers and wait. True if something keeps them apart."""


class Base(ABC):
    """Whatever carries the robot around, wheels or legs."""

    @abstractmethod
    def get_odometry(self):
        """(x, y, yaw) since the start: x ahead of where the robot first stood, y to its left."""

    @abstractmethod
    def move(self, linear=0., angular=0., sideways=0., seconds=1., blocking=True):
        """Move at a speed in m/s and rad/s for a while. Positive is ahead, turning left and to the left."""


class Joints(ABC):
    """Joints beside the arm, such as those of a head or a lifting torso."""

    @abstractmethod
    def get_positions(self):
        """Where they are."""


class Camera(ABC):
    @abstractmethod
    def capture(self):
        """A `Picture`."""


class Driver(ABC):
    """What a device needs besides, so that the tools can start, watch and stop it without knowing the robot."""
    tolerance = .01  # how close to its target counts as there
    moving = False   # a motion is still planned

    @abstractmethod
    def measure(self):
        """Where it is, as an array. If that no longer changes, the device stands still."""

    @abstractmethod
    def reached(self):
        """Whether it got where the last command sent it."""

    @abstractmethod
    def stop(self):
        """Hold still."""

    def update(self):
        """Runs every millisecond, before the physics."""


class ArmDriver(Arm, Driver):
    """An arm that can also follow the path of a motion planner."""

    @abstractmethod
    def follow(self, points, times):
        """Start to go through joint angles, each at its time in seconds from now."""

    def _check_path(self, points, times):
        points, times = np.asarray(points, float), np.asarray(times, float)
        low, high = np.asarray(self.limits).T
        if (points.ndim != 2 or points.shape != (len(times), len(low)) or not len(times)
                or not (np.isfinite(points).all() and np.isfinite(times).all())
                or times[0] < 0 or (np.diff(times) <= 0).any()
                # A planner that read rounded limits may pass them by a hair.
                or (points < low-1e-5).any() or (points > high+1e-5).any()):
            raise ValueError("Invalid trajectory")
        return np.clip(points, low, high), times


class BaseDriver(Base, Driver):
    """A base that follows a velocity and knows how to get somewhere with its kind of body."""
    max_linear = max_sideways = max_angular = 0.
    velocity = (0., 0., 0.)  # ahead, turning and sideways, as last commanded
    radius = .3       # of the circle that it needs to turn around
    near = .1         # from here on it only adjusts its place
    stands = 0.       # height of that body above the floor, as the robot starts
    laser = 0.        # height of the laser above the body that carries the robot
    sees = None       # geom groups that the laser sees, if not all
    level = False     # the laser stays level while the body sways
    fallen = False

    @abstractmethod
    def set_velocity(self, linear, angular, sideways=0.):
        """Hold a speed ahead, a turning speed to the left and a speed to the left until the next command."""

    @abstractmethod
    def head_for(self, angle, distance):
        """Set the velocity toward a point this far away, in a direction counted from straight ahead."""

    @abstractmethod
    def settle(self, ahead, left, turn):
        """Set the velocity for the last bit of the way. True once the robot stands there."""

    @abstractmethod
    def place(self, x, y, yaw=0., z=0.):
        """Put the robot somewhere in the world before the start."""

    def move(self, linear=0., angular=0., sideways=0., seconds=1., blocking=True):
        self.set_velocity(linear, angular, sideways)
        if blocking:
            self._sim.step(round(1000*seconds))
            self.stop()

    def measure(self):
        return self.get_odometry()

    def reached(self):
        """A base is there when `settle` says so."""
        return False
