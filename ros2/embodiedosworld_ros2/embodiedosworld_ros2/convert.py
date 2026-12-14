"""Messages of world.proto as ROS 2 messages, and the timing of trajectories. Nothing here talks to anyone."""
from array import array
import math

from builtin_interfaces.msg import Time
from control_msgs.msg import JointTrajectoryControllerState
from geometry_msgs.msg import TransformStamped
from nav_msgs.msg import Odometry
import numpy as np
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, NavSatFix, NavSatStatus, PointCloud2, PointField

SAMPLE = .01  # seconds between the points of a sampled trajectory


def stamp(tick):
    return Time(sec=tick//1000, nanosec=tick % 1000*1_000_000)


def quaternion(roll, pitch, yaw):
    """x, y, z, w"""
    (cr, sr), (cp, sp), (cy, sy) = ((math.cos(a/2), math.sin(a/2)) for a in (roll, pitch, yaw))
    return (sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy, cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy)


def _turn(target, values):
    target.x, target.y, target.z, target.w = map(float, values)


def transform(time, parent, child, position, rotation=(0., 0., 0., 1.)):
    out = TransformStamped()
    out.header.stamp, out.header.frame_id, out.child_frame_id = time, parent, child
    move = out.transform.translation
    move.x, move.y, move.z = map(float, position)
    _turn(out.transform.rotation, rotation)
    return out


def camera_place(time, calibration):
    """The optical frame of a camera that is not part of the robot, so the robot description does not have it."""
    matrix = np.reshape(calibration.transform, (4, 4))
    (a, b, c), (d, e, f), (g, h, i) = matrix[:3, :3]
    # The rotation as x, y, z, w is the eigenvector of this matrix with the largest eigenvalue.
    _, vectors = np.linalg.eigh([[a-e-i, b+d, c+g, h-f], [b+d, e-a-i, f+h, c-g],
                                 [c+g, f+h, i-a-e, d-b], [h-f, c-g, d-b, a+e+i]])
    return transform(time, "base_link", f"{calibration.name}_optical_frame", matrix[:3, 3], vectors[:, -1])


def odometry(time, seen):
    out = Odometry()
    out.header.stamp, out.header.frame_id, out.child_frame_id = time, "odom", "base_footprint"
    place, twist = out.pose.pose, out.twist.twist
    place.position.x, place.position.y, place.position.z = seen.x_m, seen.y_m, seen.z_m
    _turn(place.orientation, quaternion(0, 0, seen.yaw_rad))
    twist.linear.x, twist.linear.y, twist.angular.z = seen.linear_m_s, seen.lateral_m_s, seen.angular_rad_s
    for i in (0, 7, 14, 21, 28, 35):
        out.pose.covariance[i] = out.twist.covariance[i] = 1e-3
    return out


def joint_state(time, names, frame):
    out = JointState(name=names, position=list(frame.joint_position), velocity=list(frame.joint_velocity))
    out.header.stamp = time
    return out


def controller_state(time, names, frame, velocities):
    out = JointTrajectoryControllerState(joint_names=names)
    out.header.stamp = time
    out.feedback.positions, out.feedback.velocities = list(frame.position_rad), velocities
    return out


def laser_scan(time, seen):
    n = len(seen.range_m)
    out = LaserScan(
        angle_min=seen.angle_min_rad, angle_max=seen.angle_min_rad+(n-1)*seen.angle_step_rad,
        angle_increment=seen.angle_step_rad, scan_time=.1, range_min=seen.range_min_m, range_max=seen.range_max_m)
    out.header.stamp, out.header.frame_id = time, "laser"
    out.ranges = array("f", seen.range_m)
    return out


def points(time, seen):
    out = PointCloud2(height=1, width=len(seen.xyz_f32_le)//12, point_step=12, row_step=len(seen.xyz_f32_le),
                      is_dense=True, data=array("B", seen.xyz_f32_le),
                      fields=[PointField(name=n, offset=4*i, datatype=PointField.FLOAT32, count=1)
                              for i, n in enumerate("xyz")])
    out.header.stamp, out.header.frame_id = time, "lidar"
    return out


def imu(time, seen):
    out = Imu()
    out.header.stamp, out.header.frame_id = time, "imu_link"
    w, x, y, z = seen.wxyz
    _turn(out.orientation, (x, y, z, w))
    for target, values in ((out.angular_velocity, seen.angular_rad_s), (out.linear_acceleration, seen.linear_m_s2)):
        target.x, target.y, target.z = values
    for covariance in (out.orientation_covariance, out.angular_velocity_covariance, out.linear_acceleration_covariance):
        covariance[0] = covariance[4] = covariance[8] = 1e-4
    return out


def fix(time, seen):
    states = dict(none=NavSatStatus.STATUS_NO_FIX, single=NavSatStatus.STATUS_FIX,
                  float=NavSatStatus.STATUS_SBAS_FIX, fixed=NavSatStatus.STATUS_GBAS_FIX)
    out = NavSatFix(latitude=seen.latitude_deg, longitude=seen.longitude_deg, altitude=seen.altitude_m)
    out.header.stamp, out.header.frame_id = time, "gnss_link"
    out.status.status = states[seen.fix]
    out.status.service = NavSatStatus.SERVICE_GPS
    out.position_covariance[0] = out.position_covariance[4] = seen.accuracy_m**2
    out.position_covariance[8] = 4*seen.accuracy_m**2
    out.position_covariance_type = NavSatFix.COVARIANCE_TYPE_APPROXIMATED
    return out


def pictures(time, seen):
    """Color, depth in meters along the optical axis, and the calibration of both."""
    c = seen.calibration
    color = Image(height=c.height, width=c.width, encoding="rgb8", step=3*c.width, data=array("B", seen.rgb8))
    depth = Image(height=c.height, width=c.width, encoding="32FC1", step=4*c.width, data=array("B", seen.depth_f32_le))
    info = CameraInfo(height=c.height, width=c.width, distortion_model="plumb_bob", d=[0.]*5, k=list(c.k),
                      r=[1., 0., 0., 0., 1., 0., 0., 0., 1.],
                      p=[c.k[0], 0., c.k[2], 0., 0., c.k[4], c.k[5], 0., 0., 0., 1., 0.])
    for message in (color, depth, info):
        message.header.stamp, message.header.frame_id = time, f"{c.name}_optical_frame"
    return color, depth, info


def _segment(start, end, seconds, at):
    """Join two states, each with position and perhaps velocity and acceleration, by the polynomial that fits both."""
    n = len(start)
    rows = np.zeros((2*n, 2*n))
    for d in range(n):
        rows[d, d] = math.factorial(d)
        for k in range(d, 2*n):
            rows[n+d, k] = math.factorial(k)/math.factorial(k-d)
    scale = seconds**np.arange(n)[:, None]
    factors = np.linalg.solve(rows, np.vstack((start*scale, end*scale)))
    return np.vander(at/seconds, 2*n, increasing=True) @ factors


def sample(trajectory, order, now):
    """Positions and times at short steps, interpolated like the joint trajectory controller of ros2_control does it:
    straight, cubic with velocities and quintic with accelerations too. `now` holds the present joint angles."""
    pick = [trajectory.joint_names.index(n) for n in order]
    states, times = [], []
    for p in trajectory.points:
        parts = [p.positions] + ([p.velocities] if p.velocities else []) + (
            [p.accelerations] if p.velocities and p.accelerations else [])
        states.append(np.array([[part[i] for i in pick] for part in parts]))
        times.append(p.time_from_start.sec+p.time_from_start.nanosec/1e9)
    if not times or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("The times of a trajectory have to rise")
    if times[0] > 0:
        still = np.zeros_like(states[0])
        still[0] = now
        states, times = [still, *states], [0., *times]
    path, at = [states[0][:1]], [0.]
    for (a, b), (first, last) in zip(zip(states, states[1:]), zip(times, times[1:])):
        shared, steps = min(len(a), len(b)), max(1, round((last-first)/SAMPLE))
        local = np.linspace(0, last-first, steps+1)[1:]
        path.append(_segment(a[:shared], b[:shared], last-first, local))
        at.extend(first+local)
    return np.vstack(path), np.array(at)
