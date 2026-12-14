# Build from the root of the repository: docker build -f ros2/Dockerfile -t embodiedosworld-ros2 .
ARG BASE=ros:humble-ros-base
FROM ${BASE}
SHELL ["/bin/bash", "-c"]
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip python3-numpy \
      ros-${ROS_DISTRO}-control-msgs ros-${ROS_DISTRO}-robot-state-publisher ros-${ROS_DISTRO}-tf2-ros \
      ros-${ROS_DISTRO}-rmw-cyclonedds-cpp && rm -rf /var/lib/apt/lists/*
RUN PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install --no-cache-dir "grpcio>=1.86" "grpcio-tools>=1.86"
COPY src/embodiedosworld/connect/world.proto /eow/src/embodiedosworld/connect/
COPY ros2 /eow/ros2
RUN source /opt/ros/${ROS_DISTRO}/setup.bash && cd /eow/ros2 && colcon build
CMD ["bash", "-c", "source /eow/ros2/install/setup.bash && exec ros2 launch embodiedosworld_ros2 bridge.launch.py"]
