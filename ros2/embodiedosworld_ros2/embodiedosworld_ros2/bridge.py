"""A client of `eosworld serve` that offers the robot of the episode as ROS 2 topics and actions.

The simulation waits for an answer to each packet. The bridge holds it back so that simulated time does not run faster
than `rate`, and publishes the time on /clock. Set use_sim_time in every other node.
"""
from itertools import count
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import tempfile
from threading import Condition, Thread
import time

from ament_index_python.packages import get_package_share_directory
from control_msgs.action import FollowJointTrajectory, GripperCommand
from control_msgs.msg import JointTrajectoryControllerState
from geometry_msgs.msg import Twist
import grpc
from nav_msgs.msg import Odometry
import numpy as np
import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, NavSatFix, PointCloud2
from std_msgs.msg import String
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

from . import convert

sys.path.append(str(Path(get_package_share_directory("embodiedosworld_ros2"))/"proto"))
pb, rpc = grpc.protos_and_services("embodiedosworld/connect/world.proto")

PROTOCOL = "embodiedosworld.v1"
HOLD = 500        # ticks that a velocity command lasts
ANTENNA = 1.6     # meters above the base
EXTRA = dict(head=("head_1_joint", "head_2_joint"), torso=("torso_lift_joint",))


class Bridge(Node):
    def __init__(self):
        super().__init__("embodiedosworld")
        self.address = self.declare_parameter("address", "localhost:50051").value
        self.rate = self.declare_parameter("rate", 1.).value
        self.cameras = [c for c in self.declare_parameter("cameras", [""]).value if c]
        self.points = self.declare_parameter("points", True).value
        self.changed = Condition()  # guards the state below
        self.frame, self.tick, self.commands, self.receipts = None, 0, [], {}
        self.hello, self.finished, self.number = None, False, count(1)
        self.group, self.describer, self.out = ReentrantCallbackGroup(), None, {}
        self.latched = QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.moving, self.still = TransformBroadcaster(self), StaticTransformBroadcaster(self)

    # The stream

    def run(self):
        replies = Queue()
        options = [("grpc.max_receive_message_length", 32 << 20)]
        try:
            with grpc.insecure_channel(self.address, options=options) as channel:
                grpc.channel_ready_future(channel).result(timeout=120)
                due = time.monotonic()
                for packet in rpc.WorldStub(channel).Run(iter(replies.get, None)):
                    if packet.finished:
                        break
                    reply = pb.Input(header=packet.header)
                    if packet.HasField("hello"):
                        self.start(packet.hello)
                        kinds = ["joints"] + (["scan", "imu"] if self.hello.profile.max_linear_m_s else [])
                        if self.points and "scan" in kinds:
                            kinds.append("points")
                        reply.ready.CopyFrom(pb.Ready(protocol=PROTOCOL, profile_sha256=self.hello.profile_sha256,
                                                      sensors=kinds+self.cameras))
                    due += (packet.header.sim_tick-self.tick)/1000/self.rate
                    self.publish(packet)
                    late = time.monotonic()-due
                    if late < 0:
                        time.sleep(-late)
                    elif late > .5:  # Do not hurry to make up for a slow stretch.
                        due += late
                    with self.changed:
                        for command in self.commands:  # They may have come in since the packet before.
                            command.expiry_tick += self.tick-command.target_tick
                            command.target_tick = self.tick
                        reply.commands.extend(self.commands)
                        self.commands.clear()
                    reply.acks.extend(pb.Ack(event_id=e.event_id) for e in packet.events)
                    replies.put(reply)
        finally:
            replies.put(None)
            with self.changed:
                self.finished = True
                self.changed.notify_all()

    def start(self, hello):
        if hello.protocol != PROTOCOL:
            raise RuntimeError(f"The simulation speaks {hello.protocol}, not {PROTOCOL}")
        self.hello = hello
        profile = hello.profile
        self.describe(hello.urdf)
        self.arm = [j.name for j in profile.joints]
        for topic, kind, qos in (
                ("/clock", Clock, 10), ("/joint_states", JointState, 10), ("/instruction", String, self.latched)):
            self.out[topic] = self.create_publisher(kind, topic, qos)
        if profile.max_linear_m_s:
            for topic, kind in (("/odom", Odometry), ("/scan", LaserScan), ("/points", PointCloud2), ("/imu/data", Imu)):
                self.out[topic] = self.create_publisher(kind, topic, 5)
            self.create_subscription(Twist, "/cmd_vel", self.drive, 1, callback_group=self.group)
        if self.arm:
            self.out["arm"] = self.create_publisher(
                JointTrajectoryControllerState, "/arm_controller/controller_state", 10)
            self.out["semantic"] = self.create_publisher(String, "/robot_description_semantic", self.latched)
            self.out["semantic"].publish(String(data=hello.srdf))
            self.serve("/arm_controller/follow_joint_trajectory", FollowJointTrajectory, self.follow)
        if profile.max_width_m:
            self.out["gripper"] = self.create_publisher(JointState, "/gripper_controller/joint_states", 10)
            self.serve("/gripper_controller/gripper_cmd", GripperCommand, self.grip)
        for device, joints in EXTRA.items():
            if set(joints) <= set(hello.urdf_joints):
                self.serve(f"/{device}_controller/follow_joint_trajectory", FollowJointTrajectory,
                           lambda goal, device=device: self.pose(goal, device))
        self.get_logger().info(f"{profile.robot} is ready")

    def describe(self, urdf):
        """robot_state_publisher turns the description and the joint states into transforms."""
        self.files = tempfile.TemporaryDirectory()
        parameters = Path(self.files.name)/"description.yaml"
        parameters.write_text(json.dumps({"/**": {"ros__parameters": dict(
            robot_description=urdf, use_sim_time=True)}}), encoding="utf-8")
        self.describer = subprocess.Popen([
            "ros2", "run", "robot_state_publisher", "robot_state_publisher", "--ros-args", "--params-file",
            str(parameters)])

    def publish(self, packet):
        tick = packet.header.sim_tick
        now, seen = convert.stamp(tick), packet.sensors
        self.out["/clock"].publish(Clock(clock=now))
        for e in packet.events:
            self.out["/instruction"].publish(String(data=json.dumps(dict(
                event_id=e.event_id, op=e.op, task=e.task, revision=e.revision, text=e.text), ensure_ascii=False)))
        if packet.HasField("sensors"):
            taken = convert.stamp(seen.capture_tick)
            self.out["/joint_states"].publish(convert.joint_state(taken, list(self.hello.urdf_joints), seen))
            if "arm" in self.out:
                self.out["arm"].publish(convert.controller_state(taken, self.arm, seen, self.velocities(seen)))
            if "gripper" in self.out:
                opening = JointState(name=["opening"], position=[seen.width_m])
                opening.header.stamp = taken
                self.out["gripper"].publish(opening)
            if seen.HasField("odometry"):
                self.publish_base(taken, seen)
            if seen.HasField("gnss"):
                self.send("/gnss/fix", NavSatFix, convert.fix(taken, seen.gnss))
            for image in seen.images:
                if image.valid:
                    name = image.calibration.name.replace("_camera", "")
                    color, depth, info = convert.pictures(taken, image)
                    if image.calibration.frame == "world" and not self.hello.profile.max_linear_m_s:  # base and world agree
                        self.moving.sendTransform(convert.camera_place(taken, image.calibration))
                    self.send(f"/camera/{name}/color/image_raw", Image, color)
                    self.send(f"/camera/{name}/depth/image_raw", Image, depth)
                    self.send(f"/camera/{name}/color/camera_info", CameraInfo, info, self.latched)
        with self.changed:
            self.tick = tick
            if packet.HasField("sensors"):
                self.frame = seen
            self.receipts.update({r.id: r for r in packet.receipts})
            self.changed.notify_all()

    def send(self, topic, kind, message, qos=5):
        if topic not in self.out:
            self.out[topic] = self.create_publisher(kind, topic, qos)
        self.out[topic].publish(message)

    def publish_base(self, now, seen):
        base, height = seen.odometry, self.hello.base_height_m
        self.out["/odom"].publish(convert.odometry(now, base))
        self.moving.sendTransform([
            convert.transform(now, "odom", "base_footprint", (base.x_m, base.y_m, base.z_m),
                              convert.quaternion(0, 0, base.yaw_rad)),
            convert.transform(now, "base_footprint", "base_link", (0, 0, height),
                              convert.quaternion(base.roll_rad, base.pitch_rad, 0))])
        mounts = [convert.transform(now, "base_link", "imu_link", (0, 0, 0)),
                  convert.transform(now, "base_link", "gnss_link", (0, 0, ANTENNA))]
        if seen.HasField("scan"):
            x, y, z = seen.scan.xyz_m
            mounts.append(convert.transform(now, "base_footprint", "laser", (x, y, z+height)) if seen.scan.leveled else
                          convert.transform(now, "base_link", "laser", (x, y, z)))
        if seen.HasField("points"):
            mounts.append(convert.transform(now, "base_link", "lidar", seen.points.xyz_m))
        if self.frame is None:
            self.still.sendTransform(mounts)
        if seen.HasField("scan"):
            self.out["/scan"].publish(convert.laser_scan(now, seen.scan))
        if seen.HasField("points"):
            self.out["/points"].publish(convert.points(now, seen.points))
        if seen.HasField("imu"):
            self.out["/imu/data"].publish(convert.imu(now, seen.imu))

    # Commands

    def command(self, lasts, **target):
        """Queue a command for the next answer and return its id."""
        with self.changed:
            name = f"ros{next(self.number)}"
            self.commands.append(pb.Command(id=name, target_tick=self.tick, expiry_tick=self.tick+lasts, **target))
            return name

    def drive(self, twist):
        profile = self.hello.profile
        linear = float(np.clip(twist.linear.x, -profile.max_linear_m_s, profile.max_linear_m_s))
        angular = float(np.clip(twist.angular.z, -profile.max_angular_rad_s, profile.max_angular_rad_s))
        with self.changed:  # Only the newest velocity counts.
            self.commands[:] = [c for c in self.commands if c.WhichOneof("target") != "base"]
        self.command(HOLD, base=pb.Twist(linear_m_s=linear, angular_rad_s=angular, lateral_m_s=twist.linear.y))

    def serve(self, name, kind, execute):
        ActionServer(self, kind, name, execute, callback_group=self.group,
                     goal_callback=lambda _: GoalResponse.ACCEPT, cancel_callback=lambda _: CancelResponse.ACCEPT)

    def wait(self, name, goal, ticks, done):
        """Until `done` holds for the newest sensor frame. Returns None then, else the reason why it did not."""
        with self.changed:
            self.changed.wait_for(lambda: name in self.receipts and self.receipts[name].state != "accepted"
                                  or self.finished)
            if self.finished:
                return "the episode is over"
            if self.receipts[name].state != "applied":
                return f"{self.receipts[name].state}: {self.receipts[name].reason}"
            end = self.tick+ticks
            while not done(self.frame):
                if self.finished or self.tick > end:
                    return "not there in time"
                if goal.is_cancel_requested:
                    return "canceled"
                self.changed.wait(1)

    def finish(self, goal, problem):
        if problem == "canceled":
            goal.canceled()
        elif problem:
            self.get_logger().warning(problem)
            goal.abort()
        else:
            goal.succeed()

    def velocities(self, seen):
        order = list(self.hello.urdf_joints)
        return [seen.joint_velocity[order.index(n)] for n in self.arm]

    def positions(self, names):
        order = list(self.hello.urdf_joints)
        return np.array([self.frame.joint_position[order.index(n)] for n in names])

    def follow(self, goal):
        result = FollowJointTrajectory.Result()
        try:
            path, times = convert.sample(goal.request.trajectory, self.arm, list(self.frame.position_rad))
        except (ValueError, IndexError) as error:
            result.error_code, result.error_string = result.INVALID_GOAL, str(error)
            goal.abort()
            return result
        ticks = round(1000*times[-1])
        name = self.command(ticks+5000, trajectory=pb.Trajectory(position_rad=path.ravel(), time_s=times))
        with self.changed:
            begin = self.tick
        problem = self.wait(name, goal, ticks+3000, lambda f: self.tick >= begin+ticks and bool(
            np.abs(np.subtract(f.position_rad, path[-1])).max() < .02))
        if problem == "canceled":  # Hold where the arm is now.
            self.command(5000, joints=pb.JointTarget(position_rad=self.frame.position_rad, speed_rad_s=.5))
        self.finish(goal, problem)
        result.error_code, result.error_string = (result.GOAL_TOLERANCE_VIOLATED, problem) if problem else (0, "")
        return result

    def pose(self, goal, device):
        result, target = FollowJointTrajectory.Result(), goal.request.trajectory
        names = EXTRA[device]
        try:
            q = [target.points[-1].positions[target.joint_names.index(n)] for n in names]
        except (ValueError, IndexError) as error:
            result.error_code, result.error_string = result.INVALID_GOAL, str(error)
            goal.abort()
            return result
        name = self.command(1000, **{device: pb.Posture(position=q)})
        problem = self.wait(name, goal, 10000, lambda f: bool(np.abs(self.positions(names)-q).max() < .02))
        self.finish(goal, problem)
        result.error_code, result.error_string = (result.GOAL_TOLERANCE_VIOLATED, problem) if problem else (0, "")
        return result

    def grip(self, goal):
        """`position` is the opening between the fingers in meters, and `max_effort` the force on each in newtons."""
        wanted, profile = goal.request.command, self.hello.profile
        width = float(np.clip(wanted.position, 0, profile.max_width_m))
        name = self.command(1000, gripper=pb.Gripper(
            width_m=width, force_n=min(wanted.max_effort or 20., profile.max_force_n)))
        last = []

        def rests(frame):
            last.append((self.tick, frame.width_m))
            old = next((w for t, w in last if t > self.tick-300), None)
            return abs(frame.width_m-width) < .002 or self.tick-last[0][0] > 400 and abs(frame.width_m-old) < 2e-4

        problem = self.wait(name, goal, 5000, rests)
        self.finish(goal, problem)
        opening = self.frame.width_m
        there = abs(opening-width) < .002
        return GripperCommand.Result(position=opening, reached_goal=there, stalled=not there)


def main():
    rclpy.init()
    node = Bridge()
    failure = []

    def stream():
        try:
            node.run()
        except Exception as error:
            failure.append(error)
            node.get_logger().error(str(error))
        finally:
            rclpy.try_shutdown()

    Thread(target=stream, daemon=True).start()
    executor = MultiThreadedExecutor(8)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node.describer:
            node.describer.terminate()
    return 1 if failure else 0


if __name__ == "__main__":
    sys.exit(main())
