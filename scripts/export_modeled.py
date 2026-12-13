"""Write portable fixture MJCF and optionally a compiled robot + task scene."""
import argparse
from pathlib import Path

import mujoco as mj
import numpy as np

from embodiedosworld._joinery import fixtures
from embodiedosworld.scene import build


def export(path, robot=None):
    # Native MJCF keeps all mechanical components editable without Blender,
    # task downloads or a robot-specific compiler angle convention.
    spec = mj.MjSpec()
    spec.compiler.degree = False
    spec.worldbody.add_geom(name="floor", type=mj.mjtGeom.mjGEOM_PLANE,
                            size=[4, 4, .1], rgba=[0]*4)
    fixtures(spec, 0.)
    model = spec.compile()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(spec.to_xml())
    loaded = mj.MjModel.from_xml_path(str(path))
    np.testing.assert_allclose(loaded.jnt_range, model.jnt_range, atol=5e-6)
    np.testing.assert_allclose(loaded.geom_size, model.geom_size, atol=5e-6)
    print(path, loaded.ngeom, "geometries,", loaded.njnt, "joints")
    for i in range(loaded.njnt):
        j = loaded.joint(i)
        print(j.name, *j.range, "m" if j.type[0] == mj.mjtJoint.mjJNT_SLIDE else "rad")
    if robot:
        model, _ = build(robot, kitchen="modeled")
        binary = path.with_name(robot+".mjb")
        mj.mj_saveModel(model, str(binary))
        loaded = mj.MjModel.from_binary_path(str(binary))
        np.testing.assert_array_equal(loaded.geom_pos, model.geom_pos)
        np.testing.assert_array_equal(loaded.jnt_range, model.jnt_range)
        print(binary, loaded.ngeom, "geometries,", loaded.njnt, "joints")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--robot")
    args = parser.parse_args()
    export(args.output, args.robot)
