"""Map UsdLux lights to MuJoCo's fixed-function RGB lighting."""

from functools import cache
from pathlib import Path

import numpy as np
import mujoco as mj

from .ibl import intensity, radiance, _radiance
from .lighting import lights


@cache
def _ambient(path, clamp):
    pixels = np.minimum(_radiance(Path(path)), clamp)
    weights = np.sin((np.arange(len(pixels)) + .5) * np.pi / len(pixels))
    return np.average(pixels.mean(axis=1), axis=0, weights=weights)


def apply_classic(scene, stage, display):
    """Replace visualization lights without touching the simulation model."""
    sources = lights(stage)
    if len(sources) > len(scene.lights):
        raise ValueError("UsdLux lights exceed MuJoCo's visualization light capacity")
    scene.nlight = len(sources)
    for index, source in enumerate(sources):
        light = scene.lights[index]
        transform = np.asarray(source["xformOp:transform"])
        light.pos, light.dir = transform[3, :3], -transform[2, :3]
        light.id, light.headlight, light.texid = index, False, -1
        light.ambient[:] = light.diffuse[:] = light.specular[:] = 0
        light.attenuation[:] = (1, 0, 0)
        light.cutoff, light.exponent = 180, 0
        light.castshadow = source.get("inputs:shadow:enable", True)
        light.type = mj.mjtLightType.mjLIGHT_DIRECTIONAL
        light.bulbradius = source.get("inputs:radius", 0.)
        light.intensity = light.range = light.softness = 0
        kind = source["type"]
        if kind == "DomeLight":
            # Fixed-function OpenGL has no environment texture. Integrate its
            # radiance over solid angle for the constant ambient approximation.
            light.ambient[:] = (_ambient(source["inputs:texture:file"], display["environment_clamp"])
                                * radiance(source) * np.asarray(source["inputs:color"]))
            light.castshadow = False
            continue
        if kind == "DistantLight":
            power = radiance(source)
        else:
            light.type = mj.mjtLightType.mjLIGHT_POINT
            light.attenuation[:] = (0, 0, 1)
            power = intensity(source, 1.)
            if kind in ("DiskLight", "RectLight") or source.get("inputs:shaping:cone:angle", 90.) < 90:
                light.type = mj.mjtLightType.mjLIGHT_SPOT
                light.cutoff = min(source.get("inputs:shaping:cone:angle", 90.), 90.)
                light.exponent = 1
        light.diffuse[:] = light.specular[:] = np.asarray(source["inputs:color"]) * power
