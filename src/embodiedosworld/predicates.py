"""Private, read-only predicates for a synchronized MuJoCo state and BDDL goals."""
from functools import partial
from itertools import product
from pathlib import Path

import mujoco as mj
import numpy as np
from bddl.backend_abc import BDDLBackend
from bddl.condition_evaluation import compile_state, create_scope
from bddl.logic_base import AtomicFormula
from bddl.parsing import parse_domain, parse_predicates, parse_problem, scan_tokens

from .scenes.compose import _vessels, particle_counts

# parse_domain only looks inside the installed package. Use its public tokenizer
# and predicate parser for our separate, packaged domain, without changing bddl.
_DOMAIN = Path(__file__).with_name("domain_embodiedosworld.bddl")
_DECLARATIONS = next(section for section in scan_tokens(filename=_DOMAIN)[1:]
                     if section[0] == ":predicates")
_ARITY = {name: len(params) for name, params in parse_predicates(_DECLARATIONS[1:]).items()}
_STANDARD = {name: len(params) for name, params in parse_domain("omnigibson")[-1].items()}
# episode.v1 also has instantaneous probes outside the BDDL task vocabulary.
_LEGACY = {**_ARITY, "closed": 1, "grasped": 1, "released": 1, "spilled": 1,
           "volume_at_least": 2, "grasped_in_region": 2}
# Their last arguments are words and numbers of block.json, not objects of the task.
_LITERALS = {"state": 2}
_DOMAINS = {"embodiedosworld": _ARITY, "omnigibson": _STANDARD, "kitchen": _LEGACY}

# Scene bindings, not object-name parsing. Keep the two table and cup roles
# distinct, even if an episode explicitly overrides a binding.
_SCENE = {
    "agent.n.01_1": "agent", "floor.n.01_1": "floor",
    "cup.n.01_1": "cup", "cup.n.01_2": "cup2", "mug.n.04_1": "mug",
    "glass.n.02_1": "glass", "bowl.n.01_1": "bowl", "water.n.06_1": "water",
    "table.n.02_1": "table", "table.n.02_2": "patio_table", "block.n.01_1": "block0",
    "cabinet.n.01_1": "drawer_top", "door.n.01_1": "fridge_door",
    "electric_refrigerator.n.01_1": "fridge", "bottle.n.01_1": "bottle",
    "location.n.01_1": "indoors", "location.n.01_2": "delivery",
}
_SIGNS = np.array(list(product((-1, 1), repeat=3)))


