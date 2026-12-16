"""Scene illumination control shared by physics preview and renderers."""
from copy import deepcopy
from datetime import date, timedelta
import hashlib
from weakref import WeakKeyDictionary, ref

import mujoco as mj
import numpy as np

_CONTROLLERS = WeakKeyDictionary()


def get(model):
    """Return the lighting controller registered for a compiled model."""
    return _CONTROLLERS.get(model)


def lamp_name(record, index=0):
    return record.get("geom") or f"{record['body']}:lamp:{index}"


class LightState:
    """Change illumination with ``sim.light.set(time='18:00', lamps=True)``.

    An absent configuration preserves historical lighting until the first set.
    Time is local solar time. Updates affect subsequent captures, not physics.
    """

    def __init__(self, sim, config=None, gnss=None):
        self._model, self._data = ref(sim.model), ref(sim.data)
        self.gnss = deepcopy(gnss)
        self._state, self.environment, self.revision = None, None, 0
        self.environment_revision = 0
        self._ticks = self._anchor_tick = 0
        self._dt = float(sim.model.opt.timestep)
        self._lamps = self._emissions = None
        self._thresholds = {}
        self.classic_level = 1.
        model = sim.model
        self._diffuse = model.light_diffuse.copy()
        self._specular = model.light_specular.copy()
        self._ambient = model.light_ambient.copy()
        self._headlight = {name: getattr(model.vis.headlight, name).copy()
                           for name in ("ambient", "diffuse", "specular")}
        _CONTROLLERS[model] = self
        if config is not None:
            self.set(**config)

    @property
    def state(self):
        if self._state is None:
            return None
        self.sync()
        state = deepcopy(self._state)
        elevation = self.environment["elevation"]
        state.update(sun_height=elevation,
                     phase="day" if elevation >= 6 else "twilight" if elevation >= -6 else "night",
                     lamps_on=self._on_lamps())
        return state

    def set(self, **changes):
        """Validate and apply a partial update; return the new settings."""
        from ..rendering.daylight import validate_light
        self.sync()
        state = validate_light({**(self._state or {}), **changes})
        if state == self._state:
            return self.state
        if self._lamps is None:
            from ..rendering.lighting import lamp_records
            self._lamps = lamp_records(self._model())
            self._emissions = emission_records(self._model())
            names = [lamp_name(r, i) for i, r in enumerate(self._lamps) if not r.get("joint")]
            names += [r["geom"] for r in self._emissions]
            self._thresholds = {name: 5 + int.from_bytes(hashlib.sha256(name.encode()).digest()[:4], "big") / (2**32 - 1) * 2 for name in names}
        self._anchor_tick = self._ticks
        self._anchor_date = date.fromisoformat(state["date"])
        self._anchor_seconds = state["time"] * 3600
        self._apply(state, force=True)
        return self.state

    def tick(self):
        """Advance one physics tick; never use wall-clock time."""
        self._ticks += 1
        if self._ticks % 20 == 0:
            self.sync()

    def sync(self):
        if self._state is None or not self._state["speed"]:
            return
        seconds = self._anchor_seconds + (self._ticks - self._anchor_tick) * self._dt * self._state["speed"]
        days, seconds = divmod(seconds, 86400.)
        state = dict(self._state, time=seconds / 3600,
                     date=(self._anchor_date + timedelta(days=int(days))).isoformat())
        if state != self._state:
            self._apply(state)

    def _on_lamps(self):
        data, model = self._data(), self._model()
        names = []
        for i, record in enumerate(self._lamps):
            name, joint = lamp_name(record, i), record.get("joint")
            on = bool(data.qpos[model.joint(joint).qposadr[0]] > 0) if joint else self.environment["lamp_overrides"][name]
            if on:
                names.append(name)
        names.extend(r["geom"] for r in self._emissions
                     if max(r["color"]) > 0 and self.environment["lamp_overrides"][r["geom"]])
        return names

    def _apply(self, state, force=False):
        from ..rendering.daylight import environment
        lighting = environment(state, self.gnss, cached=self.environment)
        # Stable names spread automatic switching over two degrees of twilight.
        lighting["lamp_overrides"] = {
            name: state.get("lamps", lighting["elevation"] < threshold)
            for name, threshold in self._thresholds.items()}
        if force or self.environment is None or lighting["cache_step"] != self.environment["cache_step"]:
            self.environment_revision += 1
        model = self._model()
        if model is not None:
            directional = model.light_type == mj.mjtLightType.mjLIGHT_DIRECTIONAL
            # Classic has no exposure control, so its light follows the eye, not the lux.
            strength = self.classic_level = float(np.interp(np.log10(max(lighting["illuminance"], 1e-3)), [1., 4.], [.3, 1.]))
            model.light_dir[directional] = lighting["sun"] if lighting["elevation"] > 0 else [0., 0., -1.]
            model.light_diffuse[:] = self._diffuse * strength
            model.light_specular[:] = self._specular * strength
            model.light_ambient[:] = self._ambient * strength
            for name, original in self._headlight.items():
                getattr(model.vis.headlight, name)[:] = original * strength
            data = self._data()
            if force and data is not None:
                mj.mj_forward(model, data)
        self._state, self.environment = state, lighting
        self.revision += 1


def emission_records(model):
    """Emission-only surfaces; independent of the physical light inventory."""
    import json
    import mujoco as mj
    records = []
    for i in range(model.ntext):
        if (mj.mj_id2name(model, mj.mjtObj.mjOBJ_TEXT, i) or '').startswith('eow:emission:'):
            start, size = model.text_adr[i], model.text_size[i]
            records.append(json.loads(bytes(model.text_data[start:start+size]).rstrip(b'\0')))
    return records
