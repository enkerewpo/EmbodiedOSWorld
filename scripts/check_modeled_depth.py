"""Check the public RGB-D camera against first hits on the assembled geometry."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys

import mujoco as mj
import numpy as np
from PIL import Image

from embodiedosworld.camera import Camera, _classic
from embodiedosworld.rendering import lightmap
from embodiedosworld.rendering.studio import parts, detail
from embodiedosworld.sdk import Simulation
from scripts.render_check import aim, views


def raster_stock(draws, data, camera, near):
    """Project the final beveled stock onto the same 11-pixel grid as mj_ray.

    Clip against the near plane first. Projecting only triangles entirely in
    front would discard the room-spanning faces of the walls and floor.
    """
    T, K = camera.T_world_camera, camera.K
    width, height = len(range(6, camera.width, 11)), len(range(6, camera.height, 11))
    depth = np.full((height, width), np.inf)
    crossing = 0
    for part in draws:
        if "/fixture:" not in part.name:
            continue
        p, _, _, f = part.mesh
        rp = data.geom_xmat[part.geom].reshape(3, 3)
        local = (p @ rp.T+data.geom_xpos[part.geom]-T[:3, 3]) @ T[:3, :3]
        front = local[f, 2] >= near
        clipped = []
        for tri in local[f[front.any(axis=1) & ~front.all(axis=1)]]:
            crossing += 1
            polygon = []
            for a, b in zip(tri, np.roll(tri, -1, axis=0)):
                if a[2] >= near:
                    polygon.append(a)
                if (a[2] >= near) != (b[2] >= near):
                    polygon.append(a+(near-a[2])/(b[2]-a[2])*(b-a))
            for j in range(2, len(polygon)):
                clipped.append((polygon[0], polygon[j-1], polygon[j]))
        q = local[f[front.all(axis=1)]]
        if clipped:
            q = np.concatenate((q, np.asarray(clipped)))
        if not len(q):
            continue
        uv = ((q @ K.T)[:, :, :2]/q[:, :, 2:]-6)/11
        lo = np.maximum(np.ceil(uv.min(axis=1)).astype(int), 0)
        hi = np.minimum(np.floor(uv.max(axis=1)).astype(int), [width-1, height-1])
        for i in np.flatnonzero((lo <= hi).all(axis=1)):
            x0, y0 = lo[i]
            x1, y1 = hi[i]
            a, b, c = uv[i]
            u, v = b-a, c-a
            det = u[0]*v[1]-u[1]*v[0]
            if abs(det) < 1e-12:
                continue
            y, x = np.ogrid[y0:y1+1, x0:x1+1]
            s = ((x-a[0])*v[1]-(y-a[1])*v[0])/det
            t = ((y-a[1])*u[0]-(x-a[0])*u[1])/det
            ok = (s >= 0) & (t >= 0) & (s+t <= 1)
            z = q[i, :, 2]
            near_z = (1-s-t)/z[0]+s/z[1]+t/z[2]
            target = depth[y0:y1+1, x0:x1+1]
            target[ok] = np.minimum(target[ok], 1/near_z[ok])
    return depth, crossing


def sample(sim, camera, out, key, draws):
    m, d = sim.model, sim.data
    depth = camera.render(depth=True)
    with closing(_classic(m)) as classic:
        classic.update_scene(d, camera=camera.name)
        classic.enable_depth_rendering()
        np.testing.assert_array_equal(depth, classic.render())
    T, K = camera.T_world_camera, camera.K
    hit = np.empty(1, dtype=np.int32)
    opt = mj.MjvOption()
    near = m.vis.map.znear*m.stat.extent
    stock, crossings = raster_stock(draws, d, camera, near)
    errors, bevels = [], []
    hits, finishes = {}, {}
    misses, outliers = [], []
    for row in range(6, camera.height, 11):
        for col in range(6, camera.width, 11):
            v = T[:3, :3] @ np.array([(col-K[0, 2])/K[0, 0], (row-K[1, 2])/K[1, 1], 1])
            t = mj.mj_ray(m, d, T[:3, 3]+near*v, v, opt.geomgroup, 1, -1, hit)
            if t < 0:
                misses.append(float(depth[row, col]))
                continue
            geom = m.geom(hit[0])
            if not geom.name.startswith("fixture:"):
                continue
            name = m.body(geom.bodyid[0]).name
            key_finish = geom.name.split(":")[1]
            finishes[key_finish] = finishes.get(key_finish, 0)+1
            hits[name] = hits.get(name, 0)+1
            bevels.append(abs(float(depth[row, col])-stock[(row-6)//11, (col-6)//11]))
            if bevels[-1] > .001:
                outliers.append(dict(col=col, row=row, body=name, geom=geom.name,
                                     depth_m=float(depth[row, col]),
                                     rounded_m=float(stock[(row-6)//11, (col-6)//11])))
            errors.append(abs(float(depth[row, col])-near-t))
    pct = np.percentile(errors, [50, 95, 99, 100])*1000
    Image.fromarray(np.uint16(np.clip(depth*1000, 0, 65535))).save(out/(key+".png"))
    print(key, len(errors), hits, pct, len(misses), min(misses, default=None), flush=True)
    finite = np.asarray(bevels)[np.isfinite(bevels)]
    print("Beveled stock", np.percentile(finite, [50, 95, 99, 100])*1000, flush=True)
    return dict(rounded_mm_p50_p95_p99_max=(np.percentile(finite, [50, 95, 99, 100])*1000).tolist(),
                rounded_missing=len(errors)-len(finite), rounded_over_5mm=int((finite > .005).sum()),
                near_crossing_triangles=crossings, silhouette_samples=outliers, classic_equal=True, sha256=hashlib.sha256(depth).hexdigest(),
                samples=len(errors), bodies=hits, finishes=finishes, miss_count=len(misses),
                miss_min_m=min(misses, default=None), error_mm_p50_p95_p99_max=pct.tolist())


def main(out, fast=False):
    out.mkdir(parents=True, exist_ok=True)
    with Simulation("tiago", kitchen="modeled") as sim:
        sim.step(250)
        _, eye, target, angle = next(views(sim))
        aim(sim, eye, target, angle)
        camera = Camera(sim, "kitchen")
        draws, images = parts(sim.model)
        cache = lightmap.cache_path(draws, images, sim.data)
        print("Static bake available", lightmap.ready(cache), cache.name)
        lightmap.apply(draws, images, cache if lightmap.ready(cache) else None)
        from embodiedosworld.rendering.filament import budget
        budget(draws, images, sim.model, fast)
        if not fast:
            detail(draws, images, sim.model)
        report = {"room": sample(sim, camera, out, "room", draws)}
        report["head"] = sample(sim, Camera(sim, "head_camera"), out, "head", draws)
        # Translate the same head optics parallel to the sill. A skybox
        # would disappear from this independent finite first-return check.
        head = sim.data.camera("head_camera")
        for key, shift in (("left", .28), ("right", -.28)):
            eye = head.xpos + [0, shift, 0]
            aim(sim, eye, eye-head.xmat.reshape(3, 3)[:, 2], sim.model.camera("head_camera").fovy[0])
            report[key] = sample(sim, Camera(sim, "kitchen"), out, key, draws)
        _, eye, target, angle = next(views(sim))
        aim(sim, eye, target, angle)
        for name in ("drawer_top", "fridge_door", "stove_door"):
            j = sim.model.joint(name)
            sim.data.joint(name).qpos[0] = .91*j.range[1]
        mj.mj_forward(sim.model, sim.data)
        report["open"] = sample(sim, camera, out, "open", draws)
    (out/"rays.json").write_text(json.dumps(report, indent=2))
    for name in ("head", "left", "right"):
        view = report[name]
        assert view["miss_count"] == 0
        assert all(view["finishes"][finish] for finish in ("horizon", "cedar", "leaf"))
    for name in ("drawer_top", "fridge_door", "stove_door"):
        assert report["open"]["bodies"][name] > 0
    for values in report.values():
        assert values["error_mm_p50_p95_p99_max"][1] < 1.
        assert values["rounded_missing"] == 0
        assert values["rounded_mm_p50_p95_p99_max"][-1] < 1.


if __name__ == "__main__":
    main(Path(sys.argv[1]), fast="--fast" in sys.argv[2:])