class Predicates:
    """Reuse across steps of one simulation, after forward kinematics and contacts."""

    def __init__(self, sim):
        self.model, self.data = sim.model, sim.data
        self.fingers = sim.robot.gripper
        self.base = getattr(sim.robot, "base", None)
        self.liquid = getattr(sim, "liquid", None)
        self.blocks = sim.blocks.parts if hasattr(sim, "blocks") else {}
        self._geom_masks = {}
        self.drops = sum(self.model.body(i).name.startswith("drop")
                         for i in range(self.model.nbody))

    def _geoms(self, name):
        # The tabletop is a named world geom. The floor shares its body.
        i = mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_BODY, name)
        if i < 0:
            return (self.model.geom(name).id,)
        start = self.model.body_geomadr[i]
        return range(start, start + self.model.body_geomnum[i])

    def _geom_mask(self, name):
        if name not in self._geom_masks:
            # Flex contacts use geom = -1. The last entry is always false.
            mask = np.zeros(self.model.ngeom + 1, dtype=bool)
            mask[list(self._geoms(name))] = True
            self._geom_masks[name] = mask
        return self._geom_masks[name]

    def _touching(self, a, b, *, upward=False):
        ga, gb = self._geom_mask(a), self._geom_mask(b)
        contact = self.data.contact
        i, j = contact.geom.T
        ab = ga[i] & gb[j]
        ba = gb[i] & ga[j]
        if upward:
            # Contact frames point from the first geom toward the second.
            ab &= contact.frame[:, 2] <= -.8
            ba &= contact.frame[:, 2] >= .8
        return bool(np.any((ab | ba) & (contact.efc_address >= 0) & (contact.dist <= .001)))

    def _velocity(self, name):
        body = self.model.geom_bodyid[self._geoms(name)[0]]
        speed = np.empty(6)
        mj.mj_objectVelocity(self.model, self.data, mj.mjtObj.mjOBJ_BODY, body, speed, 0)
        return speed

    def _ontop(self, a, b):
        if a == "agent" and b == "floor":
            # BEHAVIOR's placement anchor. Arms are world-mounted and TIAGo
            # has a planar base. Neither uses a free body resting on contacts.
            base, floor = self.model.body(self.base), self.model.geom(b)
            z = self.data.body(self.base).xpos[2]
            return (floor.type[0] == mj.mjtGeom.mjGEOM_PLANE
                    and z >= self.data.geom(b).xpos[2] - .001
                    and abs(z - base.pos[2]) <= .001)
        if not self._touching(a, b, upward=True):
            return False
        if mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_BODY, b) < 0 and b != "floor":
            # A tabletop that is a geom of the world. Furniture has a body.
            table = self.data.geom(b)
            center = self.data.body(a).xipos
            local = (center - table.xpos) @ table.xmat.reshape(3, 3)
            if np.any(np.abs(local[:2]) > self.model.geom_size[table.id, :2]):
                return False
        delta = self._velocity(a) - self._velocity(b)
        return np.linalg.norm(delta[3:]) <= .03 and np.linalg.norm(delta[:3]) <= .3

    def _corners(self, name):
        ids = list(self._geoms(name))
        if not ids:
            raise ValueError(f"{name} has no rigid geometry")
        bounds = self.model.geom_aabb[ids]
        local = bounds[:, None, :3] + _SIGNS * bounds[:, None, 3:]
        rotation = self.data.geom_xmat[ids].reshape(-1, 3, 3)
        return (local @ rotation.transpose(0, 2, 1) +
                self.data.geom_xpos[ids, None, :]).reshape(-1, 3)

    def _in(self, item, container):
        """Resting in an open vessel. The body may extend above the rim."""
        if not self._ontop(item, container):
            return False
        m, d = self.model, self.data
        site = mj.mj_name2id(m, mj.mjtObj.mjOBJ_SITE, container + "_inside")
        if site >= 0 and m.site_type[site] == mj.mjtGeom.mjGEOM_CYLINDER:
            radius = m.site_size[site, 0]
        elif container in _vessels:
            radius = _vessels[container][0]
        else:
            return False

        # Both vessel builders use a cylindrical floor and 16 wall sectors.
        cylinder, box = mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_BOX
        floor = next(g for g in self._geoms(container) if m.geom_type[g] == cylinder)
        body = d.body(container)
        axes = body.xmat.reshape(3, 3)
        angles = np.arange(16) * np.pi / 8
        normals = axes[:, :2] @ np.stack([np.cos(angles), np.sin(angles)])
        for c in d.contact:
            if c.efc_address < 0 or c.dist > .001 or floor not in c.geom:
                continue
            first = c.geom[0] == floor
            g = c.geom[1] if first else c.geom[0]
            normal = c.frame[:3] if first else -c.frame[:3]
            if g not in self._geoms(item) or normal @ axes[:, 2] < .8:
                continue
            # Project the supporting geom's bottom face onto each opening normal.
            rotation = d.geom_xmat[g].reshape(3, 3)
            local = rotation[:, :2].T @ normals
            size = m.geom_size[g]
            if m.geom_type[g] == cylinder:
                half_height = size[1]
                extent = size[0] * np.linalg.norm(local, axis=0)
            elif m.geom_type[g] == box:
                half_height = size[2]
                extent = size[:2] @ np.abs(local)
            else:
                continue
            bottom = d.geom_xpos[g] - half_height * rotation[:, 2]
            return np.all((bottom - body.xpos) @ normals + extent <= radius + .001)
        return False

    def _inside(self, item, container):
        points = self._corners(item)
        site_id = mj.mj_name2id(self.model, mj.mjtObj.mjOBJ_SITE, container + "_inside")
        if container in _vessels and site_id < 0:
            radius, height = _vessels[container]
            body = self.data.body(container)
            local = (points - body.xpos) @ body.xmat.reshape(3, 3)
            angles = np.arange(16) * np.pi / 8
            normals = np.stack([np.cos(angles), np.sin(angles)])
            return (np.all(local[:, :2] @ normals <= radius + .001)
                    and np.all(local[:, 2] >= .005) and np.all(local[:, 2] <= height + .001))
        site = self.data.site(container + "_inside")
        local = (points - site.xpos) @ site.xmat.reshape(3, 3)
        if self.model.site_type[site.id] == mj.mjtGeom.mjGEOM_CYLINDER:
            radius, half_height = self.model.site_size[site.id, :2]
            return (np.all(np.linalg.norm(local[:, :2], axis=1) <= radius + .001)
                    and np.all(np.abs(local[:, 2]) <= half_height + .001))
        return np.all(np.abs(local) <= self.model.site_size[site.id] + .001)

    def _opening(self, name):
        joint = self.model.joint(name)
        low, high = joint.range
        if not joint.limited[0] or high <= low:
            raise ValueError(f"{name} needs a bounded opening joint")
        return (self.data.joint(name).qpos[0] - low) / (high - low)

    def volume_ml(self, container):
        """Instantaneous PBF water volume, including the 'flight' and 'spilled' bins."""
        if self.liquid is None:
            raise ValueError("Volume measurement requires liquid")
        return self.liquid.volumes()[container]

    def test(self, predicate, *args):
        """Evaluate a single grounded atom. Missing entities and unknown atoms fail loudly."""
        if predicate == "grasped" and len(args) == 2:
            if args[0] != "agent":
                raise ValueError("Expected the scene agent as the first grasped argument")
            args = args[1:]
        if predicate == "close":
            predicate = "closed"
        if predicate not in _LEGACY or predicate == "inroom":
            raise ValueError(f"Unsupported predicate {predicate}")
        if predicate == "filled" and len(args) == 1:
            args = (*args, "water")
        if len(args) != _LEGACY[predicate]:
            raise ValueError(f"{predicate} expects {_LEGACY[predicate]} arguments")
        return bool(getattr(self, f"_is_{predicate}")(*args))

    # One method per predicate of a task file, named after it.

    def _is_state(self, block, key, wanted):
        state = self.blocks[block].state
        if key not in state:
            raise ValueError(f"{block} has no property '{key}'. Use {', '.join(state) or 'none'}")
        value = state[key]
        return str(wanted).lower() in [str(v).lower() for v in (value if isinstance(value, list) else [value])]

    def _is_touching(self, a, b):
        # For manipulation the agent's contact surface is its two fingers.
        if "agent" in (a, b):
            item = b if a == "agent" else a
            return any(self._touching(item, finger) for finger in self.fingers)
        return self._touching(a, b)

    def _is_grasped(self, item):
        return bool(self.fingers) and all(self._touching(item, finger) for finger in self.fingers)

    def _is_released(self, item):
        return not self._is_touching("agent", item)

    def _is_in_region(self, a, region):
        # Regions track a body's origin (e.g. the mobile base), unlike
        # containment, which requires every corner to fit inside a vessel.
        site = self.data.site(region)
        if self.model.site_type[site.id] != mj.mjtGeom.mjGEOM_BOX:
            raise ValueError("Expected a box site for a region")
        body = self.data.body(self.base if a == "agent" else a)
        local = (body.xpos - site.xpos) @ site.xmat.reshape(3, 3)
        return np.all(np.abs(local) <= self.model.site_size[site.id])

    def _is_grasped_in_region(self, item, region):
        return self._is_in_region(item, region) and self._is_grasped(item)

    def _is_upright(self, item):
        return self.data.body(item).xmat[8] >= np.cos(np.deg2rad(15))

    def _is_nextto(self, a, b):
        delta = self.data.body(a).xpos - self.data.body(b).xpos
        return a != b and np.linalg.norm(delta[:2]) <= .15 and abs(delta[2]) <= .05

    def _is_open(self, part):
        return self._opening(part) >= .8

    def _is_closed(self, part):
        return self._opening(part) <= .05

    def _is_lifted(self, item, support):
        return self._corners(item)[:, 2].min() >= self._corners(support)[:, 2].max() + .06

    def _is_ontop(self, a, b):
        return self._ontop(a, b)

    def _is_in(self, a, b):
        return self._in(a, b)

    def _is_inside(self, a, b):
        return self._inside(a, b)

    def _is_volume_at_least(self, vessel, ml):
        if not 0 <= float(ml) < np.inf:
            raise ValueError("Expected a nonnegative finite volume in mL")
        return self.volume_ml(vessel) >= float(ml)

    def _is_spilled(self, liquid):
        if liquid != "water":
            raise ValueError(f"Unknown liquid {liquid}")
        return self.volume_ml("spilled") > 0

    def _is_filled(self, vessel, liquid):
        if liquid != "water":
            raise ValueError(f"Unknown particle group {liquid}")
        return self._holds(vessel, 4)

    def _is_no_spill(self, vessel):
        return self._holds(vessel, 5)

    def _holds(self, vessel, fifths):
        """Whether so many fifths of all the liquid are in the vessel."""
        if self.liquid is not None:
            counts = self.liquid.counts()
            if vessel in ("flight", "spilled"):
                raise ValueError(f"{vessel} is not a container")
            return counts[vessel]*5 >= sum(counts.values())*fifths
        return self.drops > 0 and particle_counts(self.data)[vessel]*5 >= self.drops*fifths


