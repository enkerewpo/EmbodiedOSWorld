"""Physical clearance and calibrated work coordinates in the modeled kitchen."""
import mujoco as mj
import numpy as np
import pytest

from embodiedosworld.scenes.kitchen_assets import root
from embodiedosworld.scenes.compose import build

pytestmark = pytest.mark.skipif(
    not (root()/"textures/wood/wood_grain_1.png").exists(), reason="needs real task assets")


@pytest.mark.parametrize("robot", ["tiago", "panda", "ur5e", "gen3", "xarm7", "piper"])
def test_modeled(robot):
    m, d = build(robot, kitchen="modeled")
    floor = m.geom("floor").pos[2]
    assert d.body("counter").xpos[2] == pytest.approx(floor+.9)
    swept = set()
    for i in range(m.njnt):
        joint = m.joint(i)
        body = joint.bodyid[0]
        if not joint.name or m.body(body).name != joint.name:
            continue
        if not any(m.geom(g).name.startswith("fixture:") for g in np.flatnonzero(m.geom_bodyid == body)):
            continue
        swept.add(joint.name)
        for q in np.linspace(*joint.range, 21):
            d.joint(i).qpos[0] = q
            mj.mj_forward(m, d)
            for c in d.contact:
                if body in m.geom_bodyid[c.geom]:
                    pytest.fail(str((joint.name, q, c.dist, [m.geom(g).name for g in c.geom])))
        d.joint(i).qpos[0] = 0
    assert len(swept) == 21
    assert {"drawer_top", "fridge_door", "stove_door", "sink_spout"} <= swept
    mj.mj_step(m, d, nstep=500)
    assert not d.warning.number.any()
    for name in ("cup", "block0", "bowl", "glass", "mug", "cup2", "bottle", "bottle2"):
        z = floor+.9 if name.startswith("bottle") else d.geom("table").xpos[2]+.022
        assert d.body(name).xpos[2] == pytest.approx(z+(.024 if name == "block0" else 0), abs=.002)
        assert d.body(name).xmat[8] > .998


def test_modeled_draws_and_motion():
    from embodiedosworld.rendering.studio import batch_stock, detail, parts
    from embodiedosworld.rendering.lightmap import receivers

    m, d = build("tiago", kitchen="modeled")
    draws, images = parts(m)
    expected = {i for i in range(m.ngeom) if m.geom(i).name.startswith("fixture:")}
    assert {p.geom for p in draws if "/fixture:" in p.name} == expected
    assert all(p.geom is not None for p in draws)
    assert len([p for p in draws if p.name.startswith("world/fixture:lime:")]) == 7
    assert any("/fixture:floor:" in draws[i].name and face == 5 for i, face, _ in receivers(draws))
    detail(draws, images, m)
    for p in draws:
        if "/fixture:" in p.name and m.geom_type[p.geom] == mj.mjtGeom.mjGEOM_BOX:
            # Each vertex must stay on at least one face of the collision box.
            distance = np.abs(np.abs(p.mesh[0])-m.geom_size[p.geom])
            assert distance.min(axis=1).max() < 1e-6
    batched = list(batch_stock(draws, d))
    assert sum(len(p.mesh[3]) for p in batched) == sum(len(p.mesh[3]) for p in draws)
    for key in ("drawer_top", "drawer_bottom", "stove_door", "fridge_door"):
        body = m.body(key)
        ids = set(np.flatnonzero(m.geom_bodyid == body.id))
        assert ids and ids.issubset({p.geom for p in batched if not p.static})
        if key.startswith("drawer"):
            initial = d.site(key+"_inside").xpos.copy()
            d.joint(key).qpos[0] = .39
            mj.mj_forward(m, d)
            np.testing.assert_allclose(d.site(key+"_inside").xpos-initial, [0, -.39, 0])


