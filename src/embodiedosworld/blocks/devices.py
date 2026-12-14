"""The parts of a block that the simulation moves or reads: buttons, lamps, screens, motors, belts and sensors."""
import mujoco as mj
import numpy as np


class _Device:
    """Something that the behavior can read or set. The addresses are known once the model is compiled."""

    def bind(self, model, data):
        self.data = data
        joint = model.joint(self.name)
        self.q, self.v = joint.qposadr[0], joint.dofadr[0]

    def update(self):
        pass


class Button(_Device):
    """A spring-loaded cap that a finger has to push in."""
    travel = .005

    def __init__(self, name, light):
        self.name, self.light, self.down, self.pressed = name, light, False, False

    def update(self):
        depth, before = self.data.qpos[self.q], self.down
        # Two thresholds, so that a trembling finger counts once.
        self.down = depth > (.0015 if before else .003)
        self.pressed = self.down and not before


class Joint(_Device):
    """A drawer, door or lid that a hand moves. While `locked`, a closed one stays shut."""

    def __init__(self, name, limit):
        self.name, self.limit, self.locked = name, limit, False

    def bind(self, model, data):
        super().bind(model, data)
        self._range = model.joint(self.name).range

    @property
    def position(self):
        return self.data.qpos[self.q]

    def update(self):
        self._range[1] = 1e-3 if self.locked else self.limit


class Switch(_Device):
    """A part that is either in sight or hidden. It moves, so every renderer and recording shows it."""

    def __init__(self, name, travel):
        self.name, self.travel, self.on = name, travel, False

    def update(self):
        self.data.qpos[self.q] = self.travel if self.on else 0.
        self.data.qvel[self.v] = 0.


class Display:
    def __init__(self, switches):
        self._switches = switches

    def show(self, value):
        for key, switch in self._switches.items():
            switch.on = key == str(value)


class Motor(_Device):
    """Follows `target` with limited speed, acceleration and force."""

    def __init__(self, name, speed, acceleration, start):
        self.name, self.speed, self.acceleration = name, speed, acceleration
        self.target = self._at = start
        self._rate = 0.

    def bind(self, model, data):
        super().bind(model, data)
        self._ctrl = model.actuator(self.name).id
        data.qpos[self.q] = data.ctrl[self._ctrl] = self._at
        self._dt = model.opt.timestep

    @property
    def position(self):
        return self.data.qpos[self.q]

    @property
    def arrived(self):
        return self._at == self.target and abs(self.position-self.target) < .004

    @property
    def braking(self):
        """Distance needed to stop from the present speed, plus a small margin."""
        return self._rate**2/(2*self.acceleration)+.02

    @property
    def blocked(self):
        """Something keeps the part from following. The motor only pushes with its set force."""
        return abs(self.position-self._at) > .02

    def update(self):
        gap = self.target-self._at
        fastest = min(self.speed, np.sqrt(2*self.acceleration*abs(gap)))
        rate = np.sign(gap)*fastest
        change = self.acceleration*self._dt
        self._rate = np.clip(rate, self._rate-change, self._rate+change)
        step = self._rate*self._dt
        if abs(gap) <= max(abs(step), 1e-5):
            self._at, self._rate = self.target, 0.
        else:
            self._at += step
        self.data.ctrl[self._ctrl] = self._at

    def stop(self):
        """Give up on the target and stay where the part is now."""
        self._at = self.target = float(self.position)
        self._rate = 0.


class Belt(_Device):
    """A surface that keeps moving by `speed` and repeats every `pitch` meters, such as steps or a belt."""

    def __init__(self, name, pitch, speed):
        self.name, self.pitch, self.speed = name, pitch, speed
        self._at = 0.

    def bind(self, model, data):
        super().bind(model, data)
        self._dt = model.opt.timestep

    def update(self):
        self._at = (self._at+self.speed*self._dt) % self.pitch
        self.data.qpos[self.q], self.data.qvel[self.v] = self._at, self.speed


class Sensor:
    """Tells whether a robot or a loose object is inside a box."""

    def __init__(self, name):
        self.name = name

    def bind(self, model, data):
        self._site = data.site(self.name)
        self._half = model.site(self.name).size
        free = [model.jnt_bodyid[j] for j in range(model.njnt)
                if model.jnt_type[j] == mj.mjtJoint.mjJNT_FREE or model.joint(j).name == "base_x"]
        self._bodies, self._data = np.array(free, int), data

    def update(self):
        pass

    @property
    def occupied(self):
        local = (self._data.xpos[self._bodies]-self._site.xpos) @ self._site.xmat.reshape(3, 3)
        return bool((abs(local) < self._half).all(axis=1).any())
