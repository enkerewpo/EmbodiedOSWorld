"""Private episode validation, event ledger and tick-resolution evaluation."""
import json
from pathlib import Path

import numpy as np

from .. import SCENES
from ..scenes import files
from ..sensors import LIDARS
from .faults import FAULTS
from ..predicates import Predicates, load_task
from ..robots import ROBOTS
from ..scenes.compose import _liquid_options


def _scene_file(scene, directory=""):
    """Put the contents of a scene file into the episode, so that a recording is complete."""
    if isinstance(scene, str) and scene.endswith(".json"):
        return files.read(Path(directory)/scene)
    return scene


def _arrange(scene, changes):
    """Move or change blocks by name. A name that the scene does not have adds a block."""
    blocks = [b | changes[b["name"]] if b.get("name") in changes else b for b in scene["blocks"]]
    known = {b.get("name") for b in blocks}
    return dict(scene, blocks=blocks + [dict(c, name=n) for n, c in changes.items() if n not in known])


def load_episode(path, *, modeled=False, scene=None, layout=1):
    """Apply worker overrides before recording the effective episode. `layouts` lists variants of the scene."""
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if "scene" in cfg:
        cfg["scene"] = _scene_file(cfg["scene"], Path(path).parent)
    layouts = cfg.pop("layouts", [{}])
    if not 1 <= layout <= len(layouts):
        raise ValueError(f"{path} has layouts 1 to {len(layouts)}")
    if len(layouts) > 1:
        cfg["layout"] = layout
    if layouts[layout-1]:
        cfg["scene"] = _arrange(cfg["scene"], layouts[layout-1])
    cfg = validate_episode(cfg)
    if modeled:
        if scene is not None:
            raise ValueError("Choose either a scene or a modeled kitchen")
        return modeled_episode(cfg)
    if scene is not None:
        if cfg.get("kitchen", True) is not True and not cfg.get("legacy_objects"):
            raise ValueError("This episode requires kitchen-specific objects")
        cfg.pop("kitchen", None)
        cfg.pop("legacy_objects", None)
        cfg["scene"] = _scene_file(scene)
        return validate_episode(cfg)
    return cfg


def modeled_episode(cfg):
    """Change the fixtures while retaining the original task objects and rules."""
    if cfg.get("kitchen", True) is True:
        cfg = dict(cfg, legacy_objects=True)
    return validate_episode(dict(cfg, kitchen="modeled"))


def scene_options(cfg):
    options = dict(particles=cfg.get("particles", 0), liquid=cfg.get("liquid"))
    if "scene" in cfg:
        return dict(options, scene=cfg["scene"])
    return dict(options, kitchen=cfg.get("kitchen", True),
                legacy_objects=cfg.get("legacy_objects", False))


def validate_episode(cfg):
    """Validate an episode and order its events in place."""
    _check_place(cfg)
    if cfg["schema"] != "episode.v1" or cfg["physics_hz"] != 1000:
        raise ValueError("Expected episode.v1 and the 1 ms controller")
    if cfg.get("lidar", "16-ring") not in LIDARS:
        raise ValueError(f"lidar is one of {', '.join(LIDARS)}")
    for key in ("end_tick", "decision_ticks", "camera_ticks", "video_ticks",
                "trace_ticks", "settle_ticks", "task_ack_limit_ticks", "pose_ticks"):
        value = cfg.get(key, 1) if key == "pose_ticks" else cfg[key]
        if type(value) is not int or value <= 0:
            raise ValueError(key)
    ids, goals = _check_events(cfg)
    _check_rules(cfg["checks"], ids, goals)
    return cfg


