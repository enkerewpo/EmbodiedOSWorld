import hashlib
import io
import json
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace

import mujoco as mj
import numpy as np
from PIL import Image
import pytest

from embodiedosworld import author, blocks, downloads
from embodiedosworld.blocks import store
from embodiedosworld.predicates import Predicates
from embodiedosworld.scenes import gltf
from embodiedosworld.simulation import Simulation

EXAMPLES = Path(__file__).parents[1]/"examples"


@pytest.mark.parametrize("kind", [*blocks.kinds(), *map(str, sorted((EXAMPLES/"blocks").glob("*/")))])
def test_block_does_what_its_sheet_says(kind):
    report = author.block(kind)
    assert report["ok"], report["problems"]


def test_blocks_here_are_text_and_their_files_are_free():
    allowed = {"CC0-1.0", "CC-BY-4.0", "Apache-2.0", "MIT", "BSD-3-Clause"}
    for folder in store.LIBRARY.glob("*/*/"):
        assert {p.name for p in folder.iterdir()} - {"__pycache__"} == {"block.json", "block.py"}
    for kind in blocks.kinds():
        assert {f["license"] for f in blocks.manifest(kind).get("files", [])} <= allowed


def test_wrong_sheet_is_reported(tmp_path):
    for name in ("block.py", "block.json"):
        (tmp_path/name).write_text((EXAMPLES/"blocks/phone"/name).read_text(encoding="utf-8"), encoding="utf-8")
    sheet = json.loads((tmp_path/"block.json").read_text(encoding="utf-8"))
    sheet["actions"]["power"]["result"] = {"screen": "ringing"}
    (tmp_path/"block.json").write_text(json.dumps(sheet), encoding="utf-8")
    report = author.block(tmp_path)
    assert not report["ok"] and "power should lead to" in report["problems"][0]


def test_street_scene_is_clean():
    report = author.check(EXAMPLES/"street/scene.json", robot="tiago")
    assert report["ok"], report["problems"]


def test_robot_goes_from_the_street_to_the_third_floor():
    visit = runpy.run_path(str(EXAMPLES/"street/visit.py"))["visit"]
    with Simulation("tiago", scene=EXAMPLES/"street/scene.json") as sim:
        sim.step(500)
        visit(sim)
        assert 7 < sim.data.body("base_link").xpos[2] < 7.3
        assert not sim.data.warning.number.any()


def test_floor_reaches_the_elevator_on_every_story():
    with Simulation("tiago", scene=EXAMPLES/"street/scene.json") as sim:
        x, y, sill = sim.data.body("office:elevator:up_1").xpos+[-.76, .06, -1.12]
        for floor in range(3):
            z = sill+3.4*floor
            for back in np.arange(0, 1, .02):
                depth = mj.mj_ray(sim.model, sim.data, [x, y-back, z+1], [0, 0, -1], None, 1, -1, None)
                assert depth == pytest.approx(1, abs=.01), (floor+1, back)


def test_large_file_with_another_checksum_is_refused(tmp_path, monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def read(self): return b"changed"

    monkeypatch.setattr(store, "CACHE", tmp_path)
    monkeypatch.setattr(downloads.urllib.request, "urlopen", lambda *_, **__: Response())
    with pytest.raises(ValueError, match="SHA-256"):
        store.fetch(dict(path="a.glb", url="https://example.com/a.glb", sha256="0"*64), "cup")
    assert not list(tmp_path.rglob("*.glb"))


def test_copy_replaces_a_dead_address(tmp_path, monkeypatch):
    def urlopen(request, timeout):
        if request.full_url != downloads.RELEASE+"cup-a.glb":
            raise OSError("gone")
        return io.BytesIO(b"model")

    monkeypatch.setattr(store, "CACHE", tmp_path)
    monkeypatch.setattr(downloads.urllib.request, "urlopen", urlopen)
    entry = dict(path="a.glb", url="https://example.com/a.glb", sha256=hashlib.sha256(b"model").hexdigest())
    assert store.fetch(entry, "cup").read_bytes() == b"model"


@pytest.mark.parametrize("address", ["github.com/a/b/phone", "http://example.com/a@v1", "github.com/a/b/../c@v1"])
def test_install_needs_a_github_folder_and_a_version(address):
    with pytest.raises(ValueError, match="github.com"):
        blocks.add(address)


def test_tasks_can_ask_for_what_a_block_reports():
    with Simulation("tiago", scene=EXAMPLES/"factory/scene.json") as sim:
        p = Predicates(sim)
        assert p.test("state", "line", "running", "true")
        assert not p.test("state", "line", "running", "false")
        with pytest.raises(ValueError, match="speed_limit"):
            p.test("state", "line", "speed_limit", "3")


def _model(path, picture):
    """A .glb with two triangles, named body and lid, and a picture inside, as Blender exports it."""
    points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], "<f4").tobytes()
    uv = np.array([[0, 0], [1, 0], [0, 1]], "<f4").tobytes()
    data = points+uv+picture+b"\0"*(-len(picture) % 4)
    part = dict(attributes=dict(POSITION=0, NORMAL=0, TEXCOORD_0=1), material=0)
    doc = json.dumps(dict(
        asset=dict(version="2.0"), scenes=[dict(nodes=[0, 1])], buffers=[dict(byteLength=len(data))],
        nodes=[dict(name="body", mesh=0), dict(name="lid", mesh=0, translation=[0, 2, 0])],
        meshes=[dict(primitives=[part])], images=[dict(bufferView=2, mimeType="image/png")], textures=[dict(source=0)],
        materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))],
        accessors=[dict(bufferView=0, componentType=5126, count=3, type="VEC3"),
                   dict(bufferView=1, componentType=5126, count=3, type="VEC2")],
        bufferViews=[dict(buffer=0, byteLength=36), dict(buffer=0, byteOffset=36, byteLength=24),
                     dict(buffer=0, byteOffset=60, byteLength=len(picture))])).encode()
    doc += b" "*(-len(doc) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28+len(doc)+len(data))+struct.pack("<I4s", len(doc), b"JSON")+doc
                     + struct.pack("<I4s", len(data), b"BIN\0")+data)


