"""Run one contact-driven kitchen demonstration and record its checker verdict."""
import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from embodiedosworld.episodes.episode import Checker
from embodiedosworld.simulation import Simulation

_TASKS = Path(__file__).resolve().parents[1] / "tasks"
_SOURCE = {"pick": "mug", "pour": "glass", "stack": "cup"}


def _camera(sim, task, name):
    """Frame the work surface for this take, retaining the wide view on request."""
    if name == "wide":
        return "external"
    if name != "external":
        return name
    # Keep the pouring stream in profile. During the other actions look across
    # the handle and both fingers, with the kitchen behind the robot.
    if task == "pour":
        target, offset, fovy = [0, .135, .14], [.90, -.49, .39], 29
        if sim.base is not None:
            # TIAGo tilts from the far side. Look past the wrist to see both
            # the glass wall and the stream entering the bowl.
            offset, fovy = [.62, .54, .43], 32
    elif task == "pick":
        target, offset, fovy = [0, -.15, .14], [.47, -.84, .43], 24
    else:
        target, offset, fovy = [-.12, -.08, .145], [.50, -.88, .49], 27
    eye = np.array(offset)
    right = np.cross([0, 0, 1], eye)
    right /= np.linalg.norm(right)
    backward = eye / np.linalg.norm(eye)
    basis = np.column_stack((right, np.cross(backward, right), backward))
    cam = sim.model.camera(name)
    cam.pos[:] = np.array(sim.robot.station) + target + eye
    cam.fovy[0] = fovy
    mj.mju_mat2Quat(cam.quat, basis.ravel())
    mj.mj_forward(sim.model, sim.data)
    return name


def _rotate(quat, axis, degrees):
    half = np.deg2rad(degrees) / 2
    rotation = np.zeros(4)
    rotation[0], rotation[axis+1] = np.cos(half), np.sin(half)
    result = np.empty(4)
    mj.mju_mulQuat(result, rotation, quat)
    return result


def _perform(sim, task, mark, *, reverse_stack=False, rest_ticks=800):
    # Align the opening with world X, clear of the mug handle and pouring lip.
    mobile = sim.base is not None
    arm = sim.arm
    quat = arm.get_tcp_pose()[1]
    if mobile:
        quat = _rotate(quat, 2, 90)
    source = sim.data.body("cup2" if reverse_stack else _SOURCE[task]).xpos.copy()
    arm.move_tcp(source + [0, 0, .16], quat, speed=.32)
    arm.move_tcp(source + [0, 0, .046], quat, speed=.32)
    sim.gripper.close(18)
    mark("grasp")
    arm.move_tcp(source + [0, 0, .195], quat, speed=.28)
    mark("lift")
    if task == "pour":
        # Use the opposite side of the bowl on TIAGo to stay within wrist limits.
        side = 1 if mobile else -1
        target = sim.data.body("bowl").xpos + [0, side*.081, .212]
        arm.move_tcp(target, quat, speed=.28)
        mark("above_bowl")
        for angle in (85, 113):
            arm.move_tcp(target, _rotate(quat, 0, side*angle))
            mark(f"tilt_{angle}")
    elif task == "stack":
        base = sim.data.body("cup" if reverse_stack else "cup2").xpos.copy()
        arm.move_tcp(base + [0, 0, .195], quat, speed=.28)
        # Release just above the 82 mm rim. Leave the stack free to settle.
        arm.move_tcp(base + [0, 0, .130], quat, speed=.14)
        sim.gripper.open()
        mark("release")
        arm.move_tcp(base + [0, 0, .23], quat, speed=.28)
    sim.step(rest_ticks)


def _visual_meshes(model, name):
    """Visual vertices and triangle edges in body coordinates."""
    body = model.body(name)
    for i in range(body.geomadr[0], body.geomadr[0] + body.geomnum[0]):
        geom = model.geom(i)
        if geom.type[0] != mj.mjtGeom.mjGEOM_MESH or geom.contype[0] or geom.conaffinity[0]:
            continue
        mesh = model.mesh(geom.dataid[0])
        vertices = model.mesh_vert[mesh.vertadr[0]:mesh.vertadr[0]+mesh.vertnum[0]]
        faces = model.mesh_face[mesh.faceadr[0]:mesh.faceadr[0]+mesh.facenum[0]]
        rotation = np.empty(9)
        mj.mju_quat2Mat(rotation, geom.quat)
        vertices = vertices @ rotation.reshape(3, 3).T + geom.pos
        edges = np.vstack((faces[:, :2], faces[:, 1:], faces[:, [2, 0]]))
        yield vertices, np.unique(np.sort(edges, axis=1), axis=0).T


def _nearest(x, z, edges, low, high):
    """Minimum signed jaw-axis distance after clipping every triangle to [low, high]."""
    distance = x[(z >= low) & (z <= high)].min(initial=np.inf)
    # The extrema are original vertices or intersections with either clipping
    # plane. A vertex-only test would miss triangles straddling the rim.
    a, b = edges
    for plane in (low, high):
        below = z < plane
        if below.all() or not below.any():
            continue
        hit = below[a] != below[b]
        i, j = a[hit], b[hit]
        t = (plane - z[i]) / (z[j] - z[i])
        distance = min(distance, (x[i] + t*(x[j]-x[i])).min(initial=np.inf))
    return distance


