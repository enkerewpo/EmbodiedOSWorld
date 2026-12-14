"""A satellite positioning receiver with RTK, inside the same world as the robot.

The buildings of the scene decide which satellites the antenna sees. Open sky gives an RTK fix, the foot of a
tall wall costs satellites and accuracy, and indoors there is no position at all. The model works on ranges and
geometry. It does not simulate radio signals, so reflections are not modeled.
"""
import mujoco as mj
import numpy as np

EARTH, SPIN = 6378137., 7.2921151e-5          # radius in meters, rotation in rad/s
# Orbit radius in meters, inclination in degrees, planes and satellites per plane of three nominal constellations.
ORBITS = ((26559.7e3, 55, 6, 4), (29599.8e3, 56, 3, 8), (27906.1e3, 55, 3, 8))
MASK = np.radians(10)                         # satellites below this elevation are ignored
EPOCH = .1                                    # seconds between solutions
ATMOSPHERE, CODE, FLOAT, CARRIER = 1.2, .6, .15, .006   # range error of one satellite in meters
SETTLE = 8.                                   # seconds of unbroken tracking before the receiver fixes
CORRECTION_LIFE = 10.                         # seconds that old corrections stay useful


def _turn(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def satellites(seconds):
    """Earth-fixed positions of every satellite."""
    out = []
    for radius, tilt, planes, count in ORBITS:
        rate, tilt = np.sqrt(3.986004418e14/radius**3), np.radians(tilt)
        for p in range(planes):
            u = 2*np.pi*(np.arange(count)/count+p/(planes*count))+rate*seconds
            node = 2*np.pi*p/planes-SPIN*seconds
            flat = radius*np.array([np.cos(u), np.sin(u)*np.cos(tilt), np.sin(u)*np.sin(tilt)])
            out.append((_turn(node) @ flat).T)
    return np.concatenate(out)


class Receiver:
    """An antenna on the robot. `latitude`, `longitude` and `altitude` belong to the origin of the scene,
    `north` is the direction of north in degrees counter-clockwise from +y, and `time` moves the satellites."""

    def __init__(self, sim, latitude, longitude, altitude=0., north=0., time=0., *, height=1.6, seed=0):
        self._sim, self.base = sim, sim.data.body(sim.robot.base)
        self.origin, self.time, self.height = (latitude, longitude, altitude), time, height
        self.sky_from = self.corrections_from = 0.   # a fault moves these times ahead
        lat, lon = np.radians([latitude, longitude])
        self._up = np.array([np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)])
        east = np.array([-np.sin(lon), np.cos(lon), 0])
        self._enu = np.stack([east, np.cross(self._up, east), self._up])   # earth-fixed to east, north, up
        self.north = np.radians(north)
        self._scene = _turn(self.north)                             # east, north, up to scene axes
        self._random = np.random.default_rng(seed)
        count = sum(planes*each for _, _, planes, each in ORBITS)
        self._bias = self._random.normal(0, ATMOSPHERE, count)
        self._ambiguity = self._random.normal(0, FLOAT, count)
        self._tracked = np.zeros(count)
        self._good, self._age, self._due = 0., 0., -np.inf
        self.step()

    def antenna(self):
        return self.base.xpos+[0, 0, self.height]

    def visible(self):
        """Indices of satellites with a clear line to the antenna, and unit vectors to them in scene axes."""
        sky = satellites(self.time+self._sim.data.time) @ self._enu.T-[0, 0, EARTH]
        sky /= np.linalg.norm(sky, axis=1)[:, None]
        rays, seen = sky @ self._scene.T, []
        hit, start = np.zeros(1, np.int32), self.antenna()
        for i in np.flatnonzero(sky[:, 2] > np.sin(MASK)):
            if mj.mj_ray(self._sim.model, self._sim.data, start, rays[i], None, 1, -1, hit) < 0:
                seen.append(i)
        return np.array(seen, int), rays

    def step(self):
        """Solve once per epoch."""
        now = self._sim.data.time
        if now < self._due:
            return
        self._due = now+EPOCH-1e-9
        seen, rays = self.visible() if now >= self.sky_from else (np.array([], int), None)
        noise, keep = self._random.normal(size=len(self._bias)), np.exp(-EPOCH/300)
        self._bias = keep*self._bias+np.sqrt(1-keep**2)*ATMOSPHERE*self._random.normal(size=len(self._bias))
        lost = np.ones(len(self._bias), bool)
        lost[seen] = False
        self._tracked = np.where(lost, 0, self._tracked+EPOCH)
        self._ambiguity[lost] = self._random.normal(0, FLOAT, lost.sum())
        self._age = 0. if now >= self.corrections_from else self._age+EPOCH
        solved, hdop = len(seen) >= 4, np.inf
        if solved:
            design = np.c_[rays[seen], np.ones(len(seen))]
            spread = np.linalg.pinv(design)
            hdop = float(np.sqrt((spread[:2]**2).sum()))
            solved = hdop < 10
        if not solved:
            self._good = 0.
            self.solution = dict(fix="none", satellites=len(seen))
            return
        aided = self._age < CORRECTION_LIFE
        self._good = self._good+EPOCH if aided and hdop < 2 and np.sum(self._tracked[seen] > EPOCH) >= 6 else 0.
        fix = "single" if not aided else "fixed" if self._good >= SETTLE else "float"
        error = {"single": self._bias+CODE*noise, "float": self._ambiguity+CARRIER*noise,
                 "fixed": CARRIER*noise}[fix][seen]
        sigma = {"single": np.hypot(ATMOSPHERE, CODE), "float": FLOAT, "fixed": CARRIER}[fix]
        east, north, up = self._scene.T @ (self.antenna()+(spread @ error)[:3])
        lat, lon, alt = self.origin
        self.solution = dict(
            fix=fix, satellites=len(seen), hdop=round(hdop, 2), accuracy_m=round(float(sigma*hdop), 3),
            latitude=lat+np.degrees(north/EARTH), longitude=lon+np.degrees(east/EARTH/np.cos(np.radians(lat))),
            altitude_m=alt+up)

    def read(self):
        """The last solution. Without a fix it holds only `fix` and the number of satellites."""
        return dict(self.solution)

    def to_scene(self, latitude, longitude, altitude):
        """Position in scene axes for a reading, as a map of the site would give it."""
        lat, lon, alt = self.origin
        return self._scene @ [np.radians(longitude-lon)*EARTH*np.cos(np.radians(lat)),
                              np.radians(latitude-lat)*EARTH, altitude-alt]
