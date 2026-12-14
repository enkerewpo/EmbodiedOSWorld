from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ARGUMENTS = dict(
    address=("localhost:50051", "where `eow serve` listens"),
    rate=("1.0", "simulated seconds per second, at most"),
    cameras=("['']", "cameras to add to the default ones, such as ['head_camera']"))


def generate_launch_description():
    return LaunchDescription([
        *(DeclareLaunchArgument(name, default_value=default, description=text)
          for name, (default, text) in ARGUMENTS.items()),
        Node(package="embodiedosworld_ros2", executable="bridge", output="screen",
             parameters=[{name: LaunchConfiguration(name) for name in ARGUMENTS}])])