def _check_place(cfg):
    """The scene or the kitchen, and what stands in it."""
    own = isinstance(cfg.get("scene"), dict)
    if "scene" in cfg:
        if own:
            cfg["scene"] = files.read(cfg["scene"])
        elif cfg["scene"] not in SCENES:
            raise ValueError(f"Unknown scene: {cfg['scene']}")
        if "kitchen" in cfg or "legacy_objects" in cfg:
            raise ValueError("Choose either a scene or kitchen options")
        # Allow an existing kitchen task to keep its start label in a new room.
        if not own and cfg["instance"].startswith("kitchen-01/"):
            cfg["instance"] = f"{cfg['scene']}-01/" + cfg["instance"].split("/", 1)[1]
    if not own and not cfg["instance"].startswith(
            f"{cfg.get('scene', 'kitchen')}-01/"):
        raise ValueError("Unknown scene instance")
    if cfg.get("kitchen", True) not in (True, "real", "modeled"):
        raise ValueError("Expected kitchen=true, 'real' or 'modeled'")
    _liquid_options(cfg.get("liquid"), cfg.get("particles"))
    legacy = cfg.get("legacy_objects", False)
    if type(legacy) is not bool or (legacy and cfg.get("kitchen") != "modeled"):
        raise ValueError("legacy_objects is a boolean override for the modeled kitchen")
    if cfg.get("kitchen") in ("real", "modeled") and not legacy and cfg.get("particles"):
        raise ValueError("Use liquid in the real kitchen")


def _check_events(cfg):
    """Order the events. Returns their IDs and the goals that they set, as task@revision."""
    revisions, ids, goals = {}, set(), set()
    for e in cfg["events"]:
        if type(e["tick"]) is not int or type(e["seq"]) is not int:
            raise ValueError("Invalid event ID or boundary")
    cfg["events"].sort(key=lambda e: (e["tick"], e["seq"]))
    for e in cfg["events"]:
        if e["seq"] in ids or e["seq"] <= 0 or not 0 <= e["tick"] < cfg["end_tick"]:
            raise ValueError("Duplicate ID or invalid event boundary")
        ids.add(e["seq"])
        if "on" in e and (e["on"] not in ROBOTS[cfg["robot"]].devices or type(e["after_ticks"]) is not int
                          or e["after_ticks"] < 0):
            raise ValueError(f"Event {e['seq']} waits for a device that the robot lacks, or for no time")
        if e["op"] == "light":
            from ..rendering.daylight import validate_light
            validate_light(e.get("light"))
            continue
        if e["op"] == "fault":
            _check_fault(e, cfg)
            continue
        task, old = e["task"], revisions.get(e["task"])
        if e["op"] == "add":
            valid = task not in revisions and e["rev"] == 1
        else:
            valid = (e["op"] in ("replace", "cancel") and old is not None
                     and old == e["expected_rev"] and e["rev"] == old + 1)
        if not valid:
            raise ValueError(f"Invalid transition for {task}")
        revisions[task] = None if e["op"] == "cancel" else e["rev"]
        if e["op"] != "cancel":
            goals.add(f"{task}@{e['rev']}")
    return ids, goals


def due(waiting, tick, begun):
    """Take out the events that start now.

    An event with `on` waits until that device has been in use for `after_ticks`, and for every order before it.
    """
    now, held = [], False
    for e in waiting[:]:
        order = e["op"] not in ("fault", "light")
        start = begun.get(e["on"], tick+1)+e["after_ticks"] if "on" in e else e["tick"]
        if tick < start or (order and held):
            held |= order
            continue
        waiting.remove(e)
        if "until_tick" in e:
            e = dict(e, until_tick=e["until_tick"]+tick-e["tick"])
        now.append(dict(e, tick=tick))
    return now


def _check_fault(e, cfg):
    if type(e["until_tick"]) is not int or not e["tick"] < e["until_tick"] <= cfg["end_tick"]:
        raise ValueError("Invalid fault interval")
    fault = FAULTS.get(e["mode"])
    scene = cfg.get("scene")
    if (fault is None or e["device"] not in fault.devices or not fault.valid(e)
            or (e["device"] in ("base", "odometry") and not ROBOTS[cfg["robot"]].mobile)
            or (e["device"] == "head" and "head" not in ROBOTS[cfg["robot"]].devices)
            or (e["device"] in ("arm", "gripper") and e["device"] not in ROBOTS[cfg["robot"]].devices)
            or (e["device"] == "gnss" and not (isinstance(scene, dict) and "gnss" in scene))):
        raise ValueError("Unsupported fault")


def _check_unused(rule):
    if {"previous", "outcome", "tick"} & rule.keys():
        raise ValueError("Unexpected runtime rule state in check")


