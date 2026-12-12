"""Write home-pose calibration as JSON-compatible YAML."""
import json
from pathlib import Path

from embodiedosworld.robots import ROBOTS
from embodiedosworld.sdk import Simulation


if __name__ == "__main__":
    folder = Path("calibration")
    folder.mkdir(exist_ok=True)
    for name, robot in ROBOTS.items():
        with Simulation(name) as sim:
            info = {"base": robot.base, "home": robot.home}
            for camera in (sim.camera, sim.wrist):
                info[camera.name] = {
                    "resolution": [camera.width, camera.height],
                    "K": camera.K.tolist(),
                    "distortion": camera.distortion.tolist(),
                    "T_base_camera": camera.T_base_camera.tolist(),
                    "T_world_camera": camera.T_world_camera.tolist(),
                }
            path = folder / f"{name}.yaml"
            path.write_text(json.dumps(info, indent=2) + "\n")
            print(path)
