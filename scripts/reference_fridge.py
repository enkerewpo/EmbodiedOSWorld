"""Contact-driven fridge demonstrations for the seed-17 kitchen station."""

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation


# World coordinates of the hinge, at the vertical center of the door.
_HINGE = {"panda": (.505, .965, .155), "tiago": (.625, .965, .94)}


def _modeled(sim):
    # The modeled refrigerator has a separate sliding freezer below the door.
    return mj.mj_name2id(sim.model, mj.mjtObj.mjOBJ_BODY, "freezer") >= 0


def _station(sim):
    if _modeled(sim) and not sim.base:
        return (.47, .965, .155)
    return _HINGE[sim.robot.hand]


def setup(sim):
    """Place the unmodified fridge beside the table before layout jitter."""
    if sim.data.time != 0:
        raise ValueError("Set up the fridge station before stepping the simulation")
    model = sim.model
    mobile = sim.robot.hand == "tiago"
    x, y, z = _station(sim)
    fridge = model.body("fridge")
    modeled = _modeled(sim)
    if modeled:
        # Align the hinge with the grasp path, keeping the freezer on the floor.
        door = model.body("fridge_door")
        fridge.pos[:2] = [x - door.pos[1], y + door.pos[0]]
    else:
        fridge.pos[:] = [x + .38, y - .39, z]
    fridge.quat[:] = [.7071067811865476, 0, 0, -.7071067811865476]
    # Keep the room floor level with the fridge base. Panda's base frame
    # stays at countertop height, so its pedestal and table legs extend down.
    floor = model.geom("floor")
    dz = 0 if modeled else z - .94 - floor.pos[2]
    floor.pos[2] += dz

    # Clear the door sweep. Translate the back counter, fixtures and towel
    # together, and keep the tabletop objects with the shifted work table.
    for i in range(model.nbody):
        body = model.body(i)
        if modeled:
            if body.parentid[0] == 0 and body.name != "fridge" and body.pos[1] > .6:
                body.pos[1] += .5
        elif body.name in ("cabinet", "drawer_top_case", "drawer_bottom_case",
                           "counter") or body.name.startswith("towel_"):
            body.pos[:] += [0, 1.4, dz]
    shift = -.05 if mobile else -.245
    for i in range(model.ngeom):
        geom = model.geom(i)
        if geom.bodyid[0] != 0:
            continue
        if modeled and geom.name.startswith("fixture:"):
            geom.pos[1] += .5
            continue
        if geom.pos[1] > 1:  # Back wall and backsplash.
            geom.pos[:] += [0, 1.4, dz]
        # Move the wide Panda pedestal with the table to clear the lower handle.
        elif geom.pos[0] > (0 if modeled else .1) and abs(geom.pos[1]) < .6:
            geom.pos[1] += shift
        if not mobile and not geom.name:
            if geom.type[0] == mj.mjtGeom.mjGEOM_CYLINDER:
                geom.pos[2] += dz / 2
                geom.size[1] -= dz / 2
            elif geom.size[0] == .018:  # Table leg
                geom.pos[2] += dz / 2
                geom.size[2] -= dz / 2

    def position(name):
        return sim.data.joint(model.body(name).jntadr[0]).qpos

    for name in ("cup", "mug", "block0", "block1", "bowl"):
        position(name)[1] += shift
    position("bowl")[0] += -.11 if mobile else .15
    position("bottle")[:2] = [.645, -.035] if mobile else [.455, -.055]
    mj.mj_forward(model, sim.data)


def _orientation(yaw, tilt, roll=0):
    """Tip the downward-facing tool toward the desired approach direction."""
    rotation = (Rotation.from_euler("z", yaw) * Rotation.from_euler("y", -tilt)
                * Rotation.from_euler("x", np.pi) * Rotation.from_euler("z", roll))
    return rotation.as_quat(scalar_first=True)


