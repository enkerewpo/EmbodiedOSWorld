"""Describe the robot of a simulation as URDF, the format that ROS 2 and most motion planners read.

The links are the bodies of the model, and the root is called base_link as in REP 105. The shapes are those that
collide. A mesh becomes its bounding box, so that the description is one text without other files.
"""
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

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


def _shapes(m, g):
    """(URDF element, its attributes, shift) for one geom. A capsule takes three."""
    size, kind = m.geom_size[g], m.geom_type[g]
    if kind == mj.mjtGeom.mjGEOM_SPHERE:
        return [("sphere", dict(radius=size[0]), np.zeros(3))]
    if kind in (mj.mjtGeom.mjGEOM_CYLINDER, mj.mjtGeom.mjGEOM_CAPSULE):
        tube = [("cylinder", dict(radius=size[0], length=2*size[1]), np.zeros(3))]
        if kind == mj.mjtGeom.mjGEOM_CAPSULE:
            tube += [("sphere", dict(radius=size[0]), np.array([0, 0, end])) for end in (-size[1], size[1])]
        return tube
    middle, half = m.geom_aabb[g, :3], m.geom_aabb[g, 3:]
    return [("box", dict(size=2*half), middle)]


class _Writer:
    def __init__(self, model, robot):
        self.model, self.robot = model, robot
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
            if not (m.geom_contype[g] or m.geom_conaffinity[g]):
                continue
            turned = _matrix(m.geom_quat[g])
            for i, (shape, sizes, shift) in enumerate(_shapes(m, g)):
                for tag in ("visual", "collision"):
                    element = ET.SubElement(link, tag, name=f"{self.name(body)}_{g-first}_{i}_{tag}")
                    _origin(element, m.geom_pos[g]+turned @ shift, turned)
                    ET.SubElement(ET.SubElement(element, "geometry"), shape,
                                  {k: _numbers(np.atleast_1d(v)) for k, v in sizes.items()})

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


def describe(sim):
    """The URDF text and the names of its joints that move."""
    m, robot = sim.model, sim.robot
    writer = _Writer(m, robot)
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
    return ET.tostring(writer.xml, encoding="unicode"), writer.joints
