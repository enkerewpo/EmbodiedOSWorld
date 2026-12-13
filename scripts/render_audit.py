"""Check every visible rigid part and inventory the actual live texture inputs."""
import argparse
import csv
from pathlib import Path

import mujoco as mj
import numpy as np

from embodiedosworld.rendering.lightmap import cache_path
from embodiedosworld.rendering.studio import detail, parts
from embodiedosworld.robots import ROBOTS
from embodiedosworld.sdk import Simulation


def audit(sim):
    model = sim.model
    draws, images = parts(model)
    cache = cache_path(draws, images, sim.data)
    assert all((cache/name).is_file() for name in ("light.npz", "probe.hdr")), cache.name
    detail(draws, images, model)
    for part in draws:
        geom = part.geom
        name = ""
        if geom is not None:
            mat = model.geom_matid[geom]
            if mat >= 0:
                name = model.mat(mat).name
                rgb = model.mat_texid[mat, mj.mjtTextureRole.mjTEXROLE_RGB]
                if rgb >= 0 and "color" not in part.maps:
                    raise ValueError(f"{part.name} loses texture {rgb}")
        p, n, uv, f = part.mesh
        assert 0 <= part.rough <= 1 and 0 <= part.metal <= 1
        assert n.shape == p.shape and uv.shape == (len(p), 2)
        assert all(np.isfinite(a).all() for a in part.mesh)
        assert f.min() >= 0 and f.max() < len(p)
        maps = {}
        for role, key in part.maps.items():
            pixels = images[key]
            assert pixels.size and pixels.dtype == np.uint8
            tex = model.texture(key).name if isinstance(key, int) else key
            maps[role+"_map" if role in ("roughness", "metallic") else role] = f"{tex} ({pixels.shape[1]}x{pixels.shape[0]})"
        yield dict(part=part.name, geom=geom, material=name, roughness=part.rough,
                   metallic=part.metal, static=part.static, **maps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kitchen", choices=("real", "modeled"), default="real")
    parser.add_argument("output", type=Path)
    parser.add_argument("--robots", choices=tuple(ROBOTS), nargs="+", default=list(ROBOTS))
    args = parser.parse_args()
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, ["robot", "part", "geom", "material", "roughness",
                                         "metallic", "static", "color", "orm", "normal",
                                         "occlusion", "roughness_map", "metallic_map", "emissive"])
        writer.writeheader()
        for robot in args.robots:
            with Simulation(robot, kitchen=args.kitchen) as sim:
                for row in audit(sim):
                    writer.writerow(dict(robot=robot, **row))