def test_robot_pulls_a_drawer_open():
    here = EXAMPLES/"drawers"
    assert author.check(here/"scene.json", "tiago", here/"open.bddl")["ok"]
    assert author.attempt(here/"scene.json", here/"open.bddl", here/"pull.py", "tiago")["ok"]


def test_washing_machine_locks_its_door_during_the_wash():
    scene = dict(schema="scene.v1", ground="paving", blocks=[dict(block="washing_machine", name="it", at=[2, 0])])
    with Simulation("tiago", scene=scene) as sim:
        def pull():
            sim.data.qfrc_applied[sim.model.joint("it:door").dofadr[0]] = 10
            sim.step(1500)
            return sim.blocks["it"].state["door"]

        start = sim.model.joint("it:start").dofadr[0]
        sim.data.qfrc_applied[start] = 4
        sim.step(150)
        sim.data.qfrc_applied[start] = 0
        assert sim.blocks["it"].state["washer"] == "washing"
        assert pull() == "closed"
        sim.step(15000)
        assert sim.blocks["it"].state["washer"] == "idle"
        assert pull() == "open"


def test_locker_door_stays_open_until_it_is_pushed_shut():
    scene = dict(schema="scene.v1", ground="paving", blocks=[dict(block="parcel_locker", name="it", at=[2, 0])])
    with Simulation("tiago", scene=scene) as sim:
        def push(part, force, ticks):
            sim.data.qfrc_applied[sim.model.joint(f"it:{part}").dofadr[0]] = force
            sim.step(ticks)
            sim.data.qfrc_applied[:] = 0

        push("key_1", 4, 150)
        sim.step(20000)
        assert sim.blocks["it"].state["open"] == [1]
        push("door_1", -6, 900)
        sim.step(4000)
        assert sim.blocks["it"].state["open"] == []


def test_one_object_of_a_model_beside_the_block(tmp_path):
    picture = io.BytesIO()
    Image.new("RGB", (2, 2), (200, 30, 20)).save(picture, "PNG")
    folder = tmp_path/"hatch"
    folder.mkdir()
    _model(folder/"hatch.glb", picture.getvalue())
    (folder/"block.json").write_text(json.dumps(dict(schema="block.v1", description="hatch", author="me", license="MIT")), encoding="utf-8")
    (folder/"block.py").write_text("from embodiedosworld.blocks import Block\n\n\nclass Hatch(Block):\n"
                                   "    def build(self, a):\n        a.scan(self.files, 'hatch.glb', only='lid')\n", encoding="utf-8")
    files = tuple(blocks.load(folder).files.items())
    (key, points, *_), = gltf.read("hatch.glb", files, "lid")
    assert points[:, 2].min() == 2 and len(gltf.read("hatch.glb", files)) == 2
    part, images = SimpleNamespace(maps={}), {}
    gltf.material(part, images, key)
    assert images[part.maps["color"]][0, 0].tolist() == [200, 30, 20]
    with pytest.raises(ValueError, match="no object named door. It has body, lid"):
        gltf.read("hatch.glb", files, "door")


def test_coffee_fills_the_mug_and_stays_in_it():
    scene = dict(schema="scene.v1", ground="paving", blocks=[
        dict(block="counter", name="bar", at=[0, 3]), dict(block="coffee_machine", name="m", on="bar", at=[0, 0]),
        dict(block="mug", name="mug", on="m:tray", at=[0, 0])])
    with Simulation("tiago", scene=scene) as sim:
        m, d = sim.model, sim.data
        coffee, mug = d.body("m:coffee"), d.body("mug")
        sim.step(500)
        button = m.joint("m:brew").dofadr[0]
        d.qfrc_applied[button] = 4
        sim.step(160)
        d.qfrc_applied[button] = 0
        sim.step(3500)
        low = coffee.xpos[2]-mug.xpos[2]
        sim.step(6000)
        full = coffee.xpos[2]-mug.xpos[2]
        assert sim.blocks["m"].state == dict(coffee="ready", cups=1) and 0 < low < full-.02
        d.qpos[m.jnt_qposadr[m.body("mug").jntadr[0]]] += .2
        sim.step(300)
        np.testing.assert_allclose(coffee.xpos-mug.xpos, [0, 0, full], atol=.004)
