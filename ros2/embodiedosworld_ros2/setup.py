from setuptools import setup

NAME = "embodiedosworld_ros2"
setup(
    name=NAME,
    version="0.2.0",
    packages=[NAME],
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{NAME}"]),
        (f"share/{NAME}", ["package.xml"]),
        (f"share/{NAME}/launch", ["launch/bridge.launch.py"]),
        # The bridge reads the protocol at run time, so it always matches the checkout that it was built from.
        (f"share/{NAME}/proto/embodiedosworld/connect", ["../../src/embodiedosworld/connect/world.proto"]),
    ],
    entry_points={"console_scripts": [f"bridge = {NAME}.bridge:main"]},
)