def test_finite_garden_and_budget():
    from embodiedosworld.rendering.filament import budget
    from embodiedosworld.rendering.studio import parts

    model, data = build("tiago", kitchen="modeled")
    head = data.camera("head_camera")
    # Start beyond the camera housing and look between vertical mullions.
    view = head.xmat.reshape(3, 3) @ np.array([.06, 0., -1.])
    near = model.stat.extent * model.vis.map.znear
    hit = np.empty(1, dtype=np.int32)
    for shift in (-.28, 0., .28):
        t = mj.mj_ray(model, data, head.xpos + [0, shift, 0] + near*view, view,
                      mj.MjvOption().geomgroup, 1, -1, hit)
        assert 3. < t < 9.
        assert model.geom(hit[0]).name.split(":")[1] in {"horizon", "cedar", "board", "oak",
                                                          "sage", "leaf", "shoot"}
    draws, images = parts(model)
    special = {"towel", "dishcloth", "leaf", "sage", "croissant", "lemon", "food_apple_01",
               "horizon"}
    by_key = {p.name.split(":")[1]: p for p in draws if "/fixture:" in p.name}
    assert special <= by_key.keys()
    for key in special:
        part = by_key[key]
        assert model.geom_type[part.geom] == mj.mjtGeom.mjGEOM_MESH
        assert np.all(np.ptp(part.mesh[2], axis=0) > .1)
        assert part.maps and np.isfinite(part.mesh[0]).all()
    n = sum(len(p.mesh[3]) for p in draws)
    for fast, limit in [(False, 1024), (True, 512)]:
        budget(draws, images, model, fast)
        assert max(max(im.shape[:2]) for im in images.values()) <= limit
        triangles = sum(len(p.mesh[3]) for p in draws)
        assert triangles < n


def test_moving_batches_preserve_vertices():
    from embodiedosworld.rendering.studio import batch_stock, parts
    from embodiedosworld.rendering.filament import budget

    model, data = build("tiago", kitchen="modeled")
    draws, images = parts(model)
    budget(draws, images, model, False)
    stock = [p for p in draws if not p.static and "/fixture:" in p.name]
    batches = list(batch_stock(stock, data, articulated=True))
    assert len(batches) < len(stock)

    def coordinates(part):
        return part.mesh[0] @ data.geom_xmat[part.geom].reshape(3, 3).T + data.geom_xpos[part.geom]

    for joint in ("drawer_top", "fridge_door", "sink_spout", "stove_door"):
        data.joint(joint).qpos[0] = .87*model.joint(joint).range[1]
    mj.mj_forward(model, data)
    for batch in batches:
        matching = [p for p in stock if model.geom_bodyid[p.geom] == model.geom_bodyid[batch.geom]
                    and (p.color, p.rough, p.metal, p.glow, p.maps)
                    == (batch.color, batch.rough, batch.metal, batch.glow, batch.maps)]
        expected = np.concatenate([coordinates(p) for p in matching])
        np.testing.assert_allclose(coordinates(batch), expected, atol=1e-6)


def test_modeled_water_depth(monkeypatch):
    """Classic and Filament use one liquid mesh and the same axial depth test."""
    from types import SimpleNamespace
    from embodiedosworld.sdk import Simulation

    monkeypatch.setenv("EOW_RENDERER", "classic")
    with Simulation("panda", kitchen="modeled") as sim:
        camera = sim.camera
        before, ref, _, transform = camera.capture()
        near = sim.model.vis.map.znear*sim.model.stat.extent
        # Two triangles at the same screen position. Discard the nearer
        # one inside the clipping plane and keep the one in front of the table.
        corners = np.array([[-.10, -.10, 1], [.10, -.10, 1], [0, .10, 1]])
        z = float(ref[240, 320])*.6
        assert z > near
        points = np.vstack((corners*near*.5, corners*z)) @ transform[:3, :3].T + transform[:3, 3]
        water = SimpleNamespace(mesh=lambda: (points, np.tile([0., 0., 1.], (6, 1)),
                                              np.arange(6).reshape(2, 3)))
        sim.liquid = water
        try:
            rgb, depth, *_ = camera.capture()
        finally:
            sim.liquid = None
        assert depth[240, 320] == pytest.approx(z)
        assert depth.dtype == ref.dtype
        np.testing.assert_array_equal(depth < ref, (rgb != before).any(axis=2))
        np.testing.assert_array_equal(depth[depth >= ref], ref[depth >= ref])


def test_guarded_bursts(monkeypatch):
    from scripts import bench_modeled as bench

    draws = []
    gates = []
    def gate(uuid, deadline):
        gates.append(len(draws))
        return [[0, uuid, 2], [1, uuid, 3]]

    monkeypatch.setattr(bench, "wait_for_window", gate)
    stats, _ = bench.measure(lambda: draws.append(True), 22, 10, "GPU-abc", 123)
    assert gates == [0, 15, 25]
    assert len(stats["samples_ms"]) == 22
    assert len(stats["burst_checks"]) == 3


