"""Check movable stock and clearance at the two thresholds."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import SCENES
from embodiedosworld.scenes.environments import layout
from embodiedosworld.simulation import Simulation


def _clear(sim):
    mj.mj_forward(sim.model, sim.data)
    for contact in sim.data.contact:
        names = [sim.model.geom(i).name for i in contact.geom]
        assert not any(name.startswith("fixture:") for name in names), names


@pytest.mark.parametrize("scene", SCENES)
def test_furniture(scene):
    with Simulation("tiago", scene=scene) as sim:
        assert layout(sim.model) == scene
        for name in ("drawer_top", "drawer_bottom", "cabinet_left", "cabinet_right"):
            for value in np.linspace(*sim.model.joint(name).range, 17):
                sim.data.joint(name).qpos[:] = value
                _clear(sim)
            sim.data.joint(name).qpos[:] = 0
        assert all(sim.model.body(name).jntnum[0] for name in ("cup", "block0", "mug"))
        for name in ("observer", "head_camera", "wrist"):
            assert np.all(np.isfinite(sim.data.camera(name).xpos))


@pytest.mark.parametrize("scene", ["apartment", "connected"])
def test_passage(scene):
    # Sweep the entire initialized robot through each opening. The delivery
    # reference separately drives the base with velocity commands.
    with Simulation("tiago", scene=scene) as sim:
        d = sim.data
        d.joint("base_yaw").qpos[:] = np.pi/2
        offsets = [(0, 1.85), (1.08, 3.5)] if scene == "apartment" else [(0, 1.85)]
        for x, y in offsets:
            d.joint("base_x").qpos[:] = x
            for t in np.linspace(-.77, .77, 31):
                d.joint("base_y").qpos[:] = y+t
                _clear(sim)
        assert sim.model.geom("floor").pos[2] == 0


def test_incompatible_options():
    for scene in ("yard", "apartment"):
        with pytest.raises(ValueError, match="Choose a scene"):
            Simulation("panda", scene=scene, kitchen=scene == "apartment")


@pytest.mark.parametrize("scene", SCENES)
def test_closed_stock(scene):
    # Static solids attached to the same body never produce contact pairs.
    # Check the axis-aligned boards at rest separately from the joint sweeps.
    with Simulation("tiago", scene=scene) as sim:
        m, d = sim.model, sim.data
        boxes = [i for i in range(m.ngeom) if m.geom(i).name.startswith("fixture:")
                 and m.geom_type[i] == mj.mjtGeom.mjGEOM_BOX]
        assert np.allclose(d.geom_xmat[boxes], np.eye(3).ravel())
        lo = d.geom_xpos[boxes] - m.geom_size[boxes]
        hi = d.geom_xpos[boxes] + m.geom_size[boxes]
        for i, index in enumerate(boxes):
            overlap = np.minimum(hi[i], hi[:i]) - np.maximum(lo[i], lo[:i])
            assert not (overlap > 1e-6).all(axis=1).any(), m.geom(index).name


@pytest.mark.parametrize("scene", SCENES)
def test_detail_is_visual_only(scene):
    with Simulation("tiago", scene=scene) as sim:
        m = sim.model
        decor = [i for i in range(m.ngeom) if m.geom(i).name.startswith("haven:")]
        assert decor
        assert np.all(m.geom_type[decor] == mj.mjtGeom.mjGEOM_MESH)
        assert not np.any(m.geom_contype[decor] | m.geom_conaffinity[decor])
        if scene == "connected":
            top = m.geom("patio_table")
            assert top.type[0] == mj.mjtGeom.mjGEOM_BOX
            assert top.contype[0] and top.conaffinity[0]
            assert top.pos[2] + top.size[2] == pytest.approx(.64)


def test_daylight_retries_the_same_view_and_fails_closed():
    from embodiedosworld.rendering.filament import _read_daylight

    pixels = np.zeros((16, 24, 3), dtype=np.uint8)
    seen, retries = [], []

    class Incomplete:
        def render(self, views):
            seen.extend(views)
            pixels.fill(123)
            if len(seen) != 2:
                pixels[:3] = 0

    view = object()
    _read_daylight(Incomplete(), view, pixels, lambda: retries.append(True))
    assert seen == [view, view] and retries == [True]
    assert (pixels == 123).all()
    with pytest.raises(RuntimeError, match="incomplete"):
        _read_daylight(Incomplete(), view, pixels)
    assert seen == [view]*6


@pytest.mark.parametrize("scene", SCENES)
def test_daylight_receivers_and_varnish(scene):
    from embodiedosworld.rendering.lightmap import SIZE, receivers
    from embodiedosworld.rendering.studio import parts

    with Simulation("tiago", scene=scene) as sim:
        draws, images = parts(sim.model)
        occupied = np.zeros((SIZE, SIZE), bool)
        keys = set()
        for i, face, (x, y, w, h) in receivers(draws):
            chart = occupied[y:y+h, x:x+w]
            assert chart.shape == (h, w) and not chart.any()
            chart[:] = True
            part = draws[i]
            key = part.name.split(":")[1]
            keys.add(key)
            if key in ("parquet", "rug", "floor", "ceiling"):
                assert face == (4 if key == "ceiling" else 5)
            if key == "parquet":
                roughness = images[part.maps["roughness"]] / 255
                assert part.rough == 1.
                assert np.median(roughness) == pytest.approx(
                    .32 if scene == "connected" else .38, abs=.003)
                assert .24 < roughness.min() < roughness.max() < .51
        if scene != "patio":
            assert {"parquet", "lime", "ceiling"} <= keys
        if scene == "apartment":
            assert "rug" in keys
        else:
            assert "floor" in keys