def _check_rules(rules, ids, goals):
    """Every goal needs one rule that judges it. The other rules refer to an event."""
    for c in rules:
        _check_unused(c)
        if "maintain" in c and (type(c["maintain"]) is not bool or "require" not in c
                                or "always" in c or "final" in c):
            raise ValueError("maintain must be a boolean on a require rule")
        if "final" in c:
            hold = c.get("hold_ticks", 1)
            if c["for"] not in goals or type(hold) is not int or hold < 1:
                raise ValueError("Invalid or duplicate goal")
            goals.remove(c["for"])
        elif "always" not in c:
            if c["from_seq"] not in ids or ("require" in c) == ("forbid" in c):
                raise ValueError("Invalid obligation")
            if "require" in c and (type(c["within_ticks"]) is not int or c["within_ticks"] < 0):
                raise ValueError("Invalid cleanup window")
    if goals:
        raise ValueError(f"Missing goals for {sorted(goals)}")


class LiftHistory:
    """Diagnostics only. Preserve the original BDDL verdict and hold deadline."""

    def __init__(self, sim):
        self.first_grasp = self.last_grasp = self.first_collision = None
        self.max_hold = 0
        model = sim.model
        bodies = model.geom_bodyid
        base = model.body(sim.robot.base).id
        arm = (model.body_rootid[bodies] == base) & (bodies != base)
        environment = (model.body_rootid[bodies] != base) & (bodies != model.body("cup").id)
        self.arm, self.environment = arm, environment

    def sample(self, tick, event, state):
        if event["predicates"]["(grasped cup)"]:
            if self.first_grasp is None:
                self.first_grasp = tick
            self.last_grasp = tick
        self.max_hold = max(self.max_hold, event["held"])
        if self.first_collision is None:
            contact = state.data.contact
            a, b = contact.geom.T
            forbidden = (self.arm[a] & self.environment[b]) | (self.environment[a] & self.arm[b])
            hit = forbidden & (contact.efc_address >= 0) & (contact.dist <= .001)
            if hit.any():
                pair = contact.geom[hit.argmax()]
                self.first_collision = dict(tick=tick, geoms=pair.tolist(),
                                            bodies=[state.model.body(state.model.geom_bodyid[g]).name
                                                    for g in pair])

    def report(self, success, grasped):
        category = None
        if not success:
            if self.first_collision is not None:
                category = "collision"
            elif self.first_grasp is None:
                category = "never grasped"
            elif not grasped:
                category = "dropped"
            else:
                category = "missed hold"
        return dict(failure_category=category, lift_history=dict(
            first_grasp_tick=self.first_grasp, last_grasp_tick=self.last_grasp,
            first_collision=self.first_collision, max_hold=self.max_hold))


class DeliveryHistory:
    """Latch the first full release after pickup, even if a drop later settles."""

    def __init__(self, sim):
        self.tcp = sim.robot.tcp
        self.picked = False
        self.release = None
        self.clear_tick = None
        self.disturbed = False

    def sample(self, tick, state):
        item, table = "block0", "patio_table"
        if not self.picked:
            self.picked = state.test("grasped", item)
            return False
        if not state.test("released", item):
            if self.release is not None:
                self.disturbed = True
            return False
        if self.release is None:
            surface = state.data.geom(table)
            half = state.model.geom_size[surface.id]
            corners = state._corners(item) - surface.xpos
            gap = float(corners[:, 2].min() - half[2])
            over = bool((np.abs(corners[:, :2]) <= half[:2]).all())
            self.release = dict(tick=tick, gap_m=gap, over_table=over,
                                upright=state.test("upright", item))
        if self.clear_tick is None:
            offset = state.data.site(self.tcp).xpos - state.data.body(item).xpos
            if offset[2] >= .07 and np.linalg.norm(offset[:2]) < .04:
                self.clear_tick = tick
        return (self.release["over_table"] and -.002 <= self.release["gap_m"] <= .03
                and self.release["upright"] and self.clear_tick is not None and not self.disturbed)


