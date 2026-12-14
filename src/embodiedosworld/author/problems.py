"""Looks for mistakes in a scene that is already built: blocks inside each other, doors that cannot open."""
import re

import mujoco as mj
import numpy as np

from ..predicates import Predicates


def label(names, name):
    name = name.removesuffix("_case")
    return next((key for key, value in names.items() if value == name), name)


def readable(text, names):
    """Write a condition with the names from the scene file."""
    back = {value.removesuffix("_case"): key for key, value in names.items()}
    return re.sub(r"[\w.]+", lambda word: back.get(word[0], word[0]), text.replace("?", ""))


def overlaps(sim, names, room):
    """Blocks that sink into another block, a wall, the table or the robot."""
    m, d = sim.model, sim.data
    solid = [i for i in range(m.ngeom) if (m.geom_contype[i] or m.geom_conaffinity[i])
             and m.geom_type[i] != mj.mjtGeom.mjGEOM_PLANE]
    root = m.body_rootid[m.geom_bodyid]
    free = {i for i in range(m.nbody) if m.body_dofnum[i] == 6}
    own = {m.body(i).name: i for i in range(m.nbody)}
    robot = own[sim.robot.base]
    pieces = {root[i] for i in solid if root[i] and root[i] not in free
              and m.body_parentid[root[i]] == 0 and m.body(root[i]).name in sim.standing}
    bound, found = m.geom_rbound, {}
    others = np.array([j for j in solid if root[j] not in free])
    piece = np.isin(root[others], list(pieces))
    for i in solid:
        if root[i] not in pieces:
            continue
        far = np.linalg.norm(d.geom_xpos[others]-d.geom_xpos[i], axis=1) > bound[others]+bound[i]
        for j in others[~far & (root[others] != root[i]) & ~(piece & (others < i))]:
            depth = -mj.mj_geomDistance(m, d, i, j, .01, None)
            if depth > .006:
                if root[j] == m.body_rootid[robot]:
                    other = "the robot"
                elif root[j]:
                    other = label(names, m.body(root[j]).name)
                elif m.geom(j).name.startswith(("fixture:", "haven:")):
                    other = "a wall" if room else "a wall or built-in furniture"
                else:
                    other = "the robot's table"
                pair = (label(names, m.body(root[i]).name), other)
                found[pair] = max(depth, found.get(pair, 0))
    return [f"{a} overlaps {b} by {100*depth:.0f} cm. Move it." for (a, b), depth in found.items()]


def blocked(sim, names):
    """Doors and drawers that hit something before they are fully open."""
    m, d = sim.model, sim.data
    start, out = d.qpos.copy(), []
    for key, name in names.items():
        if mj.mj_name2id(m, mj.mjtObj.mjOBJ_JOINT, name) < 0:
            continue
        joint = m.joint(name)
        if joint.type[0] not in (mj.mjtJoint.mjJNT_HINGE, mj.mjtJoint.mjJNT_SLIDE):
            continue
        for part in (.25, .5, .75, .9):
            d.qpos[:] = start
            d.qpos[joint.qposadr[0]] = joint.range[0]+part*np.ptp(joint.range)
            mj.mj_forward(m, d)
            hits = {m.geom_bodyid[g] for c in d.contact if c.dist < -.002
                    and joint.bodyid[0] in m.geom_bodyid[c.geom] for g in c.geom} - {joint.bodyid[0]}
            hits = {b for b in hits if m.body_parentid[joint.bodyid[0]] != b and m.body_dofnum[b] != 6}
            if hits:
                body = m.body(min(hits)).name
                out.append(f"{key} hits {label(names, body) if body != 'world' else 'a wall or a table'} "
                           f"when it is {round(100*part)}% open. Leave more room.")
                break
    d.qpos[:] = start
    mj.mj_forward(m, d)
    return out


def reach(sim, name):
    """Can a fixed arm bring its open gripper down over this object?"""
    corners = Predicates(sim)._corners(name)
    low, high = corners.min(axis=0), corners.max(axis=0)
    target = np.r_[(low+high)[:2]/2, max(high[2]-.02, low[2]+.01)]
    far = np.linalg.norm(target[:2]-sim.data.body(sim.robot.base).xpos[:2])
    if far > 1.:
        return False, far
    try:
        sim.arm.move_tcp(target, sim.arm.get_tcp_pose()[1], blocking=False)
        return True, far
    except ValueError:
        return False, far
    finally:
        sim._motion = iter(())


def outer_points(m, d, geom):
    """Points in the world that span a shape: all vertices of a mesh, or the corners of the box around it."""
    if m.geom_type[geom] == mj.mjtGeom.mjGEOM_MESH:
        mesh = m.geom_dataid[geom]
        points = m.mesh_vert[m.mesh_vertadr[mesh]:][:m.mesh_vertnum[mesh]]
    else:
        middle, half = m.geom_aabb[geom, :3], m.geom_aabb[geom, 3:]
        points = middle+half*np.array(np.meshgrid(*[[-1, 1]]*3)).reshape(3, -1).T
    return points @ d.geom_xmat[geom].reshape(3, 3).T+d.geom_xpos[geom]