def test_gpu_guard(monkeypatch):
    from scripts import bench_modeled as bench

    loads = iter([1, 30, 2, 29])
    monkeypatch.setattr(bench.time, "sleep", lambda _: None)
    monkeypatch.setattr(bench.subprocess, "check_output", lambda *a, **k: f"GPU-abc, {next(loads)}")
    assert [r[-1] for r in bench.wait_for_window("GPU-abc", np.inf)] == [2, 29]
    monkeypatch.setattr(bench.subprocess, "check_output", lambda *a, **k: "GPU-other, 0")
    with pytest.raises(RuntimeError):
        bench.wait_for_window("GPU-abc", np.inf)


@pytest.mark.parametrize("robot", ["tiago", "panda", "ur5e", "gen3", "xarm7", "piper"])
def test_island_uses_finished_floor(robot):
    m, d = build(robot, kitchen="modeled")
    table = m.geom("table")
    # The cabinet must meet the underside, including on fixed-arm layouts
    # where the work plane is near zero and the finished floor is negative.
    panels = [m.geom(i) for i in range(m.ngeom)
              if m.geom(i).name.startswith("fixture:paint:")
              and np.allclose(m.geom_pos[i, :2], table.pos[:2])]
    assert len(panels) == 1
    cabinet = panels[0]
    assert not cabinet.contype[0] and not cabinet.conaffinity[0]
    assert cabinet.pos[2]-cabinet.size[2] == pytest.approx(m.geom("floor").pos[2]+.048)
    assert cabinet.pos[2]+cabinet.size[2] == pytest.approx(table.pos[2]-table.size[2])
    for name in ("block0", "block1"):
        assert m.body(name).mass[0] == pytest.approx(.08)
        assert d.body(name).xpos[2] == pytest.approx(table.pos[2]+table.size[2]+.024)


def test_brushed_steel_has_grain_without_clouds():
    from embodiedosworld.rendering.patina import maps

    images = {}
    maps(images)
    # Downsampled roughness should vary by less than one R8 level RMS at
    # panel scale while retaining the much finer transverse brush marks.
    for key in ("brush", "wax", "water", "lacquer"):
        field = images[key][:, :, 0].astype(float)
        assert field.reshape(8, 128, 8, 128).mean((1, 3)).std() < 1
    steel = images["brush"][:, :, 0].astype(float)
    assert np.diff(steel, axis=0).std() > 2*np.diff(steel, axis=1).std()


def test_pastry_finishes_and_fast_budget():
    from embodiedosworld.rendering.filament import budget
    from embodiedosworld.rendering.studio import parts

    m, _ = build("tiago", kitchen="modeled")
    draws, images = parts(m)
    assert {"inlay", "block0", "block1"} <= images.keys()
    for p in draws:
        if p.name.startswith(("cup/", "cup2/")):
            shown = np.median(images[p.maps["color"]].reshape(-1, 3), axis=0)/255
            assert np.allclose(shown**2.2, m.mat_rgba[m.geom_matid[p.geom], :3], atol=.06)
        elif p.name.startswith("mug/"):
            assert p.maps["color"] == m.mat_texid[m.geom_matid[p.geom]].max()
    for p in draws:
        if p.name.startswith(("cup/", "cup2/", "block0/", "block1/", "mug/")):
            assert p.maps["color"] in images and not p.static
            assert np.ptp(p.mesh[2], axis=0).min() > .1
    before = sum(len(p.mesh[0]) for p in draws)
    glass = next(p for p in draws if p.name.startswith("glass/"))
    original = glass.mesh
    budget(draws, images, m, True)
    assert glass.mesh is original
    assert sum(len(p.mesh[0]) for p in draws) < before
    for key in ("brush", "hairline", "wax", "lacquer"):
        assert max(images[key].shape[:2]) <= 256
    assert images["inlay"].shape[:2] == (512, 512)


def test_legacy_station_contact_mask():
    from embodiedosworld.rendering.contact import Contacts

    m, d = build("panda", kitchen="modeled", legacy_objects=True)
    assert Contacts(m).mask(d).max() > 0