class Checker:
    def __init__(self, sim, cfg, directory):
        self.state = Predicates(sim)
        self.delivery = (DeliveryHistory(sim) if cfg.get("instance") == "connected-01/deliver_block"
                         else None)
        self.lift = (LiftHistory(sim) if cfg.get("instance", "").endswith("/lift_cup")
                     and cfg["robot"] == "panda" else None)
        self.cfg = cfg
        self.goals, self.rules = {}, []
        self.outcomes, self.active, self.violations = {}, {}, []
        for c in cfg["checks"]:
            _check_unused(c)
            if "final" in c:
                goal = load_task(Path(directory)/c["final"], c.get("bindings"))
                if not all(goal.checks(self.state, initial=True).values()) or goal(self.state):
                    raise ValueError(f"Invalid starting conditions for {c['for']}")
                self.goals[c["for"]] = goal, c.get("hold_ticks", 1)
            else:
                self.rules.append(c.copy())

    def event(self, e):
        task, op = e.get("task"), e["op"]
        public = op != "light" and (op != "fault" or e.get("visibility") != "sensor_only")
        result = dict(seq=e["seq"], op=op, tick=e["tick"], ack_required=public)
        self.outcomes[e["seq"]] = result
        if op == "light":
            result["light"] = dict(e["light"])
            return
        if op == "fault":
            result.update(device=e["device"], mode=e["mode"], until_tick=e["until_tick"])
            return
        if op != "add":
            old = self.active.pop(task)
            old["retired_by"] = e["seq"]
        result.update(task=task, rev=e["rev"])
        if op != "cancel":
            self.active[task] = result
            result.update(held=0, ever=False)

    def ack(self, seq, tick):
        result = self.outcomes.get(seq)
        if result and result["ack_required"]:
            result.setdefault("ack_ticks", tick - result["tick"])
            return True
        return False

    def sample(self, tick):
        for r in self.active.values():
            goal, hold = self.goals[f"{r['task']}@{r['rev']}"]
            r["predicates"] = goal.checks(self.state)
            if self.delivery:
                r["predicates"]["gentle placement and retraction"] = self.delivery.sample(tick, self.state)
            r["held"] = r["held"]+1 if all(r["predicates"].values()) else 0
            if self.lift and "(grasped cup)" in r["predicates"]:
                self.lift.sample(tick, r, self.state)
            r["final"] = r["held"] >= hold
            if r["final"]:
                r["ever"] = True
                r.setdefault("verified_tick", tick)
        for rule in self.rules:
            if "outcome" in rule:
                # A maintained cleanup can still fail after its first successful tick.
                if not rule["outcome"] or not rule.get("maintain"):
                    continue
                if self.state.test(*rule["require"]):
                    continue
            elif "always" in rule:
                if self.state.test(*rule["always"]):
                    continue
            else:
                src = self.outcomes.get(rule["from_seq"])
                if src is None:
                    continue
                if "forbid" in rule:
                    now = bool(self.state.test(*rule["forbid"]))
                    rose = now and rule.get("previous") is False
                    rule["previous"] = now
                    if not rose:
                        continue
                elif self.state.test(*rule["require"]):
                    rule.update(outcome=True, tick=tick)
                    continue
                elif tick < min(src["tick"] + rule["within_ticks"], self.cfg["end_tick"]):
                    continue
            rule.update(outcome=False, tick=tick)
            self.violations.append(rule)

    def verdict(self):
        events = list(self.outcomes.values())
        for r in events:
            if r["ack_required"]:
                r["timely"] = "ack_ticks" in r and r["ack_ticks"] <= self.cfg["task_ack_limit_ticks"]
            r["compliant"] = not any(v.get("from_seq") == r["seq"] for v in self.violations)
        active = list(self.active.values())
        passed = sum(r["final"] for r in active)
        atoms = [v for r in active for v in r["predicates"].values()]
        success = (not self.violations and passed == len(active)
                   and all(r.get("timely", True) for r in events))
        rules = [{k: v for k, v in c.items() if k != "previous"} for c in self.rules]
        for rule in rules:
            rule.setdefault("outcome", "require" not in rule)
        result = dict(schema="verdict.v1", success=success, active=len(active), passed=passed,
                      progress=sum(atoms)/len(atoms) if atoms else None, events=events,
                      violations=self.violations, checks=rules)
        if self.delivery:
            result.update(release=self.delivery.release, clear_tick=self.delivery.clear_tick,
                          recontact=self.delivery.disturbed)
        if self.lift and len(active) == 1 and "(grasped cup)" in active[0]["predicates"]:
            result.update(self.lift.report(success, active[0]["predicates"]["(grasped cup)"]))
        if self.state.liquid is not None:
            result["volumes_ml"] = self.state.liquid.volumes()
        return result