class _Atom(AtomicFormula):
    """BDDL maps quantified variables to instance names before scene binding."""

    def __init__(self, name, scope, backend, body, object_map, generate_ground_options):
        super().__init__(scope, backend, body, object_map)
        if len(body) != backend.arity[name]:
            raise ValueError(f"{name} expects {backend.arity[name]} arguments")
        self.name = name
        try:
            named = len(body)-_LITERALS.get(name, 0)
            self.args = (*(backend.bindings[scope[x.lstrip("?")]] for x in body[:named]), *body[named:])
        except KeyError as exc:
            raise ValueError(f"Undeclared BDDL object {exc}") from exc

    def evaluate(self):
        return self.backend.reader.test(self.name, *self.args)


def _label(expression, *, aliases):
    """Keep episode.v1 result keys stable, independent of physical rebinding."""
    if isinstance(expression, str):
        return _SCENE.get(expression.removeprefix("?"), expression) if aliases else expression
    parts = [_label(part, aliases=aliases) for part in expression]
    if not aliases:
        return "(" + " ".join(parts) + ")"
    match parts:
        case ["grasped", "agent", item]:
            return f"(grasped {item})"
        case ["in_region", "agent", region]:
            return f"(in_region base_link {region})"
        case ["close", fixture]:
            return f"(closed {fixture})"
    match expression:
        case ["not", ["touching", agent, item]] if _label(agent, aliases=True) == "agent":
            return f"(released {_label(item, aliases=True)})"
    return "(" + " ".join(parts) + ")"


