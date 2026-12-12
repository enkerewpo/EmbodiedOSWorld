"""Tiny standalone liquid scenes. No Menagerie assets or GPU required."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.liquid import Liquid, surface


def _scene():
    # Four independently compiled convex mesh walls, each widening by 10 mm.
    panels = "".join(f'<geom type="mesh" mesh="wall" euler="0 0 {angle}"/>'
                     for angle in (0, 90, 180, 270))
    model = mj.MjModel.from_xml_string(f"""
        <mujoco>
          <option timestep=".001"/>
          <asset>
            <mesh name="wall" vertex="
              .020 -.024 .006   .020 .024 .006   .024 -.024 .006   .024 .024 .006
              .030 -.034 .056   .030 .034 .056   .034 -.034 .056   .034 .034 .056"/>
          </asset>
          <worldbody>
            <geom name="floor" type="plane" size="0 0 .1"/>
            <body name="bowl" pos="0 0 .2">
              <joint type="slide" axis="0 0 1"/>
              <geom type="cylinder" size=".034 .003" pos="0 0 .003"/>
              {panels}
              <site name="bowl_inside" type="cylinder" pos="0 0 .031" size=".03 .025"/>
            </body>
            <body name="sink" pos=".4 0 0">
              <geom type="box" size=".25 .20 .01" pos="0 0 .01"/>
              <site name="sink_inside" type="box" size=".25 .20 .09" pos="0 0 .11"/>
            </body>
          </worldbody>
        </mujoco>""")
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return model, data


def test_taper_and_partition():
    m, d = _scene()
    water = Liquid(m, d, source="bowl", backend="cpu", volume_ml=6, particles=6)
    # Same radius, two elevations. One sample sits outside the lower wall.
    water._x[:] = [[.027, 0, .212], [.027, 0, .251], [0, 0, .222],
                   [.63, .18, .025], [.1, 0, .002], [.1, 0, .3]]
    assert water.counts() == {"bowl": 2, "sink": 1, "spilled": 1, "flight": 2}
    assert sum(water.volumes().values()) == 6
    water.reset()
    assert water.volumes()["bowl"] == 6
    water.close()


def test_coupling_and_independence():
    m, d = _scene()
    bowl = m.body("bowl").id
    # Balance only the empty bowl. Water must accelerate the joint downward.
    d.xfrc_applied[bowl, 2] = m.body_mass[bowl] * 9.81
    external = d.xfrc_applied.copy()
    water = Liquid(m, d, source="bowl", backend="cpu", particles=64, volume_ml=64)
    other = Liquid(m, d, source="sink", backend="cpu", particles=8, volume_ml=8)
    other.close()
    first = water.mesh()
    assert first is water.mesh()
    for _ in range(80):
        water.step()
    assert d.time == pytest.approx(.08)
    assert d.qvel[0] < -.01 and water.wrenches["bowl"][2] < 0
    np.testing.assert_array_equal(d.xfrc_applied, external)
    assert water.counts()["bowl"] == 64
    assert water.mesh() is not first
    water.close()
    water.close()
    with pytest.raises(RuntimeError, match="closed"):
        water.step()


def test_pool_mesh():
    # A two-layer pool with high-frequency radial disturbances. Check the
    # actual indexed geometry and reconstructed normals in the flat interior.
    x, y, z = np.mgrid[-18:19, -18:19, :2].reshape(3, -1)
    pool = np.hypot(x, y) < 18
    p = np.column_stack((x, y, z + .3*np.sin(32*np.arctan2(y, x))))[pool]
    v, n, f = surface(p*.002, .002)
    assert len(f) and 0 <= f.min() and f.max() < len(v)
    np.testing.assert_allclose(np.linalg.norm(n, axis=1), 1, atol=1e-5)
    mask = (np.linalg.norm(v[:, :2], axis=1) < .022) & (n[:, 2] > 0)
    assert mask.sum() > 200
    assert np.sqrt(np.mean((n[mask, :2]**2).sum(1))) < .05
    assert np.std(v[mask, 2]) < .00015
