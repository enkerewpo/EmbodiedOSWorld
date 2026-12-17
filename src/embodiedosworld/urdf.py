"""Describe the robot of a simulation as URDF, the format that ROS 2 and most motion planners read.

The links are the bodies of the model, and the root is called base_link as in REP 105. The shapes are those that
collide. A mesh becomes small boxes that follow its convex hull, so that the description is one text without other
files. The boxes are a little larger than the robot, so a second text in the format SRDF of MoveIt names the links that
never reach each other. A planner skips those pairs.

`eosworld urdf <robot> <directory>` writes the same robot with its real meshes beside the text, for viewers such as RViz.
"""
from itertools import combinations
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

CELL = .05       # m, width of the boxes that follow a mesh
CELLS = 3        # at most so many boxes along each of its two longer sides
STEP = .01       # m, between the points on the hull that the boxes have to hold
TOUCH = .005     # m. Neighbors that overlap less than this in every posture count as apart.
POSTURES = 10000
KINDS = {int(mj.mjtJoint.mjJNT_HINGE): "revolute", int(mj.mjtJoint.mjJNT_SLIDE): "prismatic"}


def _numbers(values):
    return " ".join(f"{v:.9g}" for v in np.asarray(values, float)+0.)


def _origin(parent, position, matrix):
    """Roll, pitch and yaw about the fixed axes, as URDF wants them."""
    r = np.asarray(matrix).reshape(3, 3)
    flat = np.hypot(r[0, 0], r[1, 0])
    roll, yaw = ((np.arctan2(r[2, 1], r[2, 2]), np.arctan2(r[1, 0], r[0, 0])) if flat > 1e-9 else
                 (np.arctan2(-r[1, 2], r[1, 1]), 0.))
    ET.SubElement(parent, "origin", xyz=_numbers(position), rpy=_numbers([roll, np.arctan2(-r[2, 0], flat), yaw]))


def _matrix(quaternion):
    matrix = np.empty(9)
    mj.mju_quat2Mat(matrix, quaternion)
    return matrix.reshape(3, 3)


def _hull(m, mesh):
    """Points all over the convex hull of a mesh."""
    start = m.mesh_graphadr[mesh]
    # The hull is stored as two counts, two numbers for each corner, the edges, and three corners for each face.
    corners, faces = m.mesh_graph[start:start+2]
    ids = m.mesh_graph[start+2+3*corners+3*faces:][:3*faces].reshape(-1, 3)
    vertices = m.mesh_vert[m.mesh_vertadr[mesh]:][:m.mesh_vertnum[mesh]].astype(float)
    points = []
    for a, b, c in vertices[ids]:
        n = 1+int(max(np.linalg.norm(b-a), np.linalg.norm(c-b), np.linalg.norm(a-c))/STEP)
        i, j = np.triu_indices(n+1)
        points.append(a+(j-i)[:, None]/n*(b-a)+i[:, None]/n*(c-a))
    return np.vstack(points)


def _boxes(points):
    """Sort the points into columns across their two longer sides, and put a box around each."""
    low, side = points.min(0), np.ptp(points, axis=0)
    longer = np.argsort(side)[1:]
    count = np.clip(np.ceil(side[longer]/CELL), 1, CELLS).astype(int)
    cell = np.minimum((points[:, longer]-low[longer])/side[longer]*count, count-1).astype(int)
    for key in np.unique(cell, axis=0):
        inside = points[(cell == key).all(axis=1)]
        yield "box", dict(size=np.maximum(np.ptp(inside, axis=0), .001)), (inside.min(0)+inside.max(0))/2


def _shapes(m, g):
    """(URDF element, its attributes, shift) for one geom. A capsule takes three, and a mesh many."""
    size, kind = m.geom_size[g], m.geom_type[g]
    if kind == mj.mjtGeom.mjGEOM_SPHERE:
        return [("sphere", dict(radius=size[0]), np.zeros(3))]
    if kind in (mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_CAPSULE):
        tube = [("cylinder", dict(radius=size[0], length=2*size[1]), np.zeros(3))]
        if kind == mj.mjtGeom.mjGEOM_CAPSULE:
            tube += [("sphere", dict(radius=size[0]), np.array([0, 0, end])) for end in (-size[1], size[1])]
        return tube
    if kind == mj.mjtGeom.mjGEOM_MESH and m.mesh_graphadr[m.geom_dataid[g]] >= 0:
        return list(_boxes(_hull(m, m.geom_dataid[g])))
    middle, half = m.geom_aabb[g, :3], m.geom_aabb[g, 3:]
    return [("box", dict(size=2*half), middle)]


