"""Sensors that a system can ask for besides the cameras: a level laser scan, a 3D lidar and an inertial unit."""
import mujoco as mj
import numpy as np

SCAN_BEAMS, SCAN_RANGE = 720, (.05, 12.)
RINGS, RING_BEAMS = np.deg2rad(np.linspace(-15, 15, 16)), 450
MID360_POINTS, MID360_ELEVATIONS = 20000, np.deg2rad([-7., 52.])  # in each sweep of 0.1 s
MID360_STEPS = .7548776662466927, .5698402909980532  # of the R2 sequence, which fills a plane evenly


def _rays(elevations, beams):
    """Directions counterclockwise from behind the robot, ring by ring."""
    around = np.arange(beams)*2*np.pi/beams-np.pi
    up, around = (a.ravel() for a in np.meshgrid(elevations, around, indexing="ij"))
    return np.column_stack((np.cos(up)*np.cos(around), np.cos(up)*np.sin(around), np.sin(up)))


SCAN_RAYS, RING_RAYS = _rays([0.], SCAN_BEAMS), _rays(RINGS, RING_BEAMS)


def _mid360(sweep):
    """The Livox Mid-360 looks in other directions in every sweep, so that its points fill the view with time. The real
    one draws rosettes. This one spreads the directions evenly over the same view."""
    i = np.arange(MID360_POINTS)+sweep*MID360_POINTS
    around, share = (i*step % 1 for step in MID360_STEPS)
    around, up = 2*np.pi*around-np.pi, MID360_ELEVATIONS[0]+share*np.ptp(MID360_ELEVATIONS)
    return np.column_stack((np.cos(up)*np.cos(around), np.cos(up)*np.sin(around), np.sin(up)))


# 3D lidars by name: their directions in each sweep, and their range in meters
LIDARS = {"16-ring": (lambda sweep: RING_RAYS, (.2, 40.)), "mid360": (_mid360, (.1, 40.))}


class Lidar:
    """Both lidars sit above the middle of the base. The robot casts a shadow in them and does not appear itself."""

    def __init__(self, sim, model="16-ring"):
        self._sim, (self._directions, self._reach) = sim, LIDARS[model]
        self._body = sim.model.body(sim.robot.base).id
        self.mount = np.array([0., 0., sim.base.laser])
        # A scan for driving on floors is leveled if the body sways, as on legs.
        self.level = sim.base.level

    def _cast(self, rays, level, reach):
        sim, body = self._sim, self._sim.data.body(self._body)
        axes = body.xmat.reshape(3, 3)
        if level:
            c, s = axes[:2, 0]/np.linalg.norm(axes[:2, 0])
            axes = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        distance, hit = np.empty(len(rays)), np.empty(len(rays), np.int32)
        mj.mj_multiRay(sim.model, sim.data, body.xpos+axes @ self.mount, (rays @ axes.T).ravel(), sim.base.sees,
                       True, self._body, hit, distance, None, len(rays), reach[1])
        own = sim.model.body_rootid[sim.model.geom_bodyid[hit]] == sim.model.body_rootid[self._body]
        distance[(hit < 0) | own | (distance < reach[0])] = np.inf
        return distance

    def scan(self):
        """Meters to the next surface for each direction in SCAN_RAYS, or infinity."""
        return self._cast(SCAN_RAYS, self.level, SCAN_RANGE)

    def cloud(self):
        """Points in meters from the lidar, in the axes of the base."""
        rays = self._directions(round(self._sim.data.time*10))
        distance = self._cast(rays, False, self._reach)
        seen = np.isfinite(distance)
        return distance[seen, None]*rays[seen]


class Imu:
    """An inertial unit with a compass in the middle of the base. Its orientation refers to east, north and up. A scene
    that does not say where north is has it along +y."""

    def __init__(self, sim):
        self._sim, self._body = sim, sim.model.body(sim.robot.base).id

    def read(self):
        """Quaternion, turning speed in rad/s and acceleration in m/s² with gravity, in the axes of the base."""
        m, d, gnss, motion, force = self._sim.model, self._sim.data, self._sim.gnss, np.empty(6), np.empty(6)
        mj.mj_rnePostConstraint(m, d)
        mj.mj_objectVelocity(m, d, mj.mjtObj.mjOBJ_XBODY, self._body, motion, 1)
        mj.mj_objectAcceleration(m, d, mj.mjtObj.mjOBJ_XBODY, self._body, force, 1)
        half, quaternion = -(gnss.north if gnss else 0.)/2, np.empty(4)
        mj.mju_mulQuat(quaternion, np.array([np.cos(half), 0, 0, np.sin(half)]), d.xquat[self._body])
        return quaternion, motion[:3], force[3:]
