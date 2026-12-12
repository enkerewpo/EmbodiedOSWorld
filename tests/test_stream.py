"""Exercise the actual application boundary, including two full-size RGB-D images."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from embodiedosworld.server import World, serve


def test_reference_trial(tmp_path):
    root = Path(__file__).parents[1]
    output = tmp_path/"trial"
    world = World(root/"episodes/changes.json", output)
    server, port = serve(world, "127.0.0.1:0")
    try:
        subprocess.run([sys.executable, str(root/"scripts/client.py"),
                        "--address", f"127.0.0.1:{port}"], check=True, timeout=600)
    finally:
        server.stop(5).wait()
    assert world.done.is_set() and world.error is None
    result = json.loads((output/"result.json").read_text())
    assert result["success"] and result["active"] == result["passed"] == 1
    assert result["events"][2]["held"] >= 200
    assert all(check["outcome"] for check in result["checks"])
    for name, digest in result["sha256"].items():
        assert sha256((output/name).read_bytes()).hexdigest() == digest
    sensors = [json.loads(line) for line in (output/"sensors.jsonl").read_text().splitlines()]
    assert [(s["tick"], s["images"]["wrist"]) for s in sensors if s["images"]][:3] == [
        (0, True), (500, False), (1000, True)]
    with np.load(output/"truth.npz") as trace:
        np.testing.assert_array_equal(trace["integration"][0], np.load(output/"start.npy"))
        np.testing.assert_array_equal(trace["tick"], np.arange(0, 2601, 20))
    with gzip.open(output/"poses.jsonl.gz") as track:
        assert [json.loads(row)["tick"] for row in track] == list(range(2601))