def _write_mesh(m, mesh, path):
    """Binary STL: 80 bytes, the number of triangles, and 50 bytes for each."""
    vertices = m.mesh_vert[m.mesh_vertadr[mesh]:][:m.mesh_vertnum[mesh]]
    corners = vertices[m.mesh_face[m.mesh_faceadr[mesh]:][:m.mesh_facenum[mesh]]]
    facets = np.zeros(len(corners), [("normal", "<3f4"), ("corners", "<(3,3)f4"), ("spare", "<u2")])
    facets["normal"] = np.cross(corners[:, 1]-corners[:, 0], corners[:, 2]-corners[:, 0])
    facets["normal"] /= np.maximum(np.linalg.norm(facets["normal"], axis=1, keepdims=True), 1e-12)
    facets["corners"] = corners
    path.write_bytes(bytes(80)+np.uint32(len(corners)).tobytes()+facets.tobytes())


class _Writer:
    def __init__(self, model, robot, meshes=None):
        self.model, self.robot, self.meshes = model, robot, meshes
        self.xml = ET.Element("robot", name="robot")
        self.root = model.body(robot.base).id
        self.joints = []  # names, in the order of the joint states

    def name(self, body):
        return "base_link" if body == self.root else self.model.body(body).name or f"body_{body}"

    def joint(self, name, kind, parent, child, position, matrix):
        element = ET.SubElement(self.xml, "joint", name=name, type=kind)
        ET.SubElement(element, "parent", link=parent)
        ET.SubElement(element, "child", link=child)
        _origin(element, position, matrix)
        return element

    def frame(self, name, parent, position, matrix):
        """A link without a body, such as the tool or a camera."""
        ET.SubElement(self.xml, "link", name=name)
        self.joint(f"{name}_mount", "fixed", parent, name, position, matrix)

    def body(self, body):
        m = self.model
        if body != self.root:
            self.connect(body)
        link = ET.SubElement(self.xml, "link", name=self.name(body))
        if m.body_mass[body] > 0:
            inertial = ET.SubElement(link, "inertial")
            _origin(inertial, m.body_ipos[body], _matrix(m.body_iquat[body]))
            ET.SubElement(inertial, "mass", value=_numbers([m.body_mass[body]]))
            ixx, iyy, izz = m.body_inertia[body]
            ET.SubElement(inertial, "inertia", ixx=_numbers([ixx]), iyy=_numbers([iyy]), izz=_numbers([izz]),
                          ixy="0", ixz="0", iyz="0")
        first = m.body_geomadr[body]
        for g in range(first, first+m.body_geomnum[body]):
            collides = m.geom_contype[g] or m.geom_conaffinity[g]
            material = m.geom_matid[g]
            color = m.geom_rgba[g] if material < 0 else m.mat_rgba[material]
            seen = color[3] > 0 and (collides or self.meshes)
            if not (collides or seen):
                continue
            shapes = _shapes(m, g)
            for tag in ["visual"]*bool(seen)+["collision"]*bool(collides):
                if tag == "visual" and self.meshes and m.geom_type[g] == mj.mjtGeom.mjGEOM_MESH:
                    file = self.meshes/f"{self.name(body)}_{g-first}.stl"
                    _write_mesh(m, m.geom_dataid[g], file)
                    parts = [("mesh", dict(filename=file.resolve().as_uri()), np.zeros(3))]
                else:
                    parts = shapes
                for i, (shape, sizes, shift) in enumerate(parts):
                    turned = _matrix(m.geom_quat[g])
                    element = ET.SubElement(link, tag, name=f"{self.name(body)}_{g-first}_{i}_{tag}")
                    _origin(element, m.geom_pos[g]+turned @ shift, turned)
                    ET.SubElement(ET.SubElement(element, "geometry"), shape,
                                  {k: v if isinstance(v, str) else _numbers(np.atleast_1d(v)) for k, v in sizes.items()})
                    if tag == "visual":
                        ET.SubElement(ET.SubElement(element, "material", name=f"{self.name(body)}_{g-first}"),
                                      "color", rgba=_numbers(color))

    def connect(self, body):
        """The joints between a body and its parent. A link sits at its joint, so an anchor elsewhere takes a step."""
        m, name = self.model, self.name(body)
        parent, position, turned = self.name(m.body_parentid[body]), m.body_pos[body], _matrix(m.body_quat[body])
        first = m.body_jntadr[body]
        joints = [j for j in range(first, first+m.body_jntnum[body]) if m.jnt_type[j] in KINDS]
        for i, j in enumerate(joints):
            kind, axis, anchor = KINDS[m.jnt_type[j]], m.jnt_axis[j], m.jnt_pos[j]
            rest, low, high = m.qpos0[m.jnt_qposadr[j]], *m.jnt_range[j]
            turn = np.eye(3)
            if kind == "revolute":
                quaternion = np.empty(4)
                mj.mju_axisAngle2Quat(quaternion, axis, -rest)
                turn = _matrix(quaternion)
                position = position+turned @ anchor
            else:
                position = position-turned @ axis*rest
            shift = -anchor if kind == "revolute" else np.zeros(3)
            last = i == len(joints)-1 and not shift.any()
            child = name if last else f"{name}_{i}"
            limited = bool(m.jnt_limited[j])
            element = self.joint(m.joint(j).name, kind if limited or kind == "prismatic" else "continuous",
                                 parent, child, position, turned @ turn)
            ET.SubElement(element, "axis", xyz=_numbers(axis))
            ET.SubElement(element, "limit", effort="1000", velocity="10", **(
                dict(lower=_numbers([low]), upper=_numbers([high])) if limited else {}))
            self.joints.append(m.joint(j).name)
            if not last:
                ET.SubElement(self.xml, "link", name=child)
            parent, position, turned = child, shift, np.eye(3)
        if not joints or parent != name:
            self.joint(f"{name}_mount", "fixed", parent, name, position, turned)


