"""Trusted single-instruction worker. Only World.call crosses the robot boundary."""

import base64
import io
import json
import math
from pathlib import Path
import sys

import imageio_ffmpeg
import mujoco as mj
import numpy as np
from PIL import Image

from embodiedosworld.camera import Camera
from embodiedosworld.episodes.episode import scene_options
from embodiedosworld.episodes.hardware import _pose_message, pb
from embodiedosworld.episodes.record import settle
from embodiedosworld.sdk import Simulation

# The known-answer scripts import each other by file name.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import check_tasks as suite
    import reference_fridge
finally:
    sys.path.pop(0)


TASKS = {
    "stow_bottle": "Put the capped bottle upright inside the refrigerator. Release it and close the door.",
    "pour_water": "Pour at least 80% of the water from the orange cup into the blue bowl. "
                  "Leave the bowl upright on the table and release it.",
    "showcase_stack": "Stack the two white cups with colored interiors on the table in either order. "
                      "Leave both upright and release them.",
}
_AUX = {"head": {"pan_rad": "head_1_joint", "tilt_rad": "head_2_joint"},
        "torso": {"height_m": "torso_lift_joint"}}


def _png(array):
    stream = io.BytesIO()
    Image.fromarray(array).save(stream, format="PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


class World:
    """Run a single lockstep episode. The caller owns the private output directory."""

    def __init__(self, task, out: Path, robot="panda"):
        if task not in TASKS or robot not in suite.ROBOTS:
            raise ValueError("Unknown task or robot")
        self.task, self.robot, self.out = task, robot, Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        case = suite.Case(task, robot)
        cfg = suite.modeled_episode(suite.episode(case))
        self.scene = scene_options(cfg)
        if self.scene["kitchen"] != "modeled":
            raise RuntimeError("Wrong kitchen")
        (self.out / "scene.json").write_text(json.dumps(dict(**self.scene, seed=cfg["seed"]), indent=2))
        # Give closed-loop policies room to observe, correct and retry.
        self.end_tick = cfg["end_tick"] = 90_000 if task == "stow_bottle" else 60_000
        self.sim = sim = Simulation(robot, **self.scene)
        try:
            if task == "stow_bottle":
                reference_fridge.setup(sim)
            settle(sim, cfg)
            self.cameras = {"external": suite.observer(sim, task), "wrist": sim.wrist}
            self.actions = {"tcp": {"xyz_m": 3, "wxyz": 4, "speed_m_s": 0},
                            "joints": {"position_rad": 7, "speed_rad_s": 0},
                            "gripper": {"width_m": 0, "force_n": 0}}
            if sim.base:
                self.cameras["head"] = Camera(sim, "head_camera")
                self.actions["base"] = {"linear_m_s": 0, "angular_rad_s": 0}
                for kind, fields in _AUX.items():
                    self.actions[kind] = dict.fromkeys(fields, 0)
            self._frames = []
            self._trial = suite.Trial(sim, case, cfg, self._record)
            self._trial.sample()
            sim.on_step = self._trial.sample
            self._log = (self.out / "actions.jsonl").open("w", buffering=1)
        except BaseException:
            sim.close()
            raise
        self._target_width = sim.gripper.max_width
        self._verdict = None
        self.prompt = (
            f"{TASKS[task]} Robot {robot}. Use state for limits and action fields. "
            "Positions are meters in the current robot base frame. TCP orientation is a unit "
            "quaternion [w,x,y,z] in that frame. TCP local Y is the jaw opening axis and local +Z the approach direction. "
            "T_base_camera maps OpenCV camera coordinates (right, down, forward) into the TCP "
            "command frame. Actions start immediately and replace the target for that device. "
            f"Only wait advances time (1 ms per tick, budget {self.end_tick} ticks). "
            "Finishing allows up to 250 ms for settling. Hold the goal for the final 200 ms."
        )

    @property
    def tick(self):
        return self._trial.tick

    def _state(self):
        sim = self.sim
        hw = self._trial.hw
        pose = _pose_message(sim)
        profile = hw.hello.profile
        result = dict(
            robot=self.robot, cameras=list(self.cameras),
            actions={kind: list(fields) for kind, fields in self.actions.items()},
            position_rad=sim.arm.get_joint_positions().tolist(),
            velocity_rad_s=sim.data.qvel[hw.dofs].tolist(),
            limits_rad=[list(bounds) for bounds in sim.robot.limits],
            xyz_m=list(pose.xyz_m), wxyz=list(pose.wxyz),
            width_m=sim.gripper.get_width(), target_width_m=self._target_width,
            max_width_m=profile.max_width_m, max_force_n=profile.max_force_n,
            speed_rad_s_range=[profile.min_joint_speed_rad_s, profile.max_joint_speed_rad_s],
            speed_m_s_range=[profile.min_tcp_speed_m_s, profile.max_tcp_speed_m_s],
        )
        if sim.base:
            def measured(kind):
                return [float(sim.data.joint(j).qpos[0]) for j in _AUX[kind].values()]
            result.update(odometry_xy_yaw=sim.base.get_odometry().tolist(),
                          max_linear_m_s=profile.max_linear_m_s,
                          max_angular_rad_s=profile.max_angular_rad_s,
                          head_rad=measured("head"), torso_m=measured("torso")[0],
                          aux_limits={field: sim.model.joint(j).range.tolist()
                                      for fields in _AUX.values() for field, j in fields.items()})
        return result

    def _camera(self, name):
        if type(name) is not str or name not in self.cameras:
            raise ValueError("Unknown camera")
        camera = self.cameras[name]
        rgb, depth, k, _ = camera.capture()
        mm = np.clip(np.rint(depth * 1000), 0, 65535).astype("uint16")
        return dict(name=name, size=[camera.width, camera.height], K=k.tolist(),
                    T_base_camera=camera.T_base_camera.tolist(), distortion=camera.distortion.tolist(),
                    rgb_png=_png(rgb), depth_png=_png(mm))

    def _action(self, kind, **args):
        fields = self.actions.get(kind) if type(kind) is str else None
        if not fields or args.keys() != fields.keys():
            raise ValueError("Unknown action or incorrect fields")
        for field, size in fields.items():
            value = args[field]
            if size:
                if type(value) is not list or len(value) != size or not all(map(_number, value)):
                    raise ValueError("Invalid vector")
            elif not _number(value):
                raise ValueError("Expected finite number")
        if kind in _AUX:
            # Validate the complete request before changing either head actuator.
            for field, joint in _AUX[kind].items():
                lo, hi = self.sim.model.joint(joint).range
                if not lo <= args[field] <= hi:
                    raise ValueError("Joint out of range")
            for field, joint in _AUX[kind].items():
                self.sim.data.actuator(joint + "_position").ctrl[0] = args[field]
        else:
            hw = self._trial.hw
            cmd = pb.Command(id=str(len(hw.seen)), target_tick=self.tick, expiry_tick=self.end_tick)
            if kind == "tcp":
                speed = args.pop("speed_m_s")
                cmd.tcp.CopyFrom(pb.TcpTarget(pose=pb.Pose(**args), speed_m_s=speed))
            else:
                cls = {"joints": pb.JointTarget, "gripper": pb.Gripper, "base": pb.Twist}[kind]
                getattr(cmd, kind).CopyFrom(cls(**args))
            hw.submit(cmd, self.tick, [])
            hw.apply(self.tick)
            receipt = hw.receipts[-1]
            if receipt.state != "applied":
                raise ValueError(receipt.reason)
            if kind == "gripper":
                self._target_width = args["width_m"]
        return {"status": "applied"}

    def call(self, method: str, params: dict):
        if self._verdict is not None or type(params) is not dict:
            raise ValueError("Closed trial or invalid parameters")
        start = self.tick
        try:
            if method == "state" and not params:
                result = self._state()
            elif method == "camera" and params.keys() == {"name"}:
                result = self._camera(params["name"])
            elif method == "action" and self.tick < self.end_tick and "kind" in params:
                result = self._action(**params)
            elif method == "wait" and params.keys() == {"ticks"}:
                ticks = params["ticks"]
                if type(ticks) is not int or not 0 < ticks <= self.end_tick - self.tick:
                    raise ValueError("Invalid wait duration")
                self.sim.step(ticks)
                result = {}
            else:
                raise ValueError("Unsupported request or exhausted tick budget")
        except (OverflowError, TypeError) as exc:
            raise ValueError("Invalid request") from exc
        result.update(tick=self.tick, end_tick=self.end_tick)
        entry = dict(tick=start, method=method, params=params, end=self.tick)
        self._log.write(json.dumps(entry, allow_nan=False) + "\n")
        return result

    def _record(self, tick):
        if tick % 100 == 0:
            self._frames.append((tick, self.sim.data.qpos.copy()))

    def _video(self):
        # Use actual sampled poses, including the final frame, without advancing physics.
        if self._frames[-1][0] != self.tick:
            self._frames.append((self.tick, self.sim.data.qpos.copy()))
        frames = np.linspace(0, len(self._frames) - 1, min(len(self._frames), 60), dtype=int)
        camera = self.cameras["external"]
        writer = imageio_ffmpeg.write_frames(str(self.out / "trial.mp4"), (camera.width, camera.height),
                                            fps=10, codec="libx264", output_params=["-threads", "1"])
        writer.send(None)
        try:
            for index in frames:
                self.sim.data.qpos[:] = self._frames[index][1]
                mj.mj_forward(self.sim.model, self.sim.data)
                writer.send(camera.render().tobytes())
        finally:
            writer.close()
        return [self._frames[i][0] for i in frames]

    def finish(self):
        if self._verdict is not None:
            return self._verdict
        try:
            self.sim.step(min(250, self.end_tick - self.tick))
            if self.sim.data.warning.number.any():
                raise RuntimeError("Simulation warning")
            verdict = self._trial.checker.verdict()
            verdict.update(kitchen=self.scene["kitchen"], task=self.task, robot=self.robot, end_tick=self.tick,
                           budget_ticks=self.end_tick, hold_ticks=200, video="trial.mp4",
                           frame_ticks=self._video())
            (self.out / "verdict.json").write_text(json.dumps(verdict, indent=2, allow_nan=False) + "\n")
            self._verdict = verdict
            return verdict
        finally:
            self.sim.on_step = None
            self._log.close()
            self.sim.close()
