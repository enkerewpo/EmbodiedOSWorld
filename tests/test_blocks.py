import hashlib
import io
import json
from pathlib import Path
import runpy

import mujoco as mj
import numpy as np
import pytest

from embodiedosworld import author, blocks
from embodiedosworld.blocks import store
from embodiedosworld.predicates import Predicates
from embodiedosworld.sdk import Simulation

EXAMPLES = Path(__file__).parents[1]/"examples"


@pytest.mark.parametrize("kind", [*blocks.kinds(), str(EXAMPLES/"blocks/phone")])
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
        (tmp_path/name).write_text((EXAMPLES/"blocks/phone"/name).read_text())
    sheet = json.loads((tmp_path/"block.json").read_text())
    sheet["actions"]["power"]["result"] = {"screen": "ringing"}
    (tmp_path/"block.json").write_text(json.dumps(sheet))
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
    monkeypatch.setattr(store.urllib.request, "urlopen", lambda *_, **__: Response())
    with pytest.raises(ValueError, match="SHA-256"):
        store.fetch(dict(path="a.glb", url="https://example.com/a.glb", sha256="0"*64))
    assert not list(tmp_path.rglob("*.glb"))


def test_copy_replaces_a_dead_address(tmp_path, monkeypatch):
    def urlopen(request, timeout):
        if not request.full_url.startswith(store.MIRROR):
            raise OSError("gone")
        return io.BytesIO(b"model")

    monkeypatch.setattr(store, "CACHE", tmp_path)
    monkeypatch.setattr(store.urllib.request, "urlopen", urlopen)
    entry = dict(path="a.glb", url="https://example.com/a.glb", sha256=hashlib.sha256(b"model").hexdigest())
    assert store.fetch(entry).read_bytes() == b"model"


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