def _reach(sim, writer, own):
    """The SRDF text. It takes many random postures to learn which links can touch."""
    m, robot = sim.model, sim.robot
    xml = ET.Element("robot", name="robot")
    ET.SubElement(ET.SubElement(xml, "group", name="arm"), "chain", base_link="base_link", tip_link="tcp")
    data, random = mj.MjData(m), np.random.default_rng(0)
    data.qpos[:] = sim.data.qpos
    joints = [m.joint(name) for name in robot.joints]
    low, high = np.clip([j.range if m.jnt_limited[j.id] else (-np.pi, np.pi) for j in joints], -np.pi, np.pi).T
    touching = set()
    for _ in range(POSTURES):
        data.qpos[[j.qposadr[0] for j in joints]] = random.uniform(low, high)
        mj.mj_kinematics(m, data)
        mj.mj_collision(m, data)
        deep = data.contact.geom[data.contact.dist < -TOUCH]
        touching.update(map(tuple, np.sort(m.geom_bodyid[deep], axis=1)))
    for pair in combinations(sorted(own), 2):
        if pair not in touching:
            ET.SubElement(xml, "disable_collisions", link1=writer.name(pair[0]), link2=writer.name(pair[1]),
                          reason="Never")
    ET.indent(xml)
    return ET.tostring(xml, encoding="unicode")


def describe(sim, meshes=None):
    """The URDF text, the names of its joints that move, and the SRDF text, which is empty without an arm.

    With `meshes`, a directory, the robot looks as in the simulation, and its meshes are written there as STL files.
    """
    m, robot = sim.model, sim.robot
    writer = _Writer(m, robot, meshes)
    own = {writer.root}
    for body in range(writer.root, m.nbody):
        if body == writer.root or m.body_parentid[body] in own:
            own.add(body)
            writer.body(body)
    if sim.arm:
        site = m.site(robot.tcp)
        writer.frame("tcp", writer.name(site.bodyid[0]), site.pos, _matrix(site.quat))
    for camera in sim.cameras.values():
        c = m.camera(camera.name)
        if c.bodyid[0] in own:
            writer.frame(f"{camera.name}_optical_frame", writer.name(c.bodyid[0]), c.pos,
                         _matrix(c.quat) @ np.diag([1., -1., -1.]))
    ET.indent(writer.xml)
    return ET.tostring(writer.xml, encoding="unicode"), writer.joints, _reach(sim, writer, own) if sim.arm else ""