def _pull(sim, stow):
    mobile = sim.robot.hand == "tiago"
    x, y, z = _station(sim)
    modeled = _modeled(sim)
    if modeled:
        x -= .018 if mobile or stow else .010
    else:
        x -= .055 if mobile else .053
    z += .15
    orientation = _orientation(1.35 if mobile else (1.12 if stow or modeled else 1.23), 1.28)
    # Hook the narrow fingers behind the bar, then withdraw during the pull.
    # The free hinge coasts through a shorter arc for the stow maneuver.
    sim.gripper.set_width(.002, 40)
    move = sim.arm.move_tcp
    move([x - .067, y - .86, z], orientation, speed=.6)
    move([x, y - .72, z], orientation, speed=.6)
    move([x - .19, y - .679, z], orientation, speed=.9, blocking=False)
    sim.step(200)
    retreat = .206 if mobile else (.216 if stow or modeled else .23)
    move([x - retreat, y - .84, z], orientation, speed=1.1 if mobile and stow else 1.85)
    sim.arm.move_joints(sim.robot.home, speed=2.)
    sim.gripper.open()


def _lift(sim, target):
    """Raise the TIAGo torso for the shelf above the modeled freezer."""
    actuator = sim.data.actuator("torso_lift_joint_position")
    for z in np.linspace(actuator.ctrl[0], target, 500):
        actuator.ctrl[0] = z
        sim.step()
    sim.step(300)


def _place(sim):
    mobile = sim.robot.hand == "tiago"
    x, _, z = _station(sim)
    bx, by, bz = sim.data.body("bottle").xpos.copy()
    shelf = z + (-.438 if mobile else .062)
    modeled = _modeled(sim)
    if modeled:
        shelf = .816 if mobile else .346
    height = .108 if mobile else .121
    tilt = .43 if mobile else .68
    orientation = _orientation(0, tilt)

    def move(px, py, pz):
        sim.arm.move_tcp([px, py, pz], orientation, speed=.45)

    # Keep a constant wrist pitch throughout the transfer so the bottle
    # stays vertical and the forearm passes under the shelf above.
    move(bx - .12*np.sin(tilt), by, bz + height + .12*np.cos(tilt))
    move(bx, by, bz + height)
    sim.gripper.close(20)
    move(bx, by, (bz if mobile and modeled else max(bz, shelf)) + height + .03)
    if mobile:
        move(x - .08, .065, bz + height + .035)
    ty = .313 if mobile else .335
    tx = x + (.111 if mobile else .13)
    if modeled:
        ty = .328 if mobile else .375
        tx = x + (.184 if mobile else .168)
        if mobile:
            _lift(sim, .35)
    move(x - .065, ty, shelf + height + .025)
    move(tx, ty, shelf + height + (.012 if mobile and modeled else .03))
    move(tx, ty, shelf + height + (.004 if mobile and modeled else .008))
    sim.gripper.open()
    move(x - .065, ty, shelf + height + .045)
    if modeled and mobile:
        # Push the base past the shelf lip with closed fingers. The wrist
        # cannot enter farther while grasping below the next shelf.
        sim.gripper.set_width(.003, 20)
        move(.67, ty, .867)
        move(.772, ty, .867)
        move(.60, ty, .93)
    move(x - .08, .065, max(bz, shelf) + height + .035)
    if modeled and mobile:
        _lift(sim, .15)
    sim.arm.move_joints(sim.robot.home, speed=1.7)


def _close(sim):
    # Round the free edge of the door, push it shut and back off.
    sim.gripper.set_width(.005, 20)
    if sim.robot.hand == "tiago":
        orientation = _orientation(1.57, .4)
        height = .85
        if _modeled(sim):
            path = ((.30, .12), (.09, .24), (.06, .435), (.40, .39), (.53, .28), (.55, .12))
        else:
            path = ((.30, .12), (.19, .36), (.48, .32), (.575, .32), (.66, .105))
    else:
        orientation = _orientation(0, 0, -1.571)
        height = .33
        path = ((.03, .34), (-.325, .35), (-.302, .57), (-.19, .605),
                (.045, .41), (.255, .31), (.395, .30), (.29, .32), (.29, .12))
    for x, y in path:
        sim.arm.move_tcp([x, y, height], orientation, speed=.4)


def run(sim, stow=True):
    """Open the door, optionally place the bottle on a shelf and close it."""
    _pull(sim, stow)
    if stow:
        _place(sim)
        _close(sim)
    sim.step(1500 if stow else 2500)
