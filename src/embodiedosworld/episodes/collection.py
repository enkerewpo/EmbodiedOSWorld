"""Private, tick-aligned training recordings. Only complete runs have episode.json."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from ..rendering.export import Exporter


def sample_tick(index, hz, fps):
    """Nearest physical tick to index/fps, without accumulating rounding error."""
    if type(fps) is not int or not 0 < fps <= hz:
        raise ValueError("fps must be a positive integer up to physics_hz")
    return (index * hz + fps // 2) // fps


class Collection:
    """Observe a transition after dispatch and trajectory interpolation, before mj_step."""

    def __init__(self, root, hw, checker, fps, source, privileged=False, task=None):
        self.root, self.hw, self.checker = Path(root), hw, checker
        self.sim, self.cfg = hw.sim, checker.cfg
        if not (self.sim.arm and self.sim.gripper):
            raise ValueError("Training recordings need a robot with an arm and a gripper")
        self.next_tick = sample_tick(0, self.cfg["physics_hz"], fps)
        self.tick = 0
        self.frame = None
        self.rows = defaultdict(list)
        self.replay = None
        self.instructions = {e["seq"]: e.get("text", "") for e in self.cfg["events"]}
        self.meta = dict(
            schema="recording.v1", source=source, fps=fps, privileged=privileged,
            robot=self.cfg["robot"], seed=self.cfg["seed"], config=self.cfg,
            config_sha256=sha256(json.dumps(self.cfg, sort_keys=True, separators=(",", ":"),
                                            allow_nan=False).encode()).hexdigest(),
            task=task or self.cfg["instance"].split("/", 1)[1],
            cameras=[c.name for c in hw.cameras], joints=list(self.sim.robot.joints))

    def __enter__(self):
        if self.sim.before_step is not None:
            raise RuntimeError("A transition observer is already attached")
        self.root.mkdir(parents=True, exist_ok=False)
        (self.root / "frames").mkdir()
        if self.meta["privileged"]:
            self.replay = Exporter(self.sim.model, self.root / "privileged")
        self.sim.before_step = self.sample
        return self

    def __exit__(self, *exc):
        self.sim.before_step = None
        if self.replay:
            self.replay.close()

    def _images(self, tick):
        images, masks = {}, {}
        replaced = self.hw.replaced(
            e for e in self.cfg["events"]
            if e["op"] == "fault" and e["tick"] <= tick < e["until_tick"])
        cached = {}
        if self.frame is not None and self.frame.capture_tick == tick:
            cached = {im.calibration.name: im for im in self.frame.images}
        cached.update(replaced)
        for cam in self.hw.cameras:
            name = cam.name
            h, w = cam.height, cam.width
            valid = name not in replaced or replaced[name] is not None
            if not valid:
                rgb, depth = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.float32)
            elif name in cached:
                image = cached[name]
                rgb = np.frombuffer(image.rgb8, np.uint8).reshape(h, w, 3)
                depth = np.frombuffer(image.depth_f32_le, "<f4").reshape(h, w)
            else:
                rgb, depth = cam.render(), cam.render(depth=True)
            images.update({name + "_rgb": rgb, name + "_depth": depth,
                           name + "_valid": valid, name + "_K": cam.K,
                           name + "_T_world_camera": cam.T_world_camera})
            if self.replay and name not in replaced:
                renderer = self.sim._renderer.classic
                renderer.update_scene(self.sim.data, camera=name)
                renderer.enable_segmentation_rendering()
                try:
                    masks[name] = renderer.render()
                finally:
                    renderer.disable_segmentation_rendering()
        index = len(self.rows["tick"])
        np.savez(self.root / "frames" / f"{index:06d}.npz", **images)
        if self.replay:
            self.replay.record(self.sim.data, tick, liquid=self.sim.liquid)
            np.savez_compressed(self.root / "privileged" / f"{index:06d}.npz", **masks)

    def sample(self):
        tick = self.tick
        self.tick += 1
        if tick != self.next_tick:
            return
        self.next_tick = sample_tick(len(self.rows["tick"])+1, self.cfg["physics_hz"], self.meta["fps"])
        self._images(tick)
        sim = self.sim
        data, arm, grip = sim.data, sim.arm, sim.gripper
        base = data.body(sim.robot.base)
        twist = sim.base.velocity[:2] if sim.base else [0., 0.]
        width, force = grip.target or (grip.max_width, 0.)
        tcp = arm.tcp_target
        active = list(self.checker.active.values())
        atoms = [x for r in active for x in r["predicates"].values()]
        row = dict(
            tick=tick, q=arm.get_joint_positions(), dq=arm.get_joint_velocities(),
            gripper=[grip.get_width()], odometry=self.hw.odometry() if sim.base else np.zeros(3),
            tcp=np.concatenate(arm.get_tcp_pose()), base=np.r_[base.xpos, base.xquat],
            action=np.r_[arm.get_joint_commands(), width, twist], ctrl=data.ctrl.copy(),
            gripper_force=force, gripper_valid=grip.target is not None,
            joint_target=arm.joint_target, tcp_valid=tcp is not None,
            tcp_target=tcp if tcp is not None else np.zeros(7),
            instruction="\n".join(self.instructions[r["seq"]] for r in active),
            revisions=json.dumps({r["task"]: r["rev"] for r in active}),
            progress=sum(atoms)/len(atoms) if atoms else np.nan)
        for key, value in row.items():
            self.rows[key].append(value)

    def finish(self, verdict):
        if self.replay:
            self.replay.close()
            self.replay = None
        if not self.rows:
            return
        np.savez(self.root / "samples.npz", **self.rows)
        self.meta.update(frames=len(self.rows["tick"]), verdict=verdict, success=verdict["success"])
        path = self.root / "episode.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.meta, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        temp.replace(path)
