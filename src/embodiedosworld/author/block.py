"""Tries one block alone: size, buttons and the actions that block.json describes."""
from pathlib import Path

import mujoco as mj
import numpy as np
from PIL import Image

from ..blocks import LIMIT, Button, load, manifest
from ..blocks.devices import Joint
from ..camera import Camera
from ..simulation import Simulation
from .problems import outer_points
from .scene import SETTLE


def block(kind, output=None, options=None):
    """Build one block alone, press its buttons as block.json says, pull its doors and take pictures."""
    made = load(kind)(**(options or {}))
    depth = made.size[1]
    away = depth/2+max(1.2, depth/2)
    center, reach = np.array([away+.8, 0, made.size[2]/2]), .62*np.linalg.norm(made.size)
    entry = dict(block=str(kind), name="it", at=[away+.8, 0], turn=-90, options=options or {})

    def simulate(**camera):
        sim = Simulation("tiago", scene=dict(schema="scene.v1", ground="paving", blocks=[entry], **camera))
        sim.model.vis.map.znear = min(.05, .2*reach)/sim.model.stat.extent
        return sim

    with simulate() as sim:
        problems = _sizes(sim, made.size)
        sim.step(SETTLE)
        buttons = {x.name[3:]: x for x in sim.blocks["it"].devices if isinstance(x, Button)}
        problems += _hidden(sim, buttons)
        pulled = {x.name[3:]: _opens(sim, x) for x in sim.blocks["it"].devices if isinstance(x, Joint)}
        problems += [f"{name}: a hand cannot open it" for name, opens in pulled.items() if not opens]
        more, notes = _actions(sim, buttons, manifest(kind))
        problems += more
        notes += [f"{name}: a hand opens it" for name, opens in pulled.items() if opens]
        notes += [f"list {name} under 'files' before you share the block, it is larger than 1 MB"
                  for name, path in made.files.items() if Path(kind)/name == path and path.stat().st_size > LIMIT]
        if sim.data.warning.number.any():
            problems.append("the simulation became unstable")
    pictures = _pictures(simulate, center, reach, Path(output)) if output is not None else []
    return dict(ok=not problems, problems=problems, notes=notes, pictures=pictures)


def _sizes(sim, says):
    m, d = sim.model, sim.data
    body = m.body_rootid[m.body("it").id]
    own = [g for g in range(m.ngeom) if m.body_rootid[m.geom_bodyid[g]] == body]
    # The block stands turned by 90 degrees, so its width runs along y.
    real = np.ptp(np.vstack([outer_points(m, d, g) for g in own]), axis=0)[[1, 0, 2]]
    return [f"the {label} is {is_:.2f} m, but size says {said:.2f} m"
            for label, is_, said in zip(("width", "depth", "height"), real, says) if is_ > said+.05]


def _hidden(sim, buttons):
    """Buttons that a finger cannot reach, because another part is in front."""
    m, d = sim.model, sim.data
    problems = []
    for name, button in buttons.items():
        cap, hit = d.body(button.name), np.zeros(1, np.int32)
        way = cap.xmat.reshape(3, 3) @ m.joint(button.name).axis
        mj.mj_ray(m, d, cap.xpos-.15*way, way, None, 1, -1, hit)
        if m.geom_bodyid[hit[0]] != cap.id:
            problems.append(f"the button '{name}' is hidden behind another part")
    return problems


def _actions(sim, buttons, sheet):
    """Press every button that block.json describes and wait for the result that it promises."""
    live, problems, notes = sim.blocks["it"], [], []

    def state():
        inner = {f"{b.name}.{k}": v for b in live.inner for k, v in b.state.items()}
        return {**inner, **live.state}

    for name, rule in sheet.get("properties", {}).items():
        value = state().get(name)
        if value is None or "enum" in rule and value not in rule["enum"]:
            problems.append(f"block.json describes the property '{name}', but the state is {state()}")
    for name, action in sheet.get("actions", {}).items():
        if name not in buttons:
            problems.append(f"block.json presses '{name}'. Buttons are {', '.join(sorted(buttons)) or 'none'}")
            continue
        # A fingertip pushes with a few newtons, so a stuck button fails here.
        joint = sim.model.joint(buttons[name].name).dofadr[0]
        sim.data.qfrc_applied[joint] = 4
        sim.step(150)
        sim.data.qfrc_applied[joint] = 0
        for waited in range(round(100*action.get("within", 1))+1):
            if action["result"].items() <= state().items():
                notes.append(f"{name}: {action['description']} ({waited/100:.1f} s)")
                break
            sim.step(10)
        else:
            problems.append(f"{name} should lead to {action['result']}, but the state is {state()}")
    if buttons and not sheet.get("actions"):
        notes.append(f"block.json describes none of the buttons: {', '.join(sorted(buttons))}")
    return problems, notes


def _opens(sim, joint):
    """Pull with the force of one hand for three seconds, then push the part back."""
    force = sim.data.qfrc_applied
    force[joint.v] = 30
    sim.step(3000)
    reached = joint.position
    force[joint.v] = -30
    sim.step(3000)
    force[joint.v] = 0
    return reached > .9*joint.limit


def _pictures(simulate, center, reach, output):
    output.mkdir(parents=True, exist_ok=True)
    pictures = []
    for view, way in (("front", (-1, -.45, .35)), ("side", (-.35, -1, .25)), ("back", (1, .5, .5))):
        eye = center+np.divide(way, np.linalg.norm(way))*reach*2.3
        eye[2] = max(eye[2], .1)
        with simulate(camera=dict(eye=eye.tolist(), target=center.tolist(), fov=36)) as sim:
            sim.step(SETTLE)
            Image.fromarray(Camera(sim, "observer").render()).save(output/f"{view}.png")
        pictures.append(str(output/f"{view}.png"))
    return pictures