class Task(BDDLBackend):
    """Compiled for serial evaluation by one private episode checker."""

    def __init__(self, name, objects, initial, goals, bindings, domain):
        self.arity = _DOMAINS[domain]
        self.name = name
        scope = create_scope(objects)
        if len(scope) != sum(map(len, objects.values())):
            raise ValueError("Each BDDL instance must be declared exactly once")
        if not scope or not goals:
            raise ValueError("Tasks need declared objects and a nonempty goal")
        self.bindings = {key: _SCENE.get(key, key) for key in scope}
        aliases = {value: key for key, value in self.bindings.items()}
        overrides = {}
        for key, value in bindings.items():
            instance = key if key in scope else aliases.get(key)
            if instance is None or instance in overrides:
                raise ValueError(f"Unknown binding or duplicate override: {key}")
            overrides[instance] = value
        self.bindings.update(overrides)
        # As in bddl.activity.get_initial_conditions, room assignments are
        # scene-sampling metadata. Room names are literals, not object instances.
        self.rooms = {}
        for atom in initial:
            if atom[0] == "inroom":
                if len(atom) != 3 or atom[1] not in scope or atom[1] in self.rooms:
                    raise ValueError(f"Invalid room assignment {atom}")
                self.rooms[atom[1]] = atom[2]
        scope = {key: key for key in scope}
        compile_terms = partial(compile_state, backend=self, scope=scope,
                                object_map=objects, generate_ground_options=False)
        self.initial = compile_terms([atom for atom in initial if atom[0] != "inroom"])
        self.goals = compile_terms(goals)
        # Only the migrated problems need episode.v1 display aliases. Keep
        # external OmniGibson formulas and legacy kitchen labels verbatim.
        self._labels = {term: _label(term.body, aliases=domain == "embodiedosworld")
                        for term in self.initial + self.goals}

    def get_predicate_class(self, predicate_name):
        if predicate_name not in self.arity or predicate_name not in _LEGACY or predicate_name == "inroom":
            raise ValueError(f"Unsupported predicate {predicate_name}")
        return partial(_Atom, predicate_name)

    def checks(self, state, *, initial=False):
        """Return each top-level conjunct's result. Initial conditions never set state."""
        self.reader = state if isinstance(state, Predicates) else Predicates(state)
        terms = self.initial if initial else self.goals
        return {self._labels[term]: bool(term.evaluate()) for term in terms}

    def __call__(self, state):
        return all(self.checks(state).values())


def load_task(path, bindings=None):
    """Parse the declared BDDL domain and bind instances to the MuJoCo scene."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    # parse_problem otherwise silently discards additional expressions after :goal.
    sections = scan_tokens(string=text)[1:]
    keys = [s[0] for s in sections]
    if sorted(keys) != sorted(["problem", ":domain", ":objects", ":init", ":goal"]):
        raise ValueError("Expected problem, :domain, :objects, :init and :goal once each")
    if len(sections[keys.index(":goal")]) != 2:
        raise ValueError("Use a single :goal expression, e.g. (and ...)")
    domain = sections[keys.index(":domain")][1]
    if domain not in _DOMAINS:
        raise ValueError(f"Unsupported BDDL domain {domain}")
    parsed = parse_problem(path.stem, 0, domain, predefined_problem=text)
    return Task(*parsed, bindings or {}, domain)