class _GlassClearance:
    """Lower bound on visual separation from a cylinder enclosing the visible glass."""
    def __init__(self, sim):
        self.glass = sim.data.body("glass")
        self.fingers = [(sim.data.body(name), list(_visual_meshes(sim.model, name)))
                        for name in sim.robot.gripper]
        if not all(meshes for _, meshes in self.fingers):
            raise RuntimeError("Cannot measure finger clearance without visual meshes")
        glass = np.vstack([v for v, _ in _visual_meshes(sim.model, "glass")])
        self.low, self.high = glass[:, 2].min(), glass[:, 2].max()
        self.radius = np.linalg.norm(glass[:, :2], axis=1).max()

    def measure(self):
        vertical = self.glass.xmat.reshape(3, 3)[:, 2]
        jaw = self.fingers[0][0].xpos - self.fingers[1][0].xpos
        jaw -= vertical * (jaw @ vertical)
        jaw /= np.linalg.norm(jaw)
        distance = np.inf
        for finger, meshes in self.fingers:
            offset = finger.xpos - self.glass.xpos
            rotation = finger.xmat.reshape(3, 3)
            for vertices, edges in meshes:
                x = vertices @ (rotation.T @ jaw) + offset @ jaw
                z = vertices @ (rotation.T @ vertical) + offset @ vertical
                distance = min(distance, _nearest(x, z, edges, self.low, self.high))
            jaw = -jaw
        return float(distance - self.radius)


def run(sim, task, recorder=None, video_ticks=40):
    """Start from a fresh simulation, settle it and evaluate each physics tick."""
    sim.step(250)
    goal = {"for": f"{task}@1", "final": f"showcase_{task}.bddl", "hold_ticks": 200}
    checker = Checker(sim, {"checks": [goal], "task_ack_limit_ticks": 150}, _TASKS)
    checker.event(dict(seq=1, tick=0, op="add", task=task, rev=1))
    checker.ack(1, 0)
    tick = 0
    stages = {}
    glass = _GlassClearance(sim) if task == "pour" else None
    clearance = frame_clearance = np.inf
    source_id = sim.model.body(_SOURCE[task]).id
    fingers = np.zeros(sim.model.nbody, dtype=bool)
    for name in sim.robot.gripper:
        fingers[sim.model.body(name).id] = True
    overlap = 0.

    def sample():
        nonlocal tick, overlap, clearance, frame_clearance
        tick += 1
        mj.mj_forward(sim.model, sim.data)
        checker.sample(tick)
        contacts = sim.data.contact
        a, b = sim.model.geom_bodyid[contacts.geom].T
        grip = ((a == source_id) & fingers[b]) | ((b == source_id) & fingers[a])
        overlap = max(overlap, -contacts.dist[grip].min(initial=0.))
        if glass:
            gap = glass.measure()
            clearance = min(clearance, gap)
            if tick % video_ticks == 0:
                frame_clearance = min(frame_clearance, gap)
        if recorder and tick % video_ticks == 0:
            recorder.sample(tick)

    if recorder:
        recorder.sample(0)
    sim.on_step = sample
    try:
        _perform(sim, task, lambda name: stages.update({name: tick}))
    finally:
        sim.on_step = None
    verdict = checker.verdict()
    verdict.update(stage_ticks=stages, end_tick=tick,
                   max_finger_overlap_mm=float(1000 * overlap))
    if np.isfinite(clearance):
        verdict["min_glass_clearance_mm"] = 1000 * clearance
    if np.isfinite(frame_clearance):
        verdict["min_frame_clearance_mm"] = 1000 * frame_clearance
    return verdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robot", required=True, choices=("panda", "tiago"))
    parser.add_argument("--task", required=True, choices=_SOURCE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kitchen", choices=("real", "modeled"), default="real")
    parser.add_argument("--camera", default="external",
                        help="external (close-up), wide (original external) or a named camera")
    parser.add_argument("--hd", action="store_true",
                        help="Require Filament and record a 1280x720 observer stream")
    parser.add_argument("--video-ticks", type=int, default=40)
    parser.add_argument("--particles", type=int, default=1024)
    parser.add_argument("--backend", choices=("auto", "cpu", "cuda"), default="auto")
    args = parser.parse_args()
    if args.video_ticks < 1:
        parser.error("--video-ticks must be positive")
    from embodiedosworld.episodes.record import ShowcaseRecorder
    liquid = None
    if args.task == "pour":
        liquid = dict(source="glass", particles=args.particles, volume_ml=80., backend=args.backend)
    with Simulation(args.robot, kitchen=args.kitchen, liquid=liquid) as sim:
        camera = _camera(sim, args.task, args.camera)
        with ShowcaseRecorder(sim, args.output, camera=camera,
                              video_ticks=args.video_ticks, hd=args.hd) as recorder:
            verdict = run(sim, args.task, recorder, args.video_ticks)
            verdict["kitchen"] = args.kitchen
            if recorder.observer is not None:
                verdict["baked"] = recorder.observer.baked
            recorder.finish(verdict)
    print(json.dumps(verdict, indent=2, allow_nan=False))
    if not verdict["success"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
